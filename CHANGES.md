# Changes

User-facing changes in the Python client library and its support for the CML
controller API, summarized from the published GitHub releases.

## Version 2.11.0

[GitHub release notes](https://github.com/CiscoDevNet/virl2-client/releases/tag/v2.11.0)

- **Python:** The minimum Python version increased from 3.10 to 3.11. The
  package metadata lists Python 3.11 through 3.15.
- **Authentication:** CML 2.11 adds personal API tokens; creating or revoking
  them requires Enterprise or Education. Pass the token as
  `ClientLibrary(jwtoken=...)` or set `VIRL2_JWT` to use the client's existing
  JWT bearer authentication. On a CML 2.11 controller, the legacy
  `Lab.sync_pyats()` helper can now reuse the active JWT for console SSH when
  no password was supplied. Failed logins that return HTTP 401 now raise
  `InitializationError`, and the client no longer caches write-only
  authentication secrets.
- **Node CLI:** Use `Node.run_cli_command()` to run an exec or configuration
  command on the serial console of a booted node whose definition includes
  pyATS/Unicon metadata. This requires a CML 2.11 controller but does not
  require local pyATS or Unicon. The bundled pyATS dependency was removed,
  and the legacy client-side integration was deprecated.
- **Node definitions:** Administrators can call
  `client.definitions.reload_definitions()` on CML 2.10 or later to reload
  node and image definitions from disk. Helpers that persist node and image
  definitions now return the saved definitions.
- **Packet capture:** `Node.start_capture()`, `Node.capture_status()`,
  `Node.stop_capture()`, and `Node.download_capture()` expose wireless packet
  capture on CML 2.10 or later. The wireless node must be active to start a
  capture. The release also fixes packet capture URLs.
- **Health and timing:** The existing `client.get_system_health()` returns
  the controller's new top-level and per-compute `status` fields and the
  per-compute `missing_nodes_count` and `orphaned_nodes_count` fields on CML
  2.11. `Node.times` exposes the `QUEUED`, `STARTED`, and `BOOTED` markers
  reported in lab simulation statistics. `STARTING` now counts as an active
  node state, and partial operational updates from node events are merged.
- **Controller API:** Dropped client support for endpoints and fields removed
  in the CML 2.11 API. Updated system authentication and LDAP sync, and made
  licensing configuration and registration changes return the effective
  licensing status. Annotations support shadows and `solid`, `dotted`, or
  `dashed` border styles.

## Version 2.10.1

[GitHub release notes](https://github.com/CiscoDevNet/virl2-client/releases/tag/v2.10.1)

- Hardened the client against configuration abuse and a security report.
- Documented `ssl_verify=False` TLS handling.
- Refreshed package dependencies.

## Version 2.10.0

[GitHub release notes](https://github.com/CiscoDevNet/virl2-client/releases/tag/v2.10.0)

- Dropped Python 3.9 support and made the client version check optional.
- Added JWT and RADIUS authentication, keeping the previous login flow for
  older controllers. An incorrect JWT without fallback credentials now raises
  `APIError`. HTTP connections no longer log TLS warnings when HTTP is
  requested explicitly.
- Updated role-based access control and added SSH public-key support for user
  creation and updates, plus `key_path` in pyATS testbeds.
- Added lab repository, lab autostart, and node staging support. Extended
  link conditioning and added link packet capture (keyed by link ID). Added
  an option to clear discovered addresses and fixed handling of `Main` and
  `default` node configurations.
- Added diagnostics support and deprecated calling `get_diagnostics()` with
  no arguments. Compute host details show all running nodes when queried by
  a system administrator. Fixed node-definition retrieval.
- Improved pyATS console switching and reconnects after node restarts, and
  made pyATS configurable per node image definition. Image uploads accept
  `pathlib.Path` and `.tar.gz` files.
- Added a starting interface index and extra parameters when connecting
  nodes. Consolidated exceptions and deprecated the original module names.
- Added backward-compatibility guards for older controllers, including
  compute-host `nodes` fields that older CML releases do not return.

## Version 2.9.1

[GitHub release notes](https://github.com/CiscoDevNet/virl2-client/releases/tag/v2.9.1)

- Fixed storage of node and interface operational data.
- Fixed loading of compute data when accessing the controller property.
- Fixed handling of `Main` and `default` node configurations.

## Version 2.9.0

[GitHub release notes](https://github.com/CiscoDevNet/virl2-client/releases/tag/v2.9.0)

- Added diagnostics support and deprecated calling `get_diagnostics()` with
  no arguments. Consolidated exceptions and deprecated the original module
  names.
- Updated role-based access control and added SSH public-key support for
  user creation and updates, plus `key_path` in pyATS testbeds.
- Added a starting interface index and extra parameters when connecting
  nodes. Fixed node-definition retrieval and made compute host details show
  all running nodes for system administrators.
- Image uploads now accept `pathlib.Path` and `.tar.gz` files.

## Version 2.8.0

[GitHub release notes](https://github.com/CiscoDevNet/virl2-client/releases/tag/v2.8.0)

- Added CML 2.8 support, smart annotations, annotation rotation for ellipses
  and rectangles, custom interface MAC addresses, and
  `Interface.deployed_mac_address`. Removed MAC address block support and
  dropped unused smart-annotation tag and font properties.
- Lab imports now create a new lab even if the title already exists, rather
  than joining the existing lab. Also fixed imports of topologies from older
  CML versions and the `owner` attribute of a joined lab.
- Updated LDAP group handling (including local groups when no group filter
  is set) and switched system authentication changes from `PUT` to `PATCH`.
  Added `group_display_attribute` support.
- Added an environment option to disable TLS verification and improved API
  error reporting. Deprecated remaining offline-mode leftovers.

## Version 2.7.1

[GitHub release notes](https://github.com/CiscoDevNet/virl2-client/releases/tag/v2.7.1)

- Deprecated offline/local labs.
- Fixed user and group handling and added missing user properties.
- Updated dependencies for security fixes.

## Version 2.7.0

[GitHub release notes](https://github.com/CiscoDevNet/virl2-client/releases/tag/v2.7.0)

- Added lab annotations, SMBIOS parameters, compute host pinning (renamed
  from locked compute), support for multiple node configurations, and a
  controller property.
- Fixed `create_node()` regressions with older controllers and spurious
  `NodeNotFound` errors when removing nodes. Creating a lab no longer raises
  a warning. Reduced API calls when syncing operational data and added
  `.iol` image upload support.
- Deprecated licensing certificate support. Annotation updates now apply
  correctly on lab sync.

## Version 2.6.1

[GitHub release notes](https://github.com/CiscoDevNet/virl2-client/releases/tag/v2.6.1)

- Fixed `upload_image_file()` so uploads retain their file extension. This
  release also includes security fixes.

## Version 2.6.0

[GitHub release notes](https://github.com/CiscoDevNet/virl2-client/releases/tag/v2.6.0)

- Added support for maintenance mode, notices, LDAP, link conditioning, and
  changing the read-only status of node definitions.
- Added initial WebSocket support, checks for stale data before operations,
  and support for clearing some values with `None`, mainly in user and group
  management. Deprecated the `json` argument in the node and image
  definitions API.

## Version 2.5.0

[GitHub release notes](https://github.com/CiscoDevNet/virl2-client/releases/tag/v2.5.0)

- Switched the HTTP client from `requests` to `httpx` and added support for
  resource limits. The published wheel is functionally equivalent to the
  client bundled with CML 2.5.0, but the two wheels are not identical.

## Version 2.4.1

[GitHub release notes](https://github.com/CiscoDevNet/virl2-client/releases/tag/v2.4.1)

- Replaced `Lab.sync(with_node_configuration=...)` with
  `Lab.sync(exclude_configurations=...)` and added support for node compute
  IDs.
- Added `Lab.get_interface_by_id()` and new link lookups on nodes and
  interfaces to replace the deprecated `Lab.get_link_by_nodes()` and
  `Lab.get_link_by_interfaces()` methods. On an interface, use `link`,
  `connected`, and `physical` in place of `links()`, `is_connected()` or
  `degree`, and `is_physical`, respectively.

### import_lab()

This PCL function imports an existing topology from a string.  With the new
schema and the use of UUIDs which was introduced in 2.3, the export format of
labs has also changed:

- interfaces are now stored with the nodes and not in a global list anymore
- specific attributes of nodes/interfaces are not stored in a "data" dictionary
  anymore but with the node/interface itself

In 2.4.1, importing or exporting such a lab uses the new representation. The
client still accepts the old representation with a deprecation warning; at
the time, removal of backward compatibility was planned for 2.5.

## Version 2.4.0

[GitHub release notes](https://github.com/CiscoDevNet/virl2-client/releases/tag/v2.4.0)

- Updated the client for the CML 2.4 API and updated the licensing service
  URLs. Fixed pyATS configuration retrieval when a node's actual hostname
  differs from the expected hostname.
- Deprecated offline operation: the controller assigns UUIDs when it creates
  objects, so the client can no longer create them locally. In this release,
  `get_link_by_nodes()` and `get_link_by_interfaces()` are known to be broken.

## Version 2.3.0

[GitHub release notes](https://github.com/CiscoDevNet/virl2-client/releases/tag/v2.3.0)

The release is functionally equivalent to the client bundled with CML 2.3.0.
No user-facing changes are itemized in the published notes.

## Version 2.2.1-post2

[GitHub release notes](https://github.com/CiscoDevNet/virl2-client/releases/tag/v2.2.1-post2)

- Added a progress indicator for image uploads and updated dependencies for
  a security fix. No API changes from 2.2.1.

## Version 2.2.1-update1

[GitHub release notes](https://github.com/CiscoDevNet/virl2-client/releases/tag/v2.2.1-update1)

- Added the missing `requests_toolbelt` dependency.

## Version 2.2.1

[GitHub release notes](https://github.com/CiscoDevNet/virl2-client/releases/tag/v2.2.1)

- Added `logout()` to end the current session, added group, user, and system
  management classes, and added `set_product_license()` to the licensing API.

## Version 2.1.0

[GitHub release notes](https://github.com/CiscoDevNet/virl2-client/releases/tag/v2.1.0)

- Made minor changes to lab ownership handling.
- Added licensing, link conditioning, and node CPU limiting APIs (from the
  2.1.0 release-candidate notes).
- Default username and password changed from `virl2` / `virl2` to `cml2` /
  `cml2cml2`. The client checks the controller version when connecting.
