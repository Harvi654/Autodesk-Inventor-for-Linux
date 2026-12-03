"""Wait for the local endpoint announced by Autodesk Licensing Service."""

import ipaddress
import json
import os
import socket
import sys
import time
from pathlib import Path


DATA = Path("drive_c/ProgramData/Autodesk/AdskLicensingService/AdskLicensingService.data")


def service_address(path):
    try:
        addr = json.loads(path.read_text(encoding="utf-8-sig"))["Addr"]
        host, port = addr.rsplit(":", 1)
        if host.startswith("[") and host.endswith("]"):
            host = host[1:-1]
        if ipaddress.ip_address(host).is_loopback and port.isascii() and port.isdecimal():
            port = int(port)
            if 1 <= port <= 65535:
                return host, port
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        pass
    return None


def wait_for_service(prefix, alive, timeout):
    path = Path(prefix) / DATA
    start = time.monotonic()
    deadline = start + timeout
    while alive():
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        addr = service_address(path)
        if addr:
            try:
                with socket.create_connection(addr, timeout=min(remaining, 0.5)):
                    return time.monotonic() - start
            except OSError:
                pass
        time.sleep(min(max(0, deadline - time.monotonic()), 0.25))
    return None


def wait_timeout():
    return max(0, int(os.environ.get("INV_LICENSING_WAIT", "60")))


def main():
    prefix, pid = sys.argv[1], int(sys.argv[2])

    def alive():
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        return True

    waited = wait_for_service(prefix, alive, wait_timeout())
    if waited is None:
        return 1
    print("Licensing Service answering after %.1fs" % waited)
    return 0


if __name__ == "__main__":
    sys.exit(main())
