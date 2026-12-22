Examples
=========

This page provides a few simple examples on how to use the VIRL :sup:`2`
Client Library::

    from virl2_client import ClientLibrary
    client = ClientLibrary("https://192.168.1.1", "username", "password")

A custom SSL certificate bundle can be passed in ``ssl_verify``::

    client = ClientLibrary("https://192.168.1.1", "username", "password", ssl_verify="./cert.pem")

You can pass a certificate using the ``CA_BUNDLE`` or ``CML_VERIFY_CERT`` environment variables as well.
Constructor arguments take precedence; environment variables and ``.virlrc`` fill in values that were not provided explicitly.

If no username or password are given then the environment will be checked,
looking for ``VIRL2_USER`` or ``VIRL_USERNAME`` and ``VIRL2_PASS`` or ``VIRL_PASSWORD``, respectively.

It's also possible to pass the URL as an environment variable ``VIRL2_URL`` or ``VIRL_HOST``.

For controllers that ship with a self-signed TLS certificate, prefer pointing
the client at the controller CA (``ssl_verify="./controller-ca.pem"`` or the
``CA_BUNDLE`` environment variable) instead of disabling verification.

Disabling SSL certificate verification entirely (``ssl_verify=False``) is
discouraged and should only be used as a last resort in isolated lab
environments.

Authenticating with a Personal Access Token
-------------------------------------------

For unattended automation, authenticate with a Personal Access Token (PAT)
instead of a username and password. Creating or revoking a PAT requires a CML
Enterprise or Education license. Create the token in the CML UI at
**Settings > API Tokens**, or through the ``/api/v0/access_tokens`` API. Copy
and store the token securely when it is created; it is a bearer credential.

For PAT-only authentication, omit the username and password arguments, unset
``VIRL2_USER``, ``VIRL2_PASS``, and their legacy aliases ``VIRL_USERNAME`` and
``VIRL_PASSWORD``, and remove username and password entries from ``.virlrc`` in
both the working directory and your home directory. Otherwise, the client can
load those credentials even if you leave them out of the constructor.

The simplest option is to put the PAT in the ``VIRL2_JWT`` environment variable,
which the library reads automatically::

    from virl2_client import ClientLibrary

    # VIRL2_JWT is set in the environment; no jwtoken argument is needed.
    client = ClientLibrary("https://cml.example.com")

If the token comes from another source, such as a secrets manager, pass it
explicitly as ``jwtoken`` instead::

    client = ClientLibrary("https://cml.example.com", jwtoken=my_token)

Either way, the client sends the value of ``client.jwtoken`` in the
``Authorization`` header as a Bearer token.

If both a username and password are set, the client uses the PAT but silently
re-authenticates with those credentials when the PAT expires or is revoked.
Using only a PAT ensures that an expired or revoked token fails instead of
falling back to a password.

PATs have a maximum lifetime of 365 days and can be revoked from **Settings >
API Tokens** or through the API. If a PAT expires or is revoked, the controller
returns HTTP 401. Without configured username and password credentials, the
client raises ``APIError`` ("JWT token expired and automatic re-authentication
is not possible") rather than automatically re-authenticating. Create a
replacement PAT and either set ``client.jwtoken`` on the existing client or
recreate the client (updating ``VIRL2_JWT`` only takes effect for a newly
constructed client). Token expiration is determined by the token itself; the
client does not assume a 24-hour lifetime.

No client-library code change is required for PAT authentication.

Creating a lab with nodes and links
-----------------------------------

This creates a lab, adds two nodes, interfaces and a link between them::

    lab = client.create_lab()

    r1 = lab.create_node("r1", "iosv", 50, 100)
    r1.config = "hostname router1"
    r2 = lab.create_node("r2", "iosv", 50, 200)
    r2.config = "hostname router2"

    # create a link between r1 and r2
    r1_i1 = r1.create_interface()
    r2_i1 = r2.create_interface()
    lab.create_link(r1_i1, r2_i1)

    # alternatively, use this convenience function (it creates the interfaces
    # and a *new* link, so use it instead of the lines above, not in addition):
    # lab.connect_two_nodes(r1, r2)

    # start the lab
    lab.start()

    # print nodes and interfaces states:
    for node in lab.nodes():
        print(node, node.state, node.cpu_usage)
        for interface in node.interfaces():
            print(interface, interface.readpackets, interface.writepackets)

    lab.stop()

    lab.wipe()

    lab.remove_node(r2)

    lab.remove()

Stopping all the labs
---------------------

This snippet loops over all labs and stops them::

    for lab in client.all_labs():
        lab.stop()

Getting all lab names
---------------------

Get a list of all the lab names the user owns::

    all_labs_names = [lab.title for lab in client.all_labs()]

Stopping all labs of a User
---------------------------

The following code loops over all labs the user owns, stops the lab,
wipes the lab and then removes the lab from the controller::

    lab_list = client.get_lab_list()
    for lab_id in lab_list:
        lab = client.join_existing_lab(lab_id)
        lab.stop()
        lab.wipe()
        client.remove_lab(lab_id)


Uploading an image disk file
----------------------------

This shows how to upload a local disk file to the controller.
It can then be used with to create a image definition for a
given node type::

    filename = "/Users/username/Desktop/vios-adventerprisek9-m.spa.158-3.m2.qcow2"
    client.definitions.upload_image_file(filename, rename="iosv-test.qcow2")


Running CLI commands on a node
------------------------------

The simplest way to run commands on a device is ``Node.run_cli_command()``
(requires a CML 2.11.0+ controller). The node must be booted and have
pyATS/Unicon metadata in its node definition. The command is executed on the
controller via Unicon, so no local pyATS, Unicon or Netmiko installation is
needed, and prompt, login and paging handling is done for you::

    from virl2_client import ClientLibrary

    # credentials from VIRL2_JWT or VIRL2_USER / VIRL2_PASS
    client = ClientLibrary("https://cml.example.com")

    # this assumes that there's exactly one lab with this title
    lab = client.find_labs_by_title("my_lab")[0]
    lab.wait_until_lab_converged()  # do not send commands to booting nodes

    r1 = lab.get_node_by_label("iosv-0")

    # exec mode
    output = r1.run_cli_command("show ip interface brief")
    print(output)

    # config mode: do not include "configure terminal" / "end"
    r1.run_cli_command("interface gi0/0\nno shutdown", config_command=True)

Use ``serial_port`` to select a console line other than the first one and
``timeout`` (seconds) for slow commands. A runnable version is available in
``examples/run_cli.py``.


Using the Client Library with Netmiko (advanced)
------------------------------------------------

Most users should prefer ``Node.run_cli_command()`` as shown above. Use Netmiko
only if you already have a Netmiko based toolchain or need its features, as it
requires you to handle the terminal server, login and prompts yourself.

The following example shows how the VIRL2 client library
can be combined with `Netmiko <https://github.com/ktbyers/netmiko/>`_.

The code shows how to identify an IOSv node in a specific lab and how to create
crypto keys which require special handling as the creation is done in exec mode
and is interactive::

    import getpass
    import netmiko

    from virl2_client import ClientLibrary

    # credentials of the device in the lab (lab-only defaults, adjust as needed)
    LAB_USERNAME = 'cisco'
    LAB_PASSWORD = 'cisco'
    VIRL_CONTROLLER = 'cml2-controller'
    VIRL_USERNAME = input('username: ')
    VIRL_PASSWORD = getpass.getpass('password: ')

    client = ClientLibrary(VIRL_CONTROLLER,
                           VIRL_USERNAME,
                           VIRL_PASSWORD)

    # this assumes that there's exactly one lab with this title
    our_lab = client.find_labs_by_title('my_lab')[0]
    iosv_node = our_lab.get_node_by_label('iosv-0')

    # open the Netmiko connection via the terminal server
    # (SSH to the controller connects to the terminal server)
    c = netmiko.ConnectHandler(device_type='terminal_server',
                               host=VIRL_CONTROLLER,
                               username=VIRL_USERNAME,
                               password=VIRL_PASSWORD)

    # send CR, get a prompt on terminal server
    c.write_channel('\r')

    # open the connection to the console
    # (the console server expects a path without spaces, so use a lab title
    # without spaces or quote it as required by your console server)
    c.write_channel(f'open /{our_lab.title}/{iosv_node.label}/0\r')

    # router login
    # this makes an assumption that it's required to login
    c.write_channel('\r')
    c.write_channel(LAB_USERNAME + '\r')
    c.write_channel(LAB_PASSWORD + '\r')

    # switch to Cisco IOS mode
    netmiko.redispatch(c, device_type='cisco_ios')
    c.find_prompt()

    # get the list of interfaces
    result = c.send_command('show ip int brief')
    print(result)

    # create the keys
    c.write_channel('enable\r')
    c.write_channel('configure terminal\r')
    result = c.send_command('crypto key generate rsa',
                            expect_string=r'How many bits in the modulus \[512\]\: ')
    print(result)

    # send the key length
    c.write_channel('2048\n')

    # retrieve the result
    c.write_channel('exit\r')
    c.write_channel('disable\r')
    result = c.send_command_timing('show crypto key mypubkey rsa', last_read=2.0)
    print(result)


Tagging and finding nodes
-------------------------

Tags group nodes so they can be addressed together::

    r1.add_tag("core")
    r2.add_tag("core")

    for node in lab.find_nodes_by_tag("core"):
        print(node.label)


Capturing packets on a link
---------------------------

Start a capture on a link, wait for traffic, then fetch the decoded packets or
the PCAP file. Wireless nodes have separate ``Node.start_capture()`` /
``Node.download_capture()`` methods (CML 2.10.0+); those are wireless-only
and do not expose ``get_capture_packets``::

    link = lab.connect_two_nodes(r1, r2)
    link.start_capture(maxpackets=100)
    # ... generate traffic, wait for the capture to finish ...
    packets = link.get_capture_packets()
    with open("capture.pcap", "wb") as f:
        f.write(link.download_capture())
    link.stop_capture()


Controller health and statistics
--------------------------------

::

    print(client.get_system_health())
    print(client.get_system_stats())


Importing a sample lab
----------------------

::

    samples = client.get_sample_labs()  # list of {id, title, ...}
    lab = client.import_sample_lab(samples[0]["id"])


Licensing the System
--------------------

The following example shows how to apply a license to the system using a token
and retrieve licensing status using the VIRL2 client library. Credentials
are taken from the environment when available and prompted for otherwise,
so nothing sensitive has to be written to disk:

.. literalinclude:: ../../examples/licensing.py
    :language: python
    :start-after: limitations under the License.


The output for this would look something like the following (taken from a
2.11 controller, account names and identifiers replaced)::

    {
        "registration": {
            "status": "COMPLETED",
            "smart_account": "Foo",
            "virtual_account": "Bar",
            "expires": "2027-07-01 18:48:04",
            "register_time": {
                "succeeded": null,
                "attempted": "2026-07-01 18:53:03",
                "scheduled": null,
                "status": null,
                "failure": "OK",
                "success": "SUCCESS"
            },
            "renew_time": {
                "succeeded": null,
                "attempted": null,
                "scheduled": "2026-12-28 18:53:02",
                "status": null,
                "failure": null,
                "success": "FAILED"
            },
            "instance_name": "cml-controller.cml.lab"
        },
        "authorization": {
            "status": "IN_COMPLIANCE",
            "expires": "2027-03-09 11:19:03",
            "renew_time": {
                "succeeded": null,
                "attempted": "2026-12-09 11:24:05",
                "scheduled": "2026-12-09 23:24:04",
                "status": "SUCCEEDED",
                "failure": null,
                "success": "SUCCESS"
            }
        },
        "features": [
            {
                "id": "regid.2019-10.com.cisco.CML_ENT_BASE,1.0_15d3393c-846c-4e00-a54e-1ea90f2b2160",
                "name": "CML - Enterprise License",
                "description": "Cisco Modeling Labs - Enterprise License with 20 nodes capacity included",
                "in_use": 1,
                "status": "IN_COMPLIANCE",
                "version": "1.0",
                "min": 0,
                "max": 1,
                "minEndDate": null,
                "maxEndDate": null
            },
            {
                "id": "regid.2019-10.com.cisco.CML_NODE_COUNT,1.0_2607650b-6ca8-46d5-81e5-e6688b7383c4",
                "name": "CML - Expansion Node License",
                "description": "Cisco Modeling Labs - Expansion node capacity for CML Enterprise Servers",
                "in_use": 0,
                "status": "INIT",
                "version": "1.0",
                "min": 0,
                "max": 500,
                "minEndDate": null,
                "maxEndDate": null
            }
        ],
        "reservation_mode": false,
        "transport": {
            "default_ssms": "https://smartreceiver.cisco.com/licservice/license",
            "ssms": "https://smartreceiver.cisco.com/licservice/license",
            "proxy": {
                "server": null,
                "port": null
            }
        },
        "udi": {
            "hostname": "cml2-controller",
            "product_uuid": "00000000-0000-4000-a000-000000000000"
        },
        "product_license": {
            "active": "CML_Enterprise",
            "is_enterprise": true
        }
    }


The example is also available in the ``examples`` directory as ``licensing.py``.


Using Link Conditioning
-----------------------

The next example applies link conditioning to a link identified by the user. It
requires to provide a username, password and a labname. It will then list all
links inside of this lab. The user will then identify a link where the current
link condition will be shown first (or ``{}``, an empty JSON object if there's
none applied). Then the user can enter new values or "None" if the condition
should be removed:

.. literalinclude:: ../../examples/link_conditioning.py
    :language: python
    :start-after: limitations under the License.

The example is also available in the ``examples`` directory as ``link_conditioning.py``.
