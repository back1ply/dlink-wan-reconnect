"""dlink-wan-reconnect: clear the WE/TE Data quota redirect on a D-Link DSL-X1852E."""

from __future__ import annotations

import argparse
import getpass
import importlib.metadata
import json
import os
import sys
import time
from dataclasses import asdict
from pathlib import Path

from .router import Router, RouterError, check_redirect


def _password(args: argparse.Namespace) -> str:
    if args.password_file:
        return Path(args.password_file).read_text(encoding="utf-8").strip()
    if os.environ.get("ROUTER_PASS"):
        return os.environ["ROUTER_PASS"]
    if sys.stdin.isatty():
        return getpass.getpass("router password: ")
    raise RouterError("no password: set ROUTER_PASS or pass --password-file")


def _router(args: argparse.Namespace) -> Router:
    router = Router(args.router, args.user, _password(args))
    router.login()
    return router


def _emit(args: argparse.Namespace, payload: dict, text: str) -> None:
    print(json.dumps(payload, indent=2) if args.json else text)


def cmd_check(args: argparse.Namespace) -> int:
    redirected, detail = check_redirect()
    _emit(
        args,
        {"redirected": redirected, "detail": detail},
        ("quota redirect ACTIVE: " if redirected else "no redirect: ") + detail,
    )
    return 1 if redirected else 0


def cmd_status(args: argparse.Namespace) -> int:
    router = _router(args)
    wans, uptime = router.wans(), router.uptime()
    lines = [f"  {'NAME':<22} {'MODE':<7} {'STATUS':<7} {'IPV4':<16} GATEWAY"]
    for w in wans:
        mark = "*" if w.active else " "
        lines.append(f"{mark} {w.name:<22} {w.mode:<7} {w.status:<7} {w.ipv4:<16} {w.gateway}")
    if uptime is not None:
        lines.append(f"connection uptime: {uptime // 3600}h{uptime % 3600 // 60:02d}m")
    _emit(args, {"wans": [asdict(w) for w in wans], "uptime_seconds": uptime}, "\n".join(lines))
    return 0


def _wait_online(deadline: float) -> tuple[bool, str]:
    """Poll until 1.1.1.1 answers again; return its final redirect state."""
    while time.monotonic() < deadline:
        time.sleep(5)
        try:
            return check_redirect(timeout=4)
        except RouterError:
            continue
    raise RouterError("internet did not come back in time")


def cmd_reconnect(args: argparse.Namespace) -> int:
    router = _router(args)
    active = next((w for w in router.wans() if w.active), None)
    before = active.ipv4 if active else "-"
    plan = f"reboot router {args.router} (current WAN IP {before}); Wi-Fi drops for ~2 min"
    if args.dry_run:
        _emit(args, {"dry_run": True, "plan": plan}, f"would {plan}")
        return 0
    if not args.yes:
        if not sys.stdin.isatty():
            raise RouterError("refusing to reboot without --yes when not run from a terminal")
        if input(f"{plan}. Continue? [y/N] ").strip().lower() != "y":
            print("cancelled")
            return 1
    router.reboot()
    if not args.json:
        print("rebooting; waiting for the internet to come back ...", flush=True)
    redirected, detail = _wait_online(time.monotonic() + args.timeout)
    after = "-"
    try:
        router.login()
        active = next((w for w in router.wans() if w.active), None)
        after = active.ipv4 if active else "-"
    except RouterError:
        pass
    _emit(
        args,
        {"before_ip": before, "after_ip": after, "redirected": redirected, "detail": detail},
        f"back online: {before} -> {after}; "
        + ("quota redirect STILL ACTIVE" if redirected else "no redirect")
        + f" ({detail})",
    )
    return 1 if redirected else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="dlink-wan-reconnect", description=__doc__)
    parser.add_argument(
        "--version", action="version", version=importlib.metadata.version("dlink-wan-reconnect")
    )
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="print one JSON document")
    auth = argparse.ArgumentParser(add_help=False)
    auth.add_argument("--router", default=os.environ.get("ROUTER_IP", "192.168.1.1"))
    auth.add_argument("--user", default=os.environ.get("ROUTER_USER", "root"))
    auth.add_argument("--password-file", help="read the password from this file")

    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check", parents=[common], help="is the quota redirect active? (exit 1 if so)")
    sub.add_parser("status", parents=[common, auth], help="list WAN connections; * = active")
    rc = sub.add_parser("reconnect", parents=[common, auth], help="reboot the router to redial")
    rc.add_argument("--yes", action="store_true", help="do not ask for confirmation")
    rc.add_argument("--dry-run", action="store_true", help="show what would happen")
    rc.add_argument("--timeout", type=int, default=240, help="seconds to wait (default 240)")
    return parser


COMMANDS = {"check": cmd_check, "status": cmd_status, "reconnect": cmd_reconnect}


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return COMMANDS[args.command](args)
    except RouterError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
