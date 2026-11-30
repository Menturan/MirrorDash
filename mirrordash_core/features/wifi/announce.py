# SPDX-License-Identifier: AGPL-3.0-only
"""Repeat the mirror's `<name>.local` address on the home network (ARCHITECTURE.md, "The Mirror Repeats Its .local Address").

Some Wi-Fi routers' firmware delays or drops multicast sent to some Wi-Fi clients, so a phone's or
computer's mDNS query for `<name>.local` reaches the mirror seconds late and times out. What the mirror
sends itself gets out fine. So every 30 seconds it sends an unsolicited mDNS answer with its address
(TTL 120): clients keep it cached and the name resolves at once. The name is read from avahi each
round, because avahi renames itself (`mirrordash-2.local`) after a conflict.
"""

import asyncio
import json
import logging
import os
import socket
import struct

from mirrordash_core.host import run_command

logger = logging.getLogger("mirrordash.core.announce")

ANNOUNCE_EVERY = 30  # seconds: with a TTL of 120, three announcements in a row can be lost
MDNS_GROUP = ("224.0.0.251", 5353)
RECORD_TTL = 120  # avahi's own TTL for host records


def parse_host_name(exit_code: int, output: str) -> str | None:
    """avahi's host name from `busctl call ... GetHostNameFqdn` (`s "mirrordash.local"`), or None."""
    if exit_code != 0:
        return None
    parts = output.strip().split(maxsplit=1)
    if len(parts) != 2 or parts[0] != "s" or len(parts[1]) < 3 or parts[1][0] != '"' or parts[1][-1] != '"':
        return None
    name = parts[1][1:-1]
    return name if name.endswith(".local") and len(name) > len(".local") else None


def parse_addresses(output: str) -> list[tuple[str, str]]:
    """(interface, IPv4 address) pairs from `ip -j -4 addr show`; malformed entries are skipped."""
    try:
        interfaces = json.loads(output)
    except ValueError:
        return []
    pairs: list[tuple[str, str]] = []
    for interface in interfaces if isinstance(interfaces, list) else []:
        try:
            for info in interface["addr_info"]:
                address = info["local"]
                socket.inet_aton(address)
                pairs.append((str(interface["ifname"]), address))
        except (KeyError, TypeError, OSError):
            continue
    return pairs


def build_packet(name: str, address: str) -> bytes | None:
    """One mDNS response with an A record (cache-flush set) for `name`, or None when the name can't be encoded."""
    labels = name.rstrip(".").encode().split(b".")
    if not all(1 <= len(label) <= 63 for label in labels):
        return None
    encoded = b"".join(bytes([len(label)]) + label for label in labels) + b"\0"
    header = struct.pack("!HHHHHH", 0, 0x8400, 0, 1, 0, 0)
    return header + encoded + struct.pack("!HHIH", 1, 0x8001, RECORD_TTL, 4) + socket.inet_aton(address)


def send_packets(packets: list[tuple[str, bytes]]) -> None:
    """Send each packet to the mDNS group out of its address. A fresh socket per round, closed at once:
    mDNS receivers ignore answers not from port 5353, so we bind it, but while a socket on 5353 is open
    the kernel can hand it unicast mDNS packets meant for avahi. Never joins the group."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if hasattr(socket, "SO_REUSEPORT"):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
        sock.bind(("", MDNS_GROUP[1]))
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 255)
        for address, packet in packets:
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(address))
            sock.sendto(packet, MDNS_GROUP)
    finally:
        sock.close()


class AddressAnnouncer:
    def __init__(self) -> None:
        self._task: asyncio.Task | None = None
        self._announced: tuple[str, tuple[str, ...]] | None = None  # (name, addresses) last logged
        self._last_error: str | None = None

    async def announce(self) -> None:
        """One round: read the name and the addresses, send one packet per address."""
        code, output, _ = await run_command(
            "busctl", "call", "org.freedesktop.Avahi", "/", "org.freedesktop.Avahi.Server", "GetHostNameFqdn", timeout=5)
        name = parse_host_name(code, output)
        if not name:
            logger.debug("No avahi host name; nothing to announce.")
            return
        code, output, _ = await run_command("ip", "-j", "-4", "addr", "show", "scope", "global", "up", timeout=5)
        addresses = parse_addresses(output) if code == 0 else []
        packets = [(address, packet) for _, address in addresses if (packet := build_packet(name, address))]
        if not packets:
            return
        send_packets(packets)
        state = (name, tuple(address for address, _ in packets))
        if state != self._announced:
            self._announced = state
            logger.info(f"Announcing {name} at {', '.join(state[1])} every {ANNOUNCE_EVERY} s on the home network")

    async def _run(self) -> None:
        while True:
            try:
                await self.announce()
                self._last_error = None
            except Exception as e:  # a round must never stop the announcer
                if str(e) != self._last_error:  # the same failure every 30 s is logged once
                    logger.warning(f"Announcing the .local address failed: {e}")
                self._last_error = str(e)
            await asyncio.sleep(ANNOUNCE_EVERY)

    async def start(self) -> None:
        if os.getenv("MIRRORDASH_DEV") == "1":  # only a mirror has avahi, and a dev machine's network isn't ours to talk on
            return
        self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            self._task = None


address_announcer = AddressAnnouncer()
