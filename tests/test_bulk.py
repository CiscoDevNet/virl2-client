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
"""Tests for BulkManagement."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from virl2_client.models.bulk import (
    MAX_ITEMS,
    BulkItem,
    BulkManagement,
    BulkOperationError,
)

LAB_ID = "00000000-0000-4000-a000-00000000000a"


def result_json(*items: tuple[int, str | None, int]) -> dict:
    """Build a server response from (index, id, status) tuples."""
    return {
        "results": [
            {
                "index": index,
                "id": element_id,
                "status": status,
                "data": {"lab_id": LAB_ID} if status == 200 else None,
                "error": None if status == 200 else "nope",
            }
            for index, element_id, status in items
        ]
    }


@pytest.fixture
def labs() -> dict:
    return {}


@pytest.fixture
def session() -> MagicMock:
    return MagicMock()


@pytest.fixture
def client() -> MagicMock:
    return MagicMock()


@pytest.fixture
def bulk(labs: dict, session: MagicMock, client: MagicMock) -> BulkManagement:
    return BulkManagement(labs, session, client)


def respond(session: MagicMock, *bodies: dict) -> None:
    session.request.side_effect = [
        MagicMock(json=MagicMock(return_value=b)) for b in bodies
    ]


def test_post_returns_per_element_results_without_raising(
    bulk: BulkManagement, session: MagicMock
) -> None:
    respond(session, result_json((0, "a", 200), (1, "b", 404)))

    result = bulk.post_nodes([{"label": "1"}, {"label": "2"}], populate_interfaces=True)

    assert [item.id for item in result.succeeded] == ["a"]
    assert [item.status for item in result.failed] == [404]
    args, kwargs = session.request.call_args
    assert args == ("POST", "nodes/bulk")
    assert kwargs["params"] == {"populate_interfaces": True}
    assert kwargs["json"] == [{"label": "1"}, {"label": "2"}]
    with pytest.raises(BulkOperationError, match="1 of 2 elements failed"):
        result.raise_for_failures()


def test_large_requests_are_split_and_results_renumbered(
    bulk: BulkManagement, session: MagicMock
) -> None:
    ids = [f"id{i}" for i in range(MAX_ITEMS + 5)]
    respond(
        session,
        result_json(*[(i, ids[i], 200) for i in range(MAX_ITEMS)]),
        result_json(*[(i, ids[MAX_ITEMS + i], 200) for i in range(5)]),
    )

    result = bulk.delete_links(ids)

    assert session.request.call_count == 2
    assert [item.index for item in result] == list(range(MAX_ITEMS + 5))
    assert not result.failed


def test_get_sends_ids_as_body_only_if_selected(
    bulk: BulkManagement, session: MagicMock
) -> None:
    session.request.return_value.json.return_value = ["a"]

    assert bulk.get_labs(with_data=False) == ["a"]
    assert session.request.call_args.kwargs["json"] is None
    assert session.request.call_args.kwargs["params"] == {"with_data": False}

    bulk.get_nodes(["n1"], operational=True)
    assert session.request.call_args.args == ("GET", "nodes")
    assert session.request.call_args.kwargs["json"] == ["n1"]
    assert session.request.call_args.kwargs["params"] == {"operational": True}


def test_remove_nodes_forgets_only_deleted_nodes(
    bulk: BulkManagement, session: MagicMock, labs: dict
) -> None:
    lab = MagicMock()
    lab._nodes = {"a": MagicMock(), "b": MagicMock()}
    labs[LAB_ID] = lab
    respond(session, result_json((0, "a", 200), (1, "b", 400)))

    with pytest.raises(BulkOperationError):
        bulk.remove_nodes(["a", "b"])

    lab._remove_node_local.assert_called_once_with(lab._nodes["a"])


def test_create_nodes_returns_synced_objects_and_raises_on_failure(
    bulk: BulkManagement, session: MagicMock, labs: dict
) -> None:
    node = MagicMock()
    lab = MagicMock()
    lab._nodes = {"a": node}
    labs[LAB_ID] = lab
    respond(session, result_json((0, "a", 200), (1, None, 400)))

    with pytest.raises(BulkOperationError) as exc_info:
        bulk.create_nodes([{"lab_id": LAB_ID}, {"lab_id": LAB_ID}])

    lab._sync_topology.assert_called_once_with(exclude_configurations=True)
    assert exc_info.value.elements == [node]
    assert exc_info.value.result.failed[0].status == 400


def test_create_labs_builds_local_labs(
    bulk: BulkManagement, session: MagicMock, client: MagicMock
) -> None:
    respond(session, result_json((0, LAB_ID, 200)))

    labs = bulk.create_labs([{"title": "x"}])

    assert labs == [client._create_local_lab.return_value]
    client._create_local_lab.assert_called_once_with({"lab_id": LAB_ID})


def test_bulk_item_ok() -> None:
    assert BulkItem(0, "a", 200).ok
    assert not BulkItem(0, "a", 403, error="denied").ok


def test_update_labs_uses_the_response_for_joined_labs(
    bulk: BulkManagement, session: MagicMock, labs: dict, client: MagicMock
) -> None:
    joined = MagicMock()
    labs[LAB_ID] = joined
    respond(session, result_json((0, LAB_ID, 200)))

    assert bulk.update_labs([{"id": LAB_ID, "title": "x"}]) == [joined]

    joined._import_lab.assert_called_once_with({"lab_id": LAB_ID}, created=True)
    joined._sync_topology.assert_not_called()
    client.join_existing_lab.assert_not_called()
