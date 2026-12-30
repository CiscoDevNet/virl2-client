#!/usr/bin/env python3
#
# This file is part of VIRL 2
# Copyright (c) 2019-2026, Cisco Systems, Inc.
# All rights reserved.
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
"""Run CLI commands on a node with ``Node.run_cli_command()``.

Requires a CML 2.11.0+ controller. Commands run server-side, no local
pyATS/Unicon/Netmiko is needed.

Usage: ``run_cli.py <lab-title> <node-label> <command>``

The node must be booted and have pyATS/Unicon metadata in its node definition.
Quote the lab title if it contains spaces. Remaining arguments are joined
into one command, so ``show ip interface brief`` does not need quotes.

Credentials/URL come from the environment (VIRL2_URL, VIRL2_JWT or
VIRL2_USER/VIRL2_PASS).
"""

import sys

from virl2_client import ClientLibrary

_USAGE = (
    "Usage: run_cli.py <lab-title> <node-label> <command>\n"
    "The node must be booted and have pyATS/Unicon metadata in its node definition."
)


def parse_args(argv: list[str]) -> tuple[str, str, str]:
    """Return ``(title, label, command)`` from ``sys.argv``-style *argv*."""
    if len(argv) < 4:
        print(_USAGE, file=sys.stderr)
        raise SystemExit(2)
    return argv[1], argv[2], " ".join(argv[3:])


def main(title: str, label: str, command: str) -> None:
    client = ClientLibrary()
    lab = client.find_labs_by_title(title)[0]
    lab.wait_until_lab_converged()
    node = lab.get_node_by_label(label)
    print(node.run_cli_command(command))


if __name__ == "__main__":
    main(*parse_args(sys.argv))
