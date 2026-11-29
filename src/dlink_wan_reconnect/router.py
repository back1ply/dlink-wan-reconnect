"""HTTP client and parsers for the D-Link DSL-X1852E (EcoNet firmware) web UI.

The router keeps an IP-based session: a successful login authorises every later
request from this machine until it times out, so no cookie is involved.
"""

from __future__ import annotations

import hashlib
import http.client
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

# reboot_wait.asp takes reboot_type=1 (reboot) or 2 (FACTORY RESET). Only the
# first is ever sent; there is deliberately no parameter to change it.
_REBOOT_NORMAL = 1

REDIRECT_HOST = "megaplusredirection.tedata.net"
_UA = {"User-Agent": "Mozilla/5.0"}


class RouterError(Exception):
    """Login failed, the router is unreachable, or a reply could not be parsed."""


@dataclass
class Wan:
    name: str
    status: str
    ipv4: str
    gateway: str
    mode: str
    active: bool


def _js_array(text: str, var: str) -> list[str]:
    """Return the items of `vArrayStr = "a,b,"; var <var> = vArrayStr.split(',')`."""
    m = re.search(r'vArrayStr\s*=\s*"([^"]*)";\s*var\s+' + re.escape(var) + r"\s*=", text)
    if not m:
        return []
    return m.group(1).rstrip(",").split(",") if m.group(1) else []


def _js_scalar(text: str, var: str) -> str | None:
    m = re.search(r"var\s+" + re.escape(var) + r'\s*=\s*"([^"]*)"', text)
    return m.group(1) if m else None


def parse_wans(status_js: str, info_js: str) -> list[Wan]:
    """Build the WAN list from home_internet_status.asp and home_internet_info.asp."""
    names = _js_array(status_js, "Wan_WanName")
    states = _js_array(status_js, "Wan_Status4")
    ips = _js_array(status_js, "Wan_IP4")
    gws = _js_array(status_js, "Wan_GateWay4")
    modes = _js_array(info_js, "Wan_ObtMode")
    active_ip = _js_scalar(info_js, "connIP")

    def at(seq: list[str], i: int) -> str:
        return seq[i] if i < len(seq) and seq[i] else "-"

    return [
        Wan(
            name=name,
            status=at(states, i),
            ipv4=at(ips, i),
            gateway=at(gws, i),
            mode=at(modes, i),
            active=bool(active_ip) and at(ips, i) == active_ip,
        )
        for i, name in enumerate(names)
    ]


def parse_uptime(conntime_js: str) -> int | None:
    value = _js_scalar(conntime_js, "connUpTime")
    return int(value) if value and value.isdigit() else None


def check_redirect(timeout: float = 8.0) -> tuple[bool, str]:
    """Request http://1.1.1.1/ (an IP, so DNS cannot interfere) and report the quota redirect.

    Returns (redirected, detail).
    """
    conn = http.client.HTTPConnection("1.1.1.1", timeout=timeout)
    try:
        conn.request("GET", "/", headers=_UA)
        resp = conn.getresponse()
        location = resp.getheader("Location") or ""
    except OSError as exc:
        raise RouterError(f"cannot reach the internet: {exc}") from exc
    finally:
        conn.close()
    redirected = REDIRECT_HOST in location
    return redirected, f"HTTP {resp.status}" + (f" -> {location}" if location else "")


class Router:
    def __init__(self, address: str, user: str, password: str, timeout: float = 8.0):
        self.base = f"http://{address}"
        self.user = user
        self.password = password
        self.timeout = timeout

    def _open(self, req: urllib.request.Request) -> str:
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return resp.read().decode("latin-1")
        except (urllib.error.URLError, OSError) as exc:
            raise RouterError(f"{self.base}: {exc}") from exc

    def get(self, path: str) -> str:
        return self._open(urllib.request.Request(self.base + path, headers=_UA))

    def post(self, path: str, data: dict[str, object]) -> str:
        body = urllib.parse.urlencode(data).encode()
        headers = {**_UA, "Content-Type": "application/x-www-form-urlencoded"}
        return self._open(urllib.request.Request(self.base + path, data=body, headers=headers))

    def login(self) -> None:
        digest = hashlib.md5(self.password.encode()).hexdigest()
        query = urllib.parse.urlencode({"User": self.user, "Pwd": digest})
        if self.get(f"/cgi-bin/Login.asp?{query}").strip() != "1":
            raise RouterError("login failed: wrong user or password")

    def wans(self) -> list[Wan]:
        status = self.get("/cgi-bin/get/New_GUI/home_internet_status.asp")
        info = self.get("/cgi-bin/get/New_GUI/home_internet_info.asp")
        return parse_wans(status, info)

    def uptime(self) -> int | None:
        return parse_uptime(self.get("/cgi-bin/get/New_GUI/home_internet_connTime.asp"))

    def reboot(self) -> None:
        key = self.get("/cgi-bin/get/New_GUI/get_sessionKey.asp").strip()
        if not key.isdigit():
            raise RouterError(f"unexpected session key reply: {key[:40]!r}")
        reply = self.post(
            "/cgi-bin/New_GUI/Set/reboot_wait.asp",
            {"sessionKey": key, "reboot_type": _REBOOT_NORMAL},
        )
        if "OK" not in reply:
            raise RouterError(f"router refused the reboot: {reply.strip()[:80]!r}")
