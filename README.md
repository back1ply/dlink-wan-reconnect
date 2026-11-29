# dlink-wan-reconnect

Clear a stuck **WE / Telecom Egypt (TE Data)** quota redirect on a
**D-Link DSL-X1852E** VDSL router.

After you renew a used-up package, the line can stay stuck on the
`megaplusredirection.tedata.net/VDSL-Redirection_100.html` page. The block is
attached to the router's current PPPoE session, so it lasts until the router
dials a new one. Changing DNS does not help: the redirect also happens when you
open a site by its bare IP address.

This is the D-Link sibling of
[huawei-wan-reconnect](https://github.com/back1ply/huawei-wan-reconnect). The
approach differs because of the firmware:

- The Huawei can switch one WAN connection off and on. On the DSL-X1852E the
  Home page's PPPoE **Disconnect** button is commented out in the firmware, and
  its backend (`Set/home_DipConn.asp`) accepts the request but does nothing to a
  PPPoE-over-PTM line (tested: same IP and uptime afterwards).
- Re-saving the WAN form would redial, but it re-posts the whole ISP-provisioned
  PPPoE config, which risks breaking the line.
- So `reconnect` **reboots the router**. That takes about 2 minutes, during
  which Wi-Fi is down, and always gets a new session.

## Install

Needs Python 3.10+ and no other packages.

```bash
uv tool install git+https://github.com/back1ply/dlink-wan-reconnect
# or, from a clone
pip install .
```

This installs the `dlink-wan-reconnect` command. It can be installed alongside
`huawei-wan-reconnect` without conflict.

## Use

The password is the router's web page password (user `root`).

```bash
export ROUTER_PASS='your-router-password'   # PowerShell: $env:ROUTER_PASS='...'

dlink-wan-reconnect check                # is the quota redirect active? (exit 1 if so)
dlink-wan-reconnect status               # list WAN connections; * marks the active one
dlink-wan-reconnect reconnect --dry-run  # show what it would do
dlink-wan-reconnect reconnect            # reboot, wait, re-check (asks first; --yes skips)
```

Example:

```
$ dlink-wan-reconnect status
  NAME                   MODE    STATUS  IPV4             GATEWAY
* 2_INTERNET_R_VID_      PPPoE   up      203.0.113.5      203.0.113.1
connection uptime: 2h31m

$ dlink-wan-reconnect reconnect --yes
rebooting; waiting for the internet to come back ...
back online: 203.0.113.5 -> 198.51.100.20; no redirect (HTTP 301 -> https://1.1.1.1/)
```

### Options

| Option | Commands | Meaning |
|---|---|---|
| `--router ADDR` | status, reconnect | router address (env `ROUTER_IP`, default `192.168.1.1`) |
| `--user NAME` | status, reconnect | web user (env `ROUTER_USER`, default `root`) |
| `--password-file PATH` | status, reconnect | read the password from a file instead of `ROUTER_PASS` |
| `--yes` | reconnect | no confirmation (required when not run from a terminal) |
| `--dry-run` | reconnect | show the plan, change nothing |
| `--timeout N` | reconnect | seconds to wait for the internet to return (default 240) |
| `--json` | all | print one JSON document on stdout |

Exit codes: `0` ok, `1` redirect still active (or cancelled), `2` error.

## How it talks to the router

- Login: `GET /cgi-bin/Login.asp?User=root&Pwd=<md5(password)>` returns `1` on
  success. The session is tied to your IP address; there is no cookie.
- Status: `/cgi-bin/get/New_GUI/home_internet_status.asp` and
  `home_internet_info.asp` (JavaScript variables, parsed with regexes).
- Reboot: `POST /cgi-bin/New_GUI/Set/reboot_wait.asp` with a fresh
  `sessionKey` from `get_sessionKey.asp` and `reboot_type=1`.
  **`reboot_type=2` is a factory reset.** The tool hard-codes `1`, and nothing
  can change it.

## License

MIT
