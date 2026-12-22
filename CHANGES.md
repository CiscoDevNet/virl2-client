# Changes

Lists the changes in the package as they relate to controller API changes
or functional changes in the package API.  This was started with 2.4.1.

## Version 2.11.0

- **Python:** The minimum Python version increased from 3.10 to 3.11. The
  package metadata lists Python 3.11 through 3.15.
- **Authentication:** CML 2.11 adds personal API tokens; creating or revoking
  them requires Enterprise or Education. Pass the token as
  `ClientLibrary(jwtoken=...)` or set `VIRL2_JWT` to use the client's existing
  JWT bearer authentication. On a CML 2.11 controller, the legacy
  `Lab.sync_pyats()` helper can now reuse the active JWT for console SSH when
  no password was supplied.
- **Node CLI:** Use `Node.run_cli_command()` to run an exec or configuration
  command on the serial console of a booted node whose definition includes
  pyATS/Unicon metadata. This requires a CML 2.11 controller but does not
  require local pyATS or Unicon.
- **Node definitions:** Administrators can call
  `client.definitions.reload_definitions()` on CML 2.10 or later to reload
  node and image definitions from disk.
- **Wireless:** `Node.start_capture()`, `Node.capture_status()`,
  `Node.stop_capture()`, and `Node.download_capture()` expose wireless packet
  capture on CML 2.10 or later. The wireless node must be active to start a
  capture.
- **Health and timing:** The existing `client.get_system_health()` returns
  the controller's new top-level and per-compute `status` fields and the
  per-compute `missing_nodes_count` and `orphaned_nodes_count` fields on CML
  2.11. `Node.times` exposes the `QUEUED`, `STARTED`, and `BOOTED` markers
  reported in lab simulation statistics.

## Version 2.4.1

### import_lab()

This PCL function imports an existing topology from a string.  With the new
schema and the use of UUIDs which was introduced in 2.3, the export format of
labs has also changed:

- interfaces are now stored with the nodes and not in a global list anymore
- specific attributes of nodes/interfaces are not stored in a "data" dictionary
  anymore but with the node/interface itself

Importing / exporting such a lab will use the new representation.  Going
forward, the backward compatibility will be removed with 2.5.  At the moment,
deprecation warnings will be printed in these cases.
