"""Serve an independent inspection workspace on the laptop's Wi-Fi address."""
import argparse
from ipaddress import IPv4Interface
import json
import os
import subprocess

import uvicorn

from config import ROOT, Settings
from scripts.wifi_certificate import certificate_files


def detect_wifi():
    command = ("Get-NetIPAddress -InterfaceAlias 'Wi-Fi' -AddressFamily IPv4 -AddressState Preferred "
               "| Select-Object -First 1 IPAddress, PrefixLength | ConvertTo-Json -Compress")
    result = subprocess.run(["powershell.exe", "-NoProfile", "-Command", command],
                            check=True, capture_output=True, text=True, timeout=10)
    address = json.loads(result.stdout)
    return IPv4Interface(f"{address['IPAddress']}/{address['PrefixLength']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("address", nargs="?", type=IPv4Interface,
                        help="Wi-Fi IPv4 address and prefix, e.g. 192.168.1.20/24")
    parser.add_argument("--port", default=8000, type=int)
    parser.add_argument("--https", action="store_true", help="Enable live camera access on phones using a local certificate")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    if not (ROOT / "frontend" / "dist" / "index.html").is_file():
        parser.error("Build the React dashboard with npm.cmd --prefix frontend run build first.")
    try:
        wifi = args.address or detect_wifi()
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        parser.error("Could not detect Wi-Fi. Pass its IPv4 address and prefix explicitly.")
    if wifi.ip.is_loopback or wifi.ip.is_unspecified or wifi.ip.is_multicast or wifi.network.prefixlen == 0:
        parser.error("Use the laptop's Wi-Fi IPv4 address and its network prefix.")

    os.environ["INSPECT_WIFI_INTERFACE"] = str(wifi)
    os.environ["INSPECT_WIFI_PORT"] = str(args.port)
    tls = {}
    if args.https:
        directory = Settings.from_env().data_dir / ".runtime" / "wifi-certificates" / str(wifi.ip)
        try:
            root, cert, key = certificate_files(wifi.ip, directory)
        except ImportError:
            parser.error("Install the cryptography package from requirements-vision.txt to enable HTTPS.")
        tls = {"ssl_certfile": str(cert), "ssl_keyfile": str(key)}
        print(f"Phone trust certificate (transfer only this file): {root}", flush=True)
    scheme = "https" if args.https else "http"
    print(f"Wi-Fi dashboard: {scheme}://{wifi.ip}:{args.port}", flush=True)
    uvicorn.run("app:app", host=str(wifi.ip), port=args.port, proxy_headers=False, **tls)


if __name__ == "__main__":
    main()
