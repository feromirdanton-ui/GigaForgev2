"""Loaded as sitecustomize in the offline check's private Python environment."""

import sys
from pathlib import Path

MARKER = Path(__file__).with_name("network-attempt")
BLOCKED = {
    "socket.connect",
    "socket.getaddrinfo",
    "socket.gethostbyaddr",
    "socket.gethostbyname",
    "socket.getnameinfo",
    "socket.sendmsg",
    "socket.sendto",
}


def reject_network(event, args):
    # No addresses or payloads in logs. Even a swallowed exception fails the gate.
    if event in BLOCKED:
        MARKER.write_text(event, encoding="utf-8")
        raise RuntimeError(f"Network disabled for offline checks: {event}")


sys.addaudithook(reject_network)
