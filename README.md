[![CI](https://github.com/CiscoDevNet/virl2-client/actions/workflows/main.yml/badge.svg)](https://github.com/CiscoDevNet/virl2-client/actions/workflows/main.yml)

# VIRL 2 Client Library

> **Note:** The product has been renamed from *VIRL* to *Cisco Modeling Labs* /
> CML 2.  References to VIRL still exist in the product documentation and within
> code or examples.
>
> The name of the package itself has not been changed.  Throughout the
> documentation it is referred to as "virl2_client",  "Python Client Library" or
> "PCL".

## Introduction

This is the client library for the *Cisco Modeling Labs* Platform
(`virl2_client`). It provides a Python package to programmatically create,
edit, delete and control network simulations on a CML 2 controller.

It is a pure Python implementation that requires Python 3.11 or newer. We've
tested the package with Python 3.11 through 3.15.

The status of the package can be considered **stable**.  Issues with the
software should be raised via the [GitHub issue
tracker](https://github.com/CiscoDevNet/virl2-client/issues).

## Use Case Description

The client library provides a convenient interface to control the life-cycle of
a network simulation. This can be used for automation scripts directly in
Python but also for third party integrations / plugins which need to integrate
with a simulated network. Examples already existing are an [Ansible
plugin](https://github.com/CiscoDevNet/ansible-virl).

## Installation

The package comes in form of a wheel that is downloadable from the CML
2 controller. The package can be installed either from PyPI using

    pip3 install virl2_client

If you want to run CLI commands on devices, use `Node.run_cli_command()`
(requires a CML 2.11.0+ controller). It executes the command server-side via
Unicon and does not require any additional local packages.
On CML 2.11.1+, pass optional keyword arguments `username`, `password`, and
`enable_password` to override credentials for that request only. Omitted fields
retain the resolved node credentials and keep working on CML 2.11.0 (that
release rejects unknown body fields). Supplying overrides on an older
controller raises `FeatureNotSupported`. A supplied password also applies to
enable authentication unless `enable_password` is explicitly supplied. Overrides
are not saved in node/lab configuration. For `run_cli_command()`, supplied
values are redacted from CLI output. `Node.extract_configuration()` accepts the
same optional keyword arguments on CML 2.11.1+; the extracted configuration is
the device's own config and is not redacted. Empty values are rejected by the
controller (as in stored pyATS credentials). Avoid supplying secrets through
command-line arguments or logging request payloads.

Error responses of `run_cli_command()` and `extract_configuration()` differ
between controller versions. CML 2.11.0 returns 400 for all failures. CML 2.11.1
uses 409 (node not booted or console busy), 422 (command or login failed) and
504 (timed out) for those operational errors; 400 remains only for an invalid
request (including empty credentials). The library raises `APIError` (a subclass
of `httpx2.HTTPStatusError`) for these HTTP errors; check
`exc.response.status_code` if you handle specific failures.

> **Deprecated:** The previous approach of installing pyATS locally
> (`pip3 install "virl2_client[pyats]"`) and using `Lab.pyats` /
> `Node.run_pyats_command()` / `Node.run_pyats_config_command()` is
> deprecated and will be removed in a future release. `pyats` is no longer a
> dependency (optional or otherwise) of `virl2_client`; install it separately
> (e.g. `pip3 install pyats unicon`) if you still need this functionality.
> Migrate with `run_pyats_command(cmd)` -> `run_cli_command(cmd)` and
> `run_pyats_config_command(cmd)` -> `run_cli_command(cmd, config_command=True)`.

or, alternatively, the version that is bundled with the CML 2 controller can
be downloaded to the local filesystem and then directly installed via

    pip3 install ./virl2_client-*.whl

The bundled version is available on the index site of the docs when viewed
directly on the CML 2 controller.

Ensure to replace and/or use the correct file name, replacing the wildcard with the
proper version/build information. For example

    pip3 install virl2_client-2.11.0-py3-none-any.whl

We recommend the use of a virtual environment for installation.

> **IMPORTANT**: The version of the Python client library  must be compatible
> with the version of the controller.  If you are running an older controller
> version then it's likely that the latest client library version from PyPI can
> **not** be used.  In this case, you need to either use the version available
> from the controller itself or by specifying a version constraint.
>
> Example: When on a controller version 2.2.x, then you'd need to install with
> `pip3 install "virl2-client<2.3.0"`. This will ensure that the version
> installed is compatible with 2.2.x.

## Usage

The package itself is fairly well documented using *docstrings*. In addition, the
documentation is available in HTML format on the controller itself, via the
"Tools -> Client Library" menu.

## Compatibility

This package and the used API is specific to CML 2. It is not
backwards compatible with VIRL 1.x and therefore can not be used with VIRL
1.x. If you are looking for a convenient tool to interface with the VIRL 1 API
then the [CML Utils tool](https://github.com/CiscoDevNet/virlutils) is
recommended.

## Known Issues

There are no major known issues at this point. See the comment in the *Introduction*
section.  Also, see the *Issues* section in GitHub to learn about known issues or raise new ones, if needed.  Also see [CHANGES](CHANGES.md).

## Getting Help

If you have questions, concerns, bug reports, etc., please create an issue
against the [repository on
GitHub](https://github.com/CiscoDevNet/virl2-client/)

## Getting Involved

We welcome contributions. Whether you fixed a bug, added a new feature or
corrected a typo, all contributions are welcome. General instructions on how to
contribute can be found in the [CONTRIBUTING](CONTRIBUTING.md) file.

## Licensing Info

This code is licensed under the Apache 2.0 License. See [LICENSE](LICENSE) for
details.

## References

This package is part of the CML 2 Network Simulation platform. For details, go
to <https://developer.cisco.com/modeling-labs>. Additional documentation for the
product is available at <https://developer.cisco.com/docs/modeling-labs>
