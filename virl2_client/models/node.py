#
#
# This file is part of VIRL 2
# Copyright (c) 2019-2026, Cisco Systems, Inc.
# All rights reserved.
#
# Python bindings for the Cisco VIRL 2 Network Simulation Platform
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#

from __future__ import annotations

import logging
import time
from copy import deepcopy
from typing import TYPE_CHECKING, Any, ClassVar

import httpx2

from ..exceptions import InterfaceNotFound, SmartAnnotationNotFound
from ..utils import (
    UNCHANGED,
    Version,
    _ensure_min_version,
    _requires_version,
    _Sentinel,
    check_stale,
    get_url_from_template,
    locked,
)
from ..utils import property_s as property
from .cl_pyats import warn_run_pyats_use_cli

if TYPE_CHECKING:
    from .interface import Interface
    from .lab import Lab
    from .link import Link
    from .smart_annotation import SmartAnnotation

_LOGGER = logging.getLogger(__name__)


class Node:
    """A VIRL2 node representing a virtual machine (router, switch, or server)."""

    _URL_TEMPLATES: ClassVar[dict[str, str]] = {
        "node": "{lab}/nodes/{id}?{CONFIG_MODE}",
        "state": "{lab}/nodes/{id}/state",
        "check_if_converged": "{lab}/nodes/{id}/check_if_converged",
        "start": "{lab}/nodes/{id}/state/start",
        "stop": "{lab}/nodes/{id}/state/stop",
        "wipe_disks": "{lab}/nodes/{id}/wipe_disks",
        "clone_image": "{lab}/nodes/{id}/clone_image",
        "extract_configuration": "{lab}/nodes/{id}/extract_configuration",
        "console_log": "{lab}/nodes/{id}/consoles/{console_id}/log",
        "console_log_lines": "{lab}/nodes/{id}/consoles/{console_id}/log?lines={lines}",
        "console_key": "{lab}/nodes/{id}/keys/console",
        "vnc_key": "{lab}/nodes/{id}/keys/vnc",
        "cli": "{lab}/nodes/{id}/cli",
        "layer3_addresses": "{lab}/nodes/{id}/layer3_addresses",
        "operational": "{lab}/nodes/{id}?operational=true&exclude_configurations=true",
        "interface_operational": "{lab}/nodes/{id}/interfaces?data=true&operational=true",
        # Wireless PCAP endpoints live at /api/v0/wireless/pcap/... (a sibling
        # of /api/v0/labs/...) and are keyed off the node ID (the capture key).
        "capture_start": "wireless/pcap",
        "capture_stop": "wireless/pcap/{id}",
        "capture_status": "wireless/pcap/{id}",
        "pcap_file": "wireless/pcap/{id}/download",
    }

    def __init__(
        self,
        lab: Lab,
        nid: str,
        label: str,
        node_definition: str,
        **kwargs: Any,
    ) -> None:
        """
        A VIRL2 node object representing a virtual machine that serves
        as a router, switch, or server.

        :param lab: The Lab instance to which this node belongs.
        :param nid: The ID of the node.
        :param label: The label of the node.
        :param node_definition: The definition of this node.
        :param kwargs: Optional parameters. See below.

        :Keyword Arguments:
            - image_definition: The definition of the image used by this node.
            - configuration: The initial configuration of this node.
            - x: The X coordinate of the node on the topology canvas.
            - y: The Y coordinate of the node on the topology canvas.
            - ram: The memory of the node in MiB (if applicable).
            - cpus: The number of CPUs in this node (if applicable).
            - cpu_limit: The CPU limit of the node (default is 100%).
            - data_volume: The size in GiB of the second HDD (if > 0).
            - boot_disk_size: The size in GiB of the boot disk
                (will expand to this size).
            - hide_links: A flag indicating whether the node's links should be hidden
                in UI visualization.
            - tags: A list of tags associated with the node.
            - resource_pool: The ID of the resource pool if the node is part
                of a resource pool.
            - pinned_compute_id: The ID of the compute this node is pinned to.
                The node will not run on any other compute.
            - priority: The launch priority of the node (0-10000, or None).
                The higher the priority, the sooner the node will be started.
            - pyats: PyATS credentials for this node (if applicable).
        """
        self._lab: Lab = lab
        self._id: str = nid
        self._label: str = label
        self._node_definition: str = node_definition

        self._image_definition: str | None = kwargs.get("image_definition")
        configuration: list[dict[str, str]] | str | None = kwargs.get("configuration")
        if isinstance(configuration, str):
            configuration = [{"name": "Main", "content": configuration}]
        self._configuration: list[dict[str, str]] | None = configuration
        self._x: int = kwargs.get("x", 0)
        self._y: int = kwargs.get("y", 0)
        self._ram: int | None = kwargs.get("ram")
        self._cpus: int | None = kwargs.get("cpus")
        self._cpu_limit: int | None = kwargs.get("cpu_limit")
        self._data_volume: int | None = kwargs.get("data_volume")
        self._boot_disk_size: int | None = kwargs.get("boot_disk_size")
        self._hide_links: bool = kwargs.get("hide_links", False)
        self._tags: list[str] = kwargs.get("tags", [])
        self._parameters: dict = kwargs.get("parameters", {})
        self._pyats: dict[str, str | None] = kwargs.get(
            "pyats", {"username": None, "password": None, "enable_password": None}
        )
        self._pinned_compute_id: str | None = kwargs.get("pinned_compute_id")
        self._priority: int | None = kwargs.get("priority")
        self._operational: dict[str, Any] = kwargs.get("operational", {})

        self._state: str | None = None
        self._session: httpx2.Client = lab._session
        self._stale = False
        self._last_sync_l3_address_time = 0.0
        self._last_sync_operational_time = 0.0

        self.statistics: dict[str, int | float | dict[str, int]] = {
            "cpu_usage": 0,
            "disk_read": 0,
            "disk_write": 0,
            "times": {},
        }

    def __str__(self) -> str:
        """Return a human-readable string representation of the node.

        :returns: A string like Node: <label> or Node: <label> (STALE).
        """
        return f"Node: {self._label}{' (STALE)' if self._stale else ''}"

    def __repr__(self) -> str:
        """Return an unambiguous string representation for debugging.

        :returns: A string like Node(lab, id, label, node_definition).
        """
        return (
            f"{self.__class__.__name__}("
            f"{str(self._lab)!r}, "
            f"{self._id!r}, "
            f"{self._label!r}, "
            f"{self._node_definition!r})"
        )

    def __eq__(self, other: object) -> bool:
        """Compare this node with another for equality by ID.

        :param other: The object to compare with.
        :returns: True if other is a Node with the same ID, False otherwise.
        """
        if not isinstance(other, Node):
            return False
        return self._id == other._id

    def __hash__(self) -> int:
        """Return a hash of the node ID for use in sets and dicts.

        :returns: The hash of the node's ID.
        """
        return hash(self._id)

    def _url_for(self, endpoint: str, **kwargs: str) -> str:
        """
        Generate the URL for a given API endpoint.

        :param endpoint: The desired endpoint.
        :param kwargs: Keyword arguments used to format the URL.
        :returns: The formatted URL.
        """
        kwargs["lab"] = self._lab._url_for("lab")
        kwargs["id"] = self._id
        return get_url_from_template(endpoint, self._URL_TEMPLATES, kwargs)

    @check_stale
    @_requires_version("2.10.0")
    def start_capture(
        self,
        maxpackets: int | None = None,
        maxtime: int | None = None,
        bpfilter: str | None = None,
        encap: str = "ethernet",
    ) -> Any:
        """Start a wireless packet capture on this node.

        Requires CML server >= 2.10.0. The server accepts captures only on
        wireless nodes that are in an active state.

        :param maxpackets: Maximum number of packets to capture (1-1000000).
        :param maxtime: Maximum time in seconds to capture (1-86400).
        :param bpfilter: Berkeley packet filter string (1-128 chars).
        :param encap: Link encapsulation type.
        :returns: The server result message for the started capture.
        """
        url = self._url_for("capture_start")
        data: dict[str, str | int] = {"encap": encap, "node_id": self._id}

        if maxpackets is not None:
            data["maxpackets"] = maxpackets
        if maxtime is not None:
            data["maxtime"] = maxtime
        if bpfilter is not None:
            data["bpfilter"] = bpfilter

        _LOGGER.info("Starting wireless packet capture on node %s", self._id)
        return self._session.post(url, json=data).json()

    @check_stale
    @_requires_version("2.10.0")
    def stop_capture(self) -> None:
        """Stop the wireless packet capture on this node.

        Requires CML server >= 2.10.0. A 404 response is treated as success
        when no capture session is active.
        """
        url = self._url_for("capture_stop")
        _LOGGER.info("Stopping wireless packet capture on node %s", self._id)
        try:
            self._session.delete(url)
        except httpx2.HTTPStatusError as error:
            if error.response.status_code != httpx2.codes.NOT_FOUND:
                raise
            _LOGGER.debug(
                "No active wireless capture on node %s (404); treating stop as a no-op",
                self._id,
            )

    @check_stale
    @_requires_version("2.10.0")
    def capture_status(self) -> dict[str, Any]:
        """Get the wireless packet capture status for this node.

        Requires CML server >= 2.10.0.

        :returns: Dictionary containing capture configuration, start time, and
            packet count.
        """
        url = self._url_for("capture_status")
        return self._session.get(url).json()

    @_requires_version("2.10.0")
    def download_capture(self) -> bytes:
        """Download the wireless PCAP file for this node's last capture.

        Requires CML server >= 2.10.0.

        :returns: The PCAP file content as bytes.
        """
        url = self._url_for("pcap_file")
        _LOGGER.info("Downloading wireless PCAP for node %s", self._id)
        return self._session.get(url).content

    @property
    def lab(self) -> Lab:
        """Return the lab of the node.

        :returns: The Lab instance this node belongs to.
        """
        return self._lab

    @check_stale
    @locked
    def sync_l3_addresses_if_outdated(self) -> None:
        """Sync layer 3 addresses from the controller if auto_sync is enabled and stale."""
        timestamp = time.time()
        if (
            self._lab.auto_sync
            and timestamp - self._last_sync_l3_address_time
            > self._lab.auto_sync_interval
        ):
            self.sync_layer3_addresses()

    @check_stale
    @locked
    def sync_operational_if_outdated(self) -> None:
        """Sync operational state from the controller if auto_sync is enabled and stale."""
        timestamp = time.time()
        if (
            self._lab.auto_sync
            and timestamp - self._last_sync_operational_time
            > self._lab.auto_sync_interval
        ):
            self.sync_operational()

    @check_stale
    @locked
    def sync_interface_operational_if_outdated(self) -> None:
        """Sync interface operational state if auto_sync is enabled and stale."""
        timestamp = time.time()
        if (
            self._lab.auto_sync
            and timestamp - self._last_sync_operational_time
            > self._lab.auto_sync_interval
        ):
            self.sync_interface_operational()

    @property
    @locked
    def state(self) -> str | None:
        """Return the state of the node.

        :returns: The node state (e.g. STARTED, STOPPED) or None if unknown.
        """
        self._lab.sync_states_if_outdated()
        if self._state is None:
            url = self._url_for("state")
            self._state = self._session.get(url).json()["state"]
        return self._state

    @check_stale
    @locked
    def interfaces(self) -> list[Interface]:
        """Return a list of interfaces on the node.

        :returns: All interfaces attached to this node.
        """
        self._lab.sync_topology_if_outdated()
        return [iface for iface in self._lab.interfaces() if iface.node is self]

    @locked
    def physical_interfaces(self) -> list[Interface]:
        """Return a list of physical interfaces on the node.

        :returns: Physical (non-loopback) interfaces on this node.
        """
        self._lab.sync_topology_if_outdated()
        return [iface for iface in self.interfaces() if iface.physical]

    @check_stale
    @locked
    def create_interface(
        self, slot: int | None = None, wait: bool = False
    ) -> Interface:
        """
        Create an interface in the specified slot or, if no slot is given, in the
        next available slot.

        :param slot: The slot in which the interface will be created.
        :param wait: Wait for the creation to complete.
        :returns: The newly created interface.
        """
        return self._lab.create_interface(self, slot, wait=wait)

    @locked
    def next_available_interface(self, index: int = 0) -> Interface | None:
        """
        Return the next available physical interface on this node.

        Note: On XR 9000v, the first two physical interfaces are marked
        as "do not use"... Only the third physical interface can be used
        to connect to other nodes!

        :param index: An optional starting interface index (default: 0).
        :returns: An available physical interface or None if all existing
            ones are connected.
        """
        for iface in self.interfaces()[index:]:
            if not iface.connected and iface.physical:
                return iface
        return None

    @locked
    def peer_interfaces(self) -> list[Interface]:
        """Return a list of interfaces connected to this node.

        :returns: Interfaces on other nodes that are linked to this node's interfaces.
        """
        peer_ifaces = []
        for iface in self.interfaces():
            peer_iface = iface.peer_interface
            if peer_iface is not None and peer_iface not in peer_ifaces:
                peer_ifaces.append(peer_iface)
        return peer_ifaces

    @locked
    def peer_nodes(self) -> list[Node]:
        """Return a list of nodes connected to this node.

        :returns: Nodes that share at least one link with this node.
        """
        return list({iface.node for iface in self.peer_interfaces()})

    @locked
    def links(self) -> list[Link]:
        """Return a list of links connected to this node.

        :returns: All links that have an interface on this node.
        """
        return list(
            {link for iface in self.interfaces() if (link := iface.link) is not None}
        )

    @locked
    def degree(self) -> int:
        """Return the degree of the node (number of links).

        :returns: The number of links connected to this node.
        """
        self._lab.sync_topology_if_outdated()
        return len(self.links())

    @property
    def id(self) -> str:
        """Return the ID of the node.

        :returns: The unique node identifier.
        """
        return self._id

    @property
    def label(self) -> str:
        """Return the label of the node.

        :returns: The human-readable label of the node.
        """
        self._lab.sync_topology_if_outdated()
        return self._label

    @label.setter
    @locked
    def label(self, value: str) -> None:
        """Set the label of the node to the given value.

        :param value: The new label.
        """
        self._set_node_property("label", value)
        self._label = value

    @property
    def x(self) -> int:
        """Return the X coordinate of the node.

        :returns: The X position on the topology canvas.
        """
        self._lab.sync_topology_if_outdated()
        return self._x

    @x.setter
    @locked
    def x(self, value: int) -> None:
        """Set the X coordinate of the node to the given value.

        :param value: The new X position.
        """
        self._set_node_property("x", value)
        self._x = value

    @property
    def y(self) -> int:
        """Return the Y coordinate of the node.

        :returns: The Y position on the topology canvas.
        """
        self._lab.sync_topology_if_outdated()
        return self._y

    @y.setter
    @locked
    def y(self, value: int) -> None:
        """Set the Y coordinate of the node to the given value.

        :param value: The new Y position.
        """
        self._set_node_property("y", value)
        self._y = value

    @property
    def ram(self) -> int | None:
        """Return the RAM size of the node in MiB.

        :returns: RAM in MiB, or None if not applicable.
        """
        self._lab.sync_topology_if_outdated()
        return self._ram

    @ram.setter
    @locked
    def ram(self, value: int) -> None:
        """Set the RAM size of the node to the given value in MiB.

        :param value: The new RAM size in MiB.
        """
        self._set_node_property("ram", value)
        self._ram = value

    @property
    def cpus(self) -> int | None:
        """Return the number of CPUs assigned to the node.

        :returns: CPU count, or None if not applicable.
        """
        self._lab.sync_topology_if_outdated()
        return self._cpus

    @cpus.setter
    @locked
    def cpus(self, value: int) -> None:
        """Set the number of CPUs assigned to the node.

        :param value: The new CPU count.
        """
        self._set_node_property("cpus", value)
        self._cpus = value

    @property
    def cpu_limit(self) -> int | None:
        """Return the CPU limit of the node.

        :returns: CPU limit percentage or None.
        """
        self._lab.sync_topology_if_outdated()
        return self._cpu_limit

    @cpu_limit.setter
    @locked
    def cpu_limit(self, value: int) -> None:
        """Set the CPU limit of the node.

        :param value: The new CPU limit.
        """
        self._set_node_property("cpu_limit", value)
        self._cpu_limit = value

    @property
    def data_volume(self) -> int | None:
        """Return the size (in GiB) of the second HDD.

        :returns: Size in GiB, or None if no second disk.
        """
        self._lab.sync_topology_if_outdated()
        return self._data_volume

    @data_volume.setter
    @locked
    def data_volume(self, value: int) -> None:
        """Set the size (in GiB) of the second HDD.

        :param value: The new data volume size in GiB.
        """
        self._set_node_property("data_volume", value)
        self._data_volume = value

    @property
    def hide_links(self) -> bool:
        """Return whether the node's links should be hidden in UI visualization.

        :returns: True if links are hidden, False otherwise.
        """
        self._lab.sync_topology_if_outdated()
        return self._hide_links

    @hide_links.setter
    def hide_links(self, value: bool) -> None:
        """Set whether the node's links should be hidden in UI visualization.

        :param value: True to hide links, False to show them.
        """
        self._set_node_property("hide_links", value)
        self._hide_links = value

    @property
    def boot_disk_size(self) -> int | None:
        """Return the size of the boot disk in GiB.

        :returns: Boot disk size in GiB, or None if not set.
        """
        self._lab.sync_topology_if_outdated()
        return self._boot_disk_size

    @boot_disk_size.setter
    @locked
    def boot_disk_size(self, value: int) -> None:
        """Set the size of the boot disk in GiB (will expand to this size).

        :param value: The new boot disk size in GiB.
        """
        self._set_node_property("boot_disk_size", value)
        self._boot_disk_size = value

    @property
    def configuration(self) -> str | None:
        """Return the contents of the main configuration file.

        :returns: Main config content, or None if no configuration.
        """
        self._lab.sync_topology_if_outdated(exclude_configurations=False)
        return self._configuration[0].get("content") if self._configuration else None

    @configuration.setter
    def configuration(
        self, value: str | list[dict[str, str]] | dict[str, str] | None
    ) -> None:
        """Set the configuration.

        :param value: Configuration as a string, list of dicts, or dict.
        """
        self._set_node_property("configuration", value)
        self._set_configuration(value)

    def _set_configuration(self, value: str | list | dict | None) -> None:
        """
        Set the content of:
         - the main configuration file if passed a string,
         - one configuration file if passed a dictionary in the format of
        {"name": "filename.txt", "content": "<file content>"},
         - or multiple configuration files if passed a list of above dictionaries.
        Can also use "Main" in place of the filename of the main configuration file.

        :param value: The configuration data in one of three formats.
        :raises TypeError: If value has an unhandled type.
        """
        if self._configuration is None:
            self._configuration = []
        if isinstance(value, str):
            if self._configuration:
                self._configuration[0]["content"] = value
            else:
                self._configuration.append({"name": "Main", "content": value})
        elif isinstance(value, list):
            self._configuration = value
        elif isinstance(value, dict):
            for configuration in self._configuration:
                if configuration["name"] == value["name"]:
                    configuration["content"] = value["content"]
                    break
            else:
                self._configuration.append(value)
        elif value is None:
            self._configuration = []
        else:
            raise TypeError(f"Unhandled type: {type(value)}")

    @property
    def configuration_files(self) -> list[dict[str, str]] | None:
        """Return all configuration files.

        :returns: A list of dicts with "name" and "content" keys, or None.
        """
        self._lab.sync_topology_if_outdated(exclude_configurations=False)
        return deepcopy(self._configuration)

    @property
    def parameters(self) -> dict[str, Any]:
        """Return node parameters.

        :returns: A dictionary of parameter names to values.
        """
        self._lab.sync_topology_if_outdated()
        return self._parameters

    @property
    def pyats_credentials(self) -> dict[str, str | None]:
        """Return pyATS credentials for this node, if configured.

        The value is expected to be a mapping with "username", "password", and
        "enable_password" keys, as provided by the backend.

        :returns: A dict with username, password, enable_password (values may be None).
        """
        self._lab.sync_topology_if_outdated()
        return self._pyats

    @locked
    def set_pyats_credentials(
        self,
        username: str | _Sentinel | None = UNCHANGED,
        password: str | _Sentinel | None = UNCHANGED,
        enable_password: str | _Sentinel | None = UNCHANGED,
    ) -> None:
        """Set pyATS credentials for this node.

        :param username: The username to set, or None to clear it.
        :param password: The password to set, or None to clear it.
        :param enable_password: The enable password to set, or None to clear it.

        This updates the node on the controller with a pyats field whose
        structure matches the backend expectation, typically::

            {
                "username": "<user>",
                "password": "<pass>",
                "enable_password": "<enable_password_pass>"
            }
        """
        pyats = self._pyats.copy()
        if username is not UNCHANGED:
            pyats["username"] = username
        if password is not UNCHANGED:
            pyats["password"] = password
        if enable_password is not UNCHANGED:
            pyats["enable_password"] = enable_password
        self._set_node_property("pyats", pyats)
        self._pyats = pyats

    def update_parameters(self, new_params: dict[str, Any]) -> None:
        """Update node parameters.

        If parameter doesn't exist it will be created. Existing nodes will be updated.
        To delete parameter set its value to None.

        :param new_params: Dictionary of parameter names to values. Use None to delete.
        """
        self._session.patch(self._url_for("node"), json={"parameters": new_params})
        self._parameters.update(new_params)
        for key, value in new_params.items():
            if value is None:
                self._parameters.pop(key, None)

    @property
    def image_definition(self) -> str | None:
        """Return the definition of the image used by this node.

        :returns: The image definition identifier, or None.
        """
        self._lab.sync_topology_if_outdated()
        return self._image_definition

    @image_definition.setter
    @locked
    def image_definition(self, value: str) -> None:
        """Set the definition of the image used by this node.

        :param value: The new image definition identifier.
        """
        self._set_node_property("image_definition", value)
        self._image_definition = value

    @property
    def node_definition(self) -> str:
        """Return the definition of this node.

        :returns: The node definition identifier (e.g. iosv, server).
        """
        self._lab.sync_topology_if_outdated()
        return self._node_definition

    @property
    def pinned_compute_id(self) -> str | None:
        """Return the ID of the compute this node is pinned to.

        :returns: Compute ID or None if not pinned.
        """
        return self._pinned_compute_id

    @pinned_compute_id.setter
    def pinned_compute_id(self, value: str | None) -> None:
        """Set the ID of the compute this node should be pinned to.

        :param value: The compute ID, or None to unpin.
        """
        self._set_node_property("pinned_compute_id", value)
        self._pinned_compute_id = value

    @property
    def priority(self) -> int | None:
        """Return the priority of the node.

        :returns: Launch priority (0-10000), or None.
        """
        self._lab.sync_topology_if_outdated()
        return self._priority

    @priority.setter
    @locked
    def priority(self, value: int | None) -> None:
        """Set the priority of the node (0-10000, or None).

        :param value: The new launch priority, or None.
        """
        self._set_node_property("priority", value)
        self._priority = value

    @property
    def smart_annotations(self) -> dict[str, SmartAnnotation]:
        """Return the tags on this node and their corresponding smart annotations.

        :returns: A mapping of tag name to SmartAnnotation.
        """
        self._lab.sync_topology_if_outdated()
        return {tag: self._lab.get_smart_annotation_by_tag(tag) for tag in self._tags}

    @property
    def compute_id(self) -> str | None:
        """Return the ID of the compute this node is assigned to.

        :returns: Compute ID or None if not yet assigned.
        """
        self._lab.sync_operational_if_outdated()
        return self._operational.get("compute_id")

    @property
    def resource_pool(self) -> str | None:
        """Return the ID of the resource pool if the node is part of a resource pool.

        :returns: Resource pool ID or None.
        """
        self._lab.sync_operational_if_outdated()
        return self._operational.get("resource_pool")

    @property
    def operational(self) -> dict[str, Any]:
        """Return the full operational data as a dictionary.

        :returns: A copy of the operational data dict.
        """
        self._lab.sync_operational_if_outdated()
        return self._operational.copy()

    @property
    def cpu_usage(self) -> int | float:
        """Return the CPU usage of this node.

        :returns: CPU usage percentage (capped at 100).
        """
        self._lab.sync_statistics_if_outdated()
        return min(self.statistics["cpu_usage"], 100)

    @property
    def disk_read(self) -> int:
        """Return the amount of disk read by this node.

        :returns: Disk read in MiB (rounded).
        """
        self._lab.sync_statistics_if_outdated()
        return round(self.statistics["disk_read"] / 1048576)

    @property
    def disk_write(self) -> int:
        """Return the amount of disk write by this node.

        :returns: Disk write in MiB (rounded).
        """
        self._lab.sync_statistics_if_outdated()
        return round(self.statistics["disk_write"] / 1048576)

    @property
    def times(self) -> dict[str, int]:
        """
        Return a copy of the per-state time markers for this node.

        The controller reports STARTED and BOOTED as seconds since the
        node last entered that state (smaller = more recent), and uses
        0 to mean the node has not reached that state. QUEUED follows
        a different convention (time spent in the queue).

        :returns: Mapping of state name (QUEUED/STARTED/BOOTED) to the
            value reported by the controller, empty before the first
            simulation_stats sync.
        """
        self._lab.sync_statistics_if_outdated()
        return self.statistics.get("times") or {}

    @property
    def boot_time(self) -> int:
        """
        Return seconds since this node last entered the BOOTED state.

        :returns: The BOOTED time marker, or 0 if the node has not
            reached BOOTED yet.
        """
        return self.times.get("BOOTED") or 0

    @property
    def started_time(self) -> int:
        """
        Return seconds since this node last entered the STARTED state.

        :returns: The STARTED time marker, or 0 if the node has not
            started yet.
        """
        return self.times.get("STARTED") or 0

    @property
    def queued_time(self) -> int:
        """
        Return the time this node has spent in the QUEUED state.

        :returns: The QUEUED time marker, or 0 if the node was never
            queued.
        """
        return self.times.get("QUEUED") or 0

    @locked
    def get_interface_by_label(self, label: str) -> Interface:
        """
        Get the interface of the node with the specified label.

        :param label: The label of the interface.
        :returns: The interface with the specified label.
        :raises InterfaceNotFound: If no interface with the specified label is found.
        """
        for iface in self.interfaces():
            if iface.label == label:
                return iface
        raise InterfaceNotFound(label)

    @locked
    def get_interface_by_slot(self, slot: int) -> Interface:
        """
        Get the interface of the node with the specified slot.

        :param slot: The slot number of the interface.
        :returns: The interface with the specified slot.
        :raises InterfaceNotFound: If no interface with the specified slot is found.
        """
        for iface in self.interfaces():
            if iface.slot == slot:
                return iface
        raise InterfaceNotFound(slot)

    def get_links_to(self, other_node: Node) -> list[Link]:
        """
        Return all links between this node and another.

        :param other_node: The other node.
        :returns: A list of links between this node and the other node.
        """
        return [link for link in self.links() if other_node in link.nodes]

    def get_link_to(self, other_node: Node) -> Link | None:
        """
        Return one link between this node and another.

        :param other_node: The other node.
        :returns: A link between this node and the other node, if one exists.
        """
        for link in self.links():
            if other_node in link.nodes:
                return link
        return None

    @check_stale
    def wait_until_converged(
        self, max_iterations: int | None = None, wait_time: int | None = None
    ) -> None:
        """
        Wait until the node has converged.

        :param max_iterations: The maximum number of iterations to wait for convergence.
        :param wait_time: The time to wait between iterations.
        :raises RuntimeError: If the node does not converge within the specified number
            of iterations.
        """
        _LOGGER.info("Waiting for node %s to converge.", self._id)
        max_iter = (
            self._lab.wait_max_iterations if max_iterations is None else max_iterations
        )
        wait_time = self._lab.wait_time if wait_time is None else wait_time
        for index in range(max_iter):
            converged = self.has_converged()
            if converged:
                _LOGGER.info("Node %s has converged.", self._id)
                return

            if index % 10 == 0:
                _LOGGER.info(
                    "Node has not converged, attempt %s/%s, waiting...",
                    index,
                    max_iter,
                )
            time.sleep(wait_time)

        msg = f"Node {self._id} has not converged, maximum tries {max_iter} exceeded."
        _LOGGER.error(msg)
        # after maximum retries are exceeded and node has not converged
        # error must be raised - it makes no sense to just log info
        # and let client fail with something else if wait is explicitly
        # specified
        raise RuntimeError(msg)

    @check_stale
    def has_converged(self) -> bool:
        """
        Check if the node has converged.

        :returns: True if the node has converged, False otherwise.
        """
        url = self._url_for("check_if_converged")
        return self._session.get(url).json()

    @check_stale
    def start(self, wait: bool = False) -> None:
        """
        Start the node.

        :param wait: Whether to wait until the node has converged.
        """
        url = self._url_for("start")
        self._session.put(url)
        if self._lab.need_to_wait(wait):
            self.wait_until_converged()

    @check_stale
    def stop(self, wait: bool = False) -> None:
        """
        Stop the node.

        :param wait: Whether to wait until the node has converged.
        """
        url = self._url_for("stop")
        self._session.put(url)
        self._lab.pyats.cleanup(self.label)
        if self._lab.need_to_wait(wait):
            self.wait_until_converged()

    @check_stale
    def wipe(self, wait: bool = False) -> None:
        """
        Wipe the node's disks.

        :param wait: Whether to wait until the node has converged.
        """
        url = self._url_for("wipe_disks")
        self._session.put(url)
        if self._lab.need_to_wait(wait):
            self.wait_until_converged()

    @check_stale
    @_requires_version("2.9.0")
    def clone_image(self) -> dict[str, Any]:
        """
        Clone the node's disks into a new Image definition.

        Requires CML server >= 2.9.

        :returns: The new image definition data from the server.
        """
        url = self._url_for("clone_image")
        return self._session.put(url).json()

    @check_stale
    def extract_configuration(
        self,
        *,
        username: str | None = None,
        password: str | None = None,
        enable_password: str | None = None,
    ) -> None:
        """Update the configuration from the running node.

        Fetches the current configuration from the device and updates the local state.

        Credential overrides require CML server >= 2.11.1; omitting them sends
        no request body, as on older controllers. Supplying overrides on an older
        controller raises :exc:`FeatureNotSupported`.

        :param username: Request-only username override (CML >= 2.11.1).
        :param password: Request-only password override; also used for enable
            authentication unless enable_password is supplied.
        :param enable_password: Request-only enable password override.
            Omitted credentials retain the node's resolved credentials.
            Overrides are never stored in the node or lab configuration.
        """
        url = self._url_for("extract_configuration")
        credentials = self._credential_overrides(
            "extract_configuration", username, password, enable_password
        )
        if credentials:
            self._session.put(url, json=credentials)
        else:
            self._session.put(url)

    @check_stale
    def console_logs(self, console_id: int, lines: int | None = None) -> dict[str, Any]:
        """
        Get the console logs of the node.

        :param console_id: The ID of the console.
        :param lines: Limit the number of lines to retrieve.
        :returns: A dictionary containing the console logs.
        """
        if lines:
            url = self._url_for("console_log_lines", console_id=console_id, lines=lines)
        else:
            url = self._url_for("console_log", console_id=console_id)
        return self._session.get(url).json()

    @check_stale
    def console_key(self, console_number: int = 0) -> dict[str, Any]:
        """
        Get the console key of the node.

        :param console_number: The console number (defaults to 0).
        :returns: The console key data from the API.
        """
        params = {"line": console_number}
        url = self._url_for("console_key")
        return self._session.get(url, params=params).json()

    @check_stale
    def vnc_key(self) -> dict[str, Any]:
        """
        Get the VNC key of the node.

        :returns: The VNC key data from the API.
        """
        url = self._url_for("vnc_key")
        return self._session.get(url).json()

    def remove(self) -> None:
        """Remove the node from the lab and the system."""
        self._lab.remove_node(self)

    @check_stale
    def _remove_on_server(self) -> None:
        """Remove the node from the server via the API."""
        _LOGGER.info("Removing node %s", self)
        url = self._url_for("node")
        self._session.delete(url)

    @check_stale
    def tags(self) -> list[str]:
        """
        Get the tags set on this node.

        :returns: A list of tags. The returned list is a copy; mutating it
            does not affect the node's internal tag state.
        """
        self._lab.sync_topology_if_outdated()
        return list(self._tags)

    @locked
    def add_tag(self, tag: str) -> None:
        """Add a tag to this node.

        :param tag: The tag to add.
        """
        current = self.tags()
        if tag not in current:
            current.append(tag)
            # Push to the server first; only update local state if the PATCH
            # succeeds. Otherwise self._tags would drift from the server on
            # HTTP errors.
            self._set_node_property("tags", current)
            self._tags = current
        try:
            self._lab.get_smart_annotation_by_tag(tag)
        except SmartAnnotationNotFound:
            # Smart annotations will be automatically created serverside for the new
            # tags, so we force a sync to retrieve them
            self._lab._sync_topology(exclude_configurations=True)

    @locked
    def remove_tag(self, tag: str) -> None:
        """Remove a tag from this node.

        :param tag: The tag to remove.
        """
        self._remove_tag_on_server(tag)

        for node in self._lab._nodes.values():
            if tag in node._tags:
                # Tag still exists, smart annotation was not removed
                return

        # Smart annotations for tags removed from all nodes will be automatically
        # removed serverside, so we remove them locally as well
        try:
            annotation = self._lab.get_smart_annotation_by_tag(tag)
        except SmartAnnotationNotFound:
            # get_smart_annotation_by_tag probably happened to sync and removed the
            # annotation already
            return
        self._lab._remove_smart_annotation_local(annotation)

    def _remove_tag_on_server(self, tag: str) -> None:
        """Remove the tag from the node on the server.

        :param tag: The tag to remove.
        """
        current = self.tags()
        current.remove(tag)
        # Push to the server first; only update local state if the PATCH
        # succeeds. Otherwise self._tags would drift from the server on
        # HTTP errors.
        self._set_node_property("tags", current)
        self._tags = current

    def _credential_overrides(
        self,
        method: str,
        username: str | None,
        password: str | None,
        enable_password: str | None,
    ) -> dict[str, str]:
        """Collect the supplied request-only credentials (CML >= 2.11.1).

        Unset values are omitted so the request keeps working on older controllers.
        """
        credentials = {
            key: value
            for key, value in {
                "username": username,
                "password": password,
                "enable_password": enable_password,
            }.items()
            if value is not None
        }
        if credentials:
            _ensure_min_version(
                self,
                "2.11.1",
                f"{type(self).__name__}.{method}() with credential overrides",
            )
        return credentials

    @check_stale
    @_requires_version("2.11.0")
    def run_cli_command(
        self,
        command: str,
        config_command: bool = False,
        serial_port: int = 0,
        timeout: int | None = None,
        *,
        username: str | None = None,
        password: str | None = None,
        enable_password: str | None = None,
    ) -> str:
        """Run an exec or config-mode CLI command on the node.

        The command is executed server-side via Unicon (pyATS) against the
        node's serial console and does not require any local pyATS/Unicon
        installation on the client.

        Requires CML server >= 2.11.0. Credential overrides require >= 2.11.1;
        omitting them keeps the 2.11.0 request body. Supplying overrides on an
        older controller raises :exc:`FeatureNotSupported`.

        :param command: The CLI command to run on the node
            (e.g. "show version" or "interface gi0/0\\nno shut").
        :param config_command: When True, run the command in configuration
            mode (do not include "configure terminal" or "end"). When False
            (the default), run in exec/operational mode.
        :param serial_port: The serial console line/port to use. Defaults
            to 0 (the first serial console).
        :param timeout: Maximum time in seconds to wait for the command to
            finish. Uses the server default when omitted.
        :param username: Request-only username override (CML >= 2.11.1).
        :param password: Request-only password override; also used for enable
            authentication unless enable_password is supplied.
        :param enable_password: Request-only enable password override.
            Omitted credentials retain the node's resolved credentials.
            Overrides are never stored in the node or lab configuration.
        :returns: The command output text.
        """
        url = self._url_for("cli")
        data: dict[str, str | int | bool] = {
            "command": command,
            "config_command": config_command,
            "serial_port": serial_port,
        }
        if timeout is not None:
            data["timeout"] = timeout
        data.update(
            self._credential_overrides(
                "run_cli_command", username, password, enable_password
            )
        )
        return self._session.post(url, json=data).json()

    def _run_pyats_or_delegate_cli(
        self,
        command: str,
        config_command: bool,
        **pyats_params: Any,
    ) -> str:
        if pyats_params or self._session.controller_version < Version("2.11.0"):
            runner = (
                self._lab.pyats.run_config_command
                if config_command
                else self._lab.pyats.run_command
            )
            return runner(self.label, command, **pyats_params)
        warn_run_pyats_use_cli(self._lab.pyats, stacklevel=2)
        return self.run_cli_command(
            command,
            config_command=config_command,
            serial_port=self._lab.pyats.serial_port_for(self.label),
        )

    def run_pyats_command(self, command: str, **pyats_params: Any) -> str:
        """Run a pyATS command in exec mode on the node.

        .. deprecated::
            pyATS support is deprecated and will be removed in a future
            release. Use :meth:`run_cli_command` instead, which requires
            CML server >= 2.11.0 and does not need pyATS/Unicon installed
            locally.

        On CML 2.11.0+ controllers with no custom *pyats_params*, this
        delegates to :meth:`run_cli_command` and does not require a local
        pyATS installation.

        :param command: The command to run (e.g. "show version").
        :param pyats_params: Custom command dialog parameters for PyATS.
        :returns: The output from the device.
        """
        return self._run_pyats_or_delegate_cli(
            command, config_command=False, **pyats_params
        )

    def run_pyats_config_command(self, command: str, **pyats_params: Any) -> str:
        """Run a pyATS command in config mode on the node.

        .. deprecated::
            pyATS support is deprecated and will be removed in a future
            release. Use :meth:`run_cli_command` with ``config_command=True``
            instead, which requires CML server >= 2.11.0 and does not need
            pyATS/Unicon installed locally.

        On CML 2.11.0+ controllers with no custom *pyats_params*, this
        delegates to :meth:`run_cli_command` and does not require a local
        pyATS installation.

        :param command: The command to run (e.g. "interface gi0").
        :param pyats_params: Custom command dialog parameters for PyATS.
        :returns: The output from the device.
        """
        return self._run_pyats_or_delegate_cli(
            command, config_command=True, **pyats_params
        )

    @check_stale
    @locked
    def sync_layer3_addresses(self) -> None:
        """Acquire all layer 3 addresses from the controller.

        For this to work, the device has to be attached to the external network
        in bridge mode and must run DHCP to acquire an IP address.

        If the node is not running or there's an error fetching L3 addresses,
        this method will silently clear the discovered addresses rather than
        raising an exception.
        """
        url = self._url_for("layer3_addresses")
        result = self._session.get(url).json()
        interfaces = result.get("interfaces") or {}
        self.map_l3_addresses_to_interfaces(interfaces)

    @check_stale
    @locked
    def map_l3_addresses_to_interfaces(
        self, mapping: dict[str, dict[str, str]]
    ) -> None:
        """
        Map layer 3 addresses to interfaces.

        This method updates all loaded interfaces on this node:
        - Interfaces present in the mapping get updated with new L3 address info
        - Interfaces NOT present in the mapping get their L3 addresses cleared

        :param mapping: A dictionary mapping MAC addresses to interface information.
        """
        node_interfaces = self.interfaces()

        id_to_mapping = {
            entry["id"]: (mac_address, entry)
            for mac_address, entry in mapping.items()
            if entry.get("id")
        }

        for iface in node_interfaces:
            if iface.id not in id_to_mapping:
                iface._ip_snooped_info = {
                    "mac_address": None,
                    "ipv4": None,
                    "ipv6": None,
                }
                continue

            mac_address, entry = id_to_mapping[iface.id]
            iface._ip_snooped_info = {
                "mac_address": mac_address,
                "ipv4": entry.get("ip4"),
                "ipv6": entry.get("ip6"),
            }

        self._last_sync_l3_address_time = time.time()

    def clear_discovered_addresses(self) -> None:
        """Clear all discovered L3 addresses for this node from the snooper.

        Removes snooped IP addresses from the controller and clears local cache.
        """
        url = self._url_for("layer3_addresses")
        self._session.delete(url)
        self.map_l3_addresses_to_interfaces({})

    @check_stale
    @locked
    def sync_operational(self, response: dict[str, Any] | None = None) -> None:
        """
        Synchronize the operational state of the node.

        :param response: If the operational data was fetched from the server elsewhere,
            it can be passed here to save an API call. Will be fetched automatically
            otherwise.
        """
        if response is None:
            url = self._url_for("operational")
            response = self._session.get(url).json()
        self._operational = response.get("operational") or {}
        # Mirror sync_interface_operational: record when the operational data
        # was refreshed so sync_operational_if_outdated doesn't re-fetch it
        # immediately. Without this, a call to Lab.sync_operational() (which
        # populates every node via sync_operational) would be followed by one
        # redundant per-node GET for each node touched afterward.
        self._last_sync_operational_time = time.time()

    @check_stale
    @locked
    def sync_interface_operational(self) -> None:
        """Synchronize the operational state of the node's interfaces from the API."""
        url = self._url_for("interface_operational")
        response = self._session.get(url).json()
        self._lab.sync_topology_if_outdated()
        for interface_data in response:
            interface = self._lab._interfaces[interface_data["id"]]
            interface._operational = interface_data.get("operational") or {}
        self._last_sync_operational_time = time.time()

    def update(self, node_data: dict[str, Any], exclude_configurations: bool) -> None:
        """
        Update the node with the provided data.

        :param node_data: The data to update the node with.
        :param exclude_configurations: Whether to exclude configuration updates.
        """
        self._update(node_data, exclude_configurations, push_to_server=True)

    @check_stale
    @locked
    def _update(
        self,
        node_data: dict[str, Any],
        exclude_configurations: bool,
        push_to_server: bool = True,
    ) -> None:
        """
        Update the node with the provided data.

        :param node_data: The data to update the node with.
        :param exclude_configurations: Whether to exclude configuration updates.
        :param push_to_server: Whether to push the changes to the server.
        """
        if push_to_server:
            self._set_node_properties(node_data)
        if "data" in node_data:
            node_data = node_data["data"]

        for key, value in node_data.items():
            if key == "id":
                continue
            if key == "configuration":
                if not exclude_configurations:
                    self._set_configuration(value)
                continue
            if key == "operational":
                # events carry partial operational data: merge, don't replace
                self._operational = {**self._operational, **(value or {})}
                continue
            setattr(self, f"_{key}", value)

    def is_active(self) -> bool:
        """
        Check if the node is in an active state.

        :returns: True if the node is in an active state, False otherwise.
        """
        active_states = {"STARTING", "STARTED", "QUEUED", "BOOTED"}
        return self.state in active_states

    def is_booted(self) -> bool:
        """
        Check if the node is booted.

        :returns: True if the node is booted, False otherwise.
        """
        return self.state == "BOOTED"

    def _set_node_property(self, key: str, val: Any) -> None:
        """
        Set a property of the node.

        :param key: The key of the property to set.
        :param val: The value to set.
        """
        _LOGGER.debug("Setting node property %s %s: %s", self, key, val)
        self._set_node_properties({key: val})

    @check_stale
    def _set_node_properties(self, node_data: dict[str, Any]) -> None:
        """
        Set multiple properties of the node.

        :param node_data: A dictionary containing the properties to set.
        """
        url = self._url_for("node")
        self._session.patch(url, json=node_data)
