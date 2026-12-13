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
"""
Bulk operations on labs, nodes and links (CML 2.12+).

A bulk request carries many elements and is answered with one result per element.
Elements fail independently: the ones that succeeded are kept on the server.

Two flavors of each operation exist:

* ``get_*``, ``post_*``, ``patch_*``, ``delete_*`` and ``put_*`` are thin wrappers
  of the REST endpoints. They return a :class:`BulkResult` and never raise for a
  failed element, inspect :attr:`BulkResult.failed` (or call
  :meth:`BulkResult.raise_for_failures`).
* ``fetch_*``, ``create_*``, ``update_*`` and ``remove_*`` also keep the local
  lab objects in sync and return them. They raise :class:`BulkOperationError` if
  any element failed, after the local state of the successful ones was updated.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from ..exceptions import LabNotFound, VirlException

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator

    import httpx2

    from ..virl2_client import ClientLibrary
    from .lab import Lab
    from .link import Link
    from .node import Node

# the server rejects larger requests as a whole
MAX_ITEMS = 1000


@dataclass(frozen=True)
class BulkItem:
    """The outcome of one element of a bulk request."""

    index: int
    """Position of the element in the request."""
    id: str | None
    """ID of the element, if known (for failed creates it is not)."""
    status: int
    """HTTP status the equivalent single-element request would have returned."""
    data: Any = None
    """Element data (create and update only)."""
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None and 200 <= self.status < 300


@dataclass(frozen=True)
class BulkResult:
    """Per-element outcomes of a bulk request, in request order."""

    items: list[BulkItem] = field(default_factory=list)

    def __iter__(self) -> Iterator[BulkItem]:
        return iter(self.items)

    def __len__(self) -> int:
        return len(self.items)

    @property
    def succeeded(self) -> list[BulkItem]:
        return [item for item in self.items if item.ok]

    @property
    def failed(self) -> list[BulkItem]:
        return [item for item in self.items if not item.ok]

    def raise_for_failures(self) -> None:
        if self.failed:
            raise BulkOperationError(self)


class BulkOperationError(VirlException):
    """Raised when some elements of a bulk request failed."""

    def __init__(self, result: BulkResult, elements: list | None = None) -> None:
        self.result = result
        self.elements = elements or []
        """Local objects of the elements that succeeded."""
        failures = "; ".join(
            f"#{item.index} {item.id or ''} [{item.status}] {item.error}"
            for item in result.failed[:5]
        )
        more = f" (+{len(result.failed) - 5} more)" if len(result.failed) > 5 else ""
        super().__init__(
            f"{len(result.failed)} of {len(result)} elements failed: {failures}{more}"
        )


def _chunks(items: list, size: int = MAX_ITEMS) -> Iterator[list]:
    for start in range(0, len(items), size):
        yield items[start : start + size]


class BulkManagement:
    """Bulk operations on labs, nodes and links, see the module documentation."""

    def __init__(
        self, labs: dict[str, Lab], session: httpx2.Client, client: ClientLibrary
    ) -> None:
        self._labs = labs
        self._session = session
        # needed to create and join labs
        self._client = client

    # ------------------------------------------------------------------ transport

    def _send(self, method: str, url: str, items: list, **kwargs: Any) -> BulkResult:
        """Send the elements in requests of the maximum size, join the results."""
        result: list[BulkItem] = []
        for chunk in _chunks(items):
            # a body in GET and DELETE needs the generic request method
            response = self._session.request(method, url, json=chunk, **kwargs)
            offset = len(result)
            result.extend(
                BulkItem(
                    index=offset + item["index"],
                    id=item.get("id"),
                    status=item["status"],
                    data=item.get("data"),
                    error=item.get("error"),
                )
                for item in response.json()["results"]
            )
        return BulkResult(result)

    def _get(self, url: str, ids: list[str] | None, **params: Any) -> list[Any]:
        params = {key: value for key, value in params.items() if value is not None}
        found: list[Any] = []
        for chunk in _chunks(ids) if ids else [None]:
            response = self._session.request("GET", url, json=chunk, params=params)
            found.extend(response.json())
        return found

    # ----------------------------------------------------------------------- labs

    def get_labs(
        self, lab_ids: list[str] | None = None, with_data: bool = True
    ) -> list[dict[str, Any]] | list[str]:
        """
        Get details (or just IDs) of the specified labs, all your labs by default.

        Labs that do not exist or are not accessible are left out.

        :param lab_ids: The lab IDs to select (all if not specified).
        :param with_data: Whether to get lab objects or just IDs.
        :returns: A list of dictionaries with lab properties, or of IDs.
        """
        return self._get("labs", lab_ids, with_data=with_data)

    def fetch_labs(self, lab_ids: list[str] | None = None) -> list[Lab]:
        """
        Join the specified labs (all your labs by default) and return them.

        :param lab_ids: The lab IDs to select (all if not specified).
        :returns: A list of local lab objects.
        """
        ids = lab_ids if lab_ids is not None else self.get_labs(with_data=False)
        return [self._client.join_existing_lab(lab_id) for lab_id in ids]

    def post_labs(self, lab_data: list[dict]) -> BulkResult:
        """
        Create the labs.

        :param lab_data: A list of dictionaries with lab properties (e.g. title).
        :returns: The per-lab results, `data` is the lab as the server returns it.
        """
        return self._send("POST", "labs/bulk", lab_data)

    def create_labs(self, lab_data: list[dict]) -> list[Lab]:
        """
        Create the labs and return them as local lab objects.

        :param lab_data: A list of dictionaries with lab properties (e.g. title).
        :returns: A list of local lab objects.
        :raises BulkOperationError: If any lab was not created.
        """
        result = self.post_labs(lab_data)
        labs = [self._client._create_local_lab(item.data) for item in result.succeeded]
        self._raise_if_failed(result, labs)
        return labs

    def patch_labs(self, lab_data: list[dict]) -> BulkResult:
        """
        Update the labs.

        :param lab_data: A list of dictionaries with the lab `id` and the properties
            to change.
        :returns: The per-lab results, `data` is the updated lab.
        """
        return self._send("PATCH", "labs/bulk", lab_data)

    def update_labs(self, lab_data: list[dict]) -> list[Lab]:
        """
        Update the labs and refresh the local lab objects.

        :param lab_data: A list of dictionaries with the lab `id` and the properties
            to change.
        :returns: A list of local lab objects.
        :raises BulkOperationError: If any lab was not updated.
        """
        result = self.patch_labs(lab_data)
        labs = []
        for item in result.succeeded:
            if lab := self._labs.get(item.id):
                # the response has everything that can change, no need to fetch
                lab._import_lab(item.data, created=True)
            else:
                lab = self._client.join_existing_lab(item.id)
            labs.append(lab)
        self._raise_if_failed(result, labs)
        return labs

    def delete_labs(self, lab_ids: list[str]) -> BulkResult:
        """
        Delete the labs (on the server only).

        :param lab_ids: The lab IDs.
        :returns: The per-lab results.
        """
        return self._send("DELETE", "labs/bulk", lab_ids)

    def remove_labs(self, lab_ids: list[str]) -> None:
        """
        Delete the labs and forget their local objects.

        :param lab_ids: The lab IDs.
        :raises BulkOperationError: If any lab was not deleted.
        """
        result = self.delete_labs(lab_ids)
        for item in result.succeeded:
            if lab := self._labs.get(item.id):
                self._client._remove_lab_local(lab)
        self._raise_if_failed(result)

    def put_labs(self, lab_ids: list[str], action: str) -> BulkResult:
        """
        Start, stop or wipe the labs.

        :param lab_ids: The lab IDs.
        :param action: One of `start`, `stop`, `wipe`.
        :returns: The per-lab results.
        """
        return self._send("PUT", f"labs/bulk/{action}", lab_ids)

    # ---------------------------------------------------------------------- nodes

    def get_nodes(
        self,
        node_ids: list[str] | None = None,
        operational: bool | None = None,
        exclude_configurations: bool | None = None,
    ) -> list[dict[str, Any]]:
        """
        Get the specified nodes, all nodes by default. Requires admin permissions.

        :param node_ids: The node IDs to select (all if not specified).
        :param operational: Whether to include operational data.
        :param exclude_configurations: Whether to exclude node configurations.
        :returns: A list of dictionaries with node properties.
        """
        return self._get(
            "nodes",
            node_ids,
            operational=operational,
            exclude_configurations=exclude_configurations,
        )

    def post_nodes(
        self, node_data: list[dict], populate_interfaces: bool = False
    ) -> BulkResult:
        """
        Create the nodes, possibly in different labs.

        :param node_data: A list of dictionaries with node properties, each with
            the `lab_id`.
        :param populate_interfaces: Whether to create the default interfaces.
        :returns: The per-node results, `data` is the node.
        """
        return self._send(
            "POST",
            "nodes/bulk",
            node_data,
            params={"populate_interfaces": populate_interfaces},
        )

    def create_nodes(
        self, node_data: list[dict], populate_interfaces: bool = False
    ) -> list[Node]:
        """
        Create the nodes and return them as local node objects.

        :param node_data: A list of dictionaries with node properties, each with
            the `lab_id`.
        :param populate_interfaces: Whether to create the default interfaces.
        :returns: A list of local node objects.
        :raises BulkOperationError: If any node was not created.
        """
        result = self.post_nodes(node_data, populate_interfaces)
        nodes = self._sync_nodes(
            result, [item.data["lab_id"] for item in result.succeeded]
        )
        self._raise_if_failed(result, nodes)
        return nodes

    def patch_nodes(self, node_data: list[dict]) -> BulkResult:
        """
        Update the nodes.

        :param node_data: A list of dictionaries with the node `id` and the
            properties to change.
        :returns: The per-node results, `data` is the updated node.
        """
        return self._send("PATCH", "nodes/bulk", node_data)

    def update_nodes(self, node_data: list[dict]) -> list[Node]:
        """
        Update the nodes and refresh the local node objects.

        :param node_data: A list of dictionaries with the node `id` and the
            properties to change.
        :returns: A list of local node objects.
        :raises BulkOperationError: If any node was not updated.
        """
        result = self.patch_nodes(node_data)
        nodes = self._sync_nodes(
            result, [item.data["lab_id"] for item in result.succeeded]
        )
        self._raise_if_failed(result, nodes)
        return nodes

    def delete_nodes(self, node_ids: list[str]) -> BulkResult:
        """
        Delete the nodes (on the server only). Nodes must be wiped first.

        :param node_ids: The node IDs.
        :returns: The per-node results.
        """
        return self._send("DELETE", "nodes/bulk", node_ids)

    def remove_nodes(self, node_ids: list[str]) -> None:
        """
        Delete the nodes and forget their local objects.

        :param node_ids: The node IDs.
        :raises BulkOperationError: If any node was not deleted.
        """
        result = self.delete_nodes(node_ids)
        deleted = {item.id for item in result.succeeded}
        for lab in self._labs.values():
            for node_id in deleted & lab._nodes.keys():
                lab._remove_node_local(lab._nodes[node_id])
        self._raise_if_failed(result)

    def put_nodes(self, node_ids: list[str], action: str) -> BulkResult:
        """
        Start, stop or wipe the nodes.

        :param node_ids: The node IDs.
        :param action: One of `start`, `stop`, `wipe`.
        :returns: The per-node results.
        """
        return self._send("PUT", f"nodes/bulk/{action}", node_ids)

    # ---------------------------------------------------------------------- links

    def get_links(
        self, link_ids: list[str] | None = None, with_data: bool = True
    ) -> list[dict[str, Any]] | list[str]:
        """
        Get details (or just IDs) of the specified links, all accessible by default.

        Links that do not exist or are not accessible are left out.

        :param link_ids: The link IDs to select (all if not specified).
        :param with_data: Whether to get link objects or just IDs.
        :returns: A list of dictionaries with link properties, or of IDs.
        """
        return self._get("links", link_ids, data=with_data)

    def fetch_links(self, link_ids: list[str] | None = None) -> list[Link]:
        """
        Get the specified links and return them as local link objects.

        :param link_ids: The link IDs to select (all if not specified).
        :returns: A list of local link objects.
        """
        data = self.get_links(link_ids)
        return self._sync_links(
            [item["id"] for item in data], [i["lab_id"] for i in data]
        )

    def post_links(self, link_data: list[dict]) -> BulkResult:
        """
        Create the links, possibly in different labs.

        :param link_data: A list of dictionaries with `src_int` and `dst_int`
            interface IDs (and optionally `activate_interfaces`).
        :returns: The per-link results, `data` is the link.
        """
        return self._send("POST", "links/bulk", link_data)

    def create_links(self, link_data: list[dict]) -> list[Link]:
        """
        Create the links and return them as local link objects.

        :param link_data: A list of dictionaries with `src_int` and `dst_int`
            interface IDs (and optionally `activate_interfaces`).
        :returns: A list of local link objects.
        :raises BulkOperationError: If any link was not created.
        """
        result = self.post_links(link_data)
        succeeded = result.succeeded
        links = self._sync_links(
            [item.id for item in succeeded], [item.data["lab_id"] for item in succeeded]
        )
        self._raise_if_failed(result, links)
        return links

    def delete_links(self, link_ids: list[str]) -> BulkResult:
        """
        Delete the links (on the server only).

        :param link_ids: The link IDs.
        :returns: The per-link results.
        """
        return self._send("DELETE", "links/bulk", link_ids)

    def remove_links(self, link_ids: list[str]) -> None:
        """
        Delete the links and forget their local objects.

        :param link_ids: The link IDs.
        :raises BulkOperationError: If any link was not deleted.
        """
        result = self.delete_links(link_ids)
        deleted = {item.id for item in result.succeeded}
        for lab in self._labs.values():
            for link_id in deleted & lab._links.keys():
                lab._remove_link_local(lab._links[link_id])
        self._raise_if_failed(result)

    def put_links(self, link_ids: list[str], action: str) -> BulkResult:
        """
        Start or stop the links.

        :param link_ids: The link IDs.
        :param action: One of `start`, `stop`.
        :returns: The per-link results.
        """
        return self._send("PUT", f"links/bulk/{action}", link_ids)

    # -------------------------------------------------------------------- helpers

    @staticmethod
    def _raise_if_failed(result: BulkResult, elements: list | None = None) -> None:
        if result.failed:
            raise BulkOperationError(result, elements)

    def _sync_labs(self, lab_ids: Iterable[str]) -> list[Lab]:
        """Refresh the topology of the labs, join those not joined yet."""
        labs = []
        for lab_id in dict.fromkeys(lab_ids):
            if lab_id in self._labs:
                lab = self._labs[lab_id]
                lab._sync_topology(exclude_configurations=True)
            else:
                try:
                    lab = self._client.join_existing_lab(lab_id)
                except LabNotFound:
                    continue
            labs.append(lab)
        return labs

    def _sync_nodes(self, result: BulkResult, lab_ids: list[str]) -> list[Node]:
        self._sync_labs(lab_ids)
        nodes = []
        for item in result.succeeded:
            lab = self._labs.get(item.data["lab_id"])
            if lab is not None and item.id in lab._nodes:
                nodes.append(lab._nodes[item.id])
        return nodes

    def _sync_links(self, link_ids: list[str], lab_ids: list[str]) -> list[Link]:
        self._sync_labs(lab_ids)
        links = []
        for link_id, lab_id in zip(link_ids, lab_ids, strict=True):
            lab = self._labs.get(lab_id)
            if lab is not None and link_id in lab._links:
                links.append(lab._links[link_id])
        return links
