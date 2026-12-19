# SPDX-License-Identifier: AGPL-3.0-only
"""Looking up `.local` names by asking for the answer to be sent straight back (ARCHITECTURE #70).

On some Wi-Fi networks multicast sent to the mirror arrives seconds late or not at all, and the system's
lookup (an mDNS daemon that gets its answers by multicast) times out. A one-shot query sent from an
ephemeral port (RFC 6762 sections 5.1 and 6.7) is answered by unicast straight to that port, which
arrives. So the core asks that way first and falls back to the system's lookup.

Module processes are sandboxed (#41): they can't send mDNS, and may reach only the addresses of their
lan-url settings. So they get the core's answers for exactly those names (set_known) and never query.
The sandbox drops IPv6 without a word, so there a name's IPv4 addresses come first: each IPv6 one tried
before them costs the caller its whole timeout.

install() wraps socket.getaddrinfo once per process; in the core everything but an IPv4-capable `.local`
lookup passes through unchanged. This file is shared code and imports no feature.
"""

import random
import socket
import struct
import threading
import time

MDNS_GROUP = ("224.0.0.251", 5353)
SEND_COUNT = 3  # sends per query
SEND_WAIT = 0.25  # seconds to wait for an answer after each send
CACHE_LIMIT = 120  # seconds an answer is kept at most, whatever its TTL says
POINTER_JUMPS = 16  # name compression pointers followed per name

_real_getaddrinfo = socket.getaddrinfo
_lock = threading.Lock()
_installed = False
_query_enabled = False
_known: dict[str, list[str]] = {}  # name -> addresses the wrapper answers first (set_known)
_cache: dict[str, tuple[float, list[str]]] = {}  # name -> (expires on the monotonic clock, addresses)
_last: dict[str, list[str]] = {}  # name -> the last answer a query got


def _normal(name: str) -> str:
    return name.lower().rstrip(".")


def _read_name(packet: bytes, pos: int) -> tuple[str, int] | None:
    """The name at pos and the position after it in the record (compression followed, jumps capped)."""
    labels: list[str] = []
    end = None
    jumps = 0
    while True:
        if pos >= len(packet):
            return None
        length = packet[pos]
        if length & 0xC0 == 0xC0:
            if pos + 1 >= len(packet):
                return None
            if end is None:
                end = pos + 2
            jumps += 1
            if jumps > POINTER_JUMPS:
                return None
            pos = ((length & 0x3F) << 8) | packet[pos + 1]
        elif length & 0xC0:
            return None
        elif length == 0:
            return ".".join(labels), (end if end is not None else pos + 1)
        else:
            if pos + 1 + length > len(packet):
                return None
            labels.append(packet[pos + 1:pos + 1 + length].decode("latin-1"))
            pos += 1 + length


def parse_a_records(packet: bytes, query_id: int, name: str) -> tuple[list[str], int] | None:
    """The IPv4 addresses and the smallest TTL of the A records named `name` in an mDNS answer with this id;
    None for anything else, or a packet that is cut off or malformed."""
    try:
        if len(packet) < 12:
            return None
        ident, flags, qd, an, ns, ar = struct.unpack("!6H", packet[:12])
        if ident != query_id or not flags & 0x8000:
            return None
        pos = 12
        for _ in range(qd):
            parsed = _read_name(packet, pos)
            if parsed is None or parsed[1] + 4 > len(packet):
                return None
            pos = parsed[1] + 4
        wanted = _normal(name)
        addresses: set[str] = set()
        ttl = None
        for _ in range(an + ns + ar):
            parsed = _read_name(packet, pos)
            if parsed is None or parsed[1] + 10 > len(packet):
                return None
            owner, pos = parsed
            rtype, rclass, rttl, rdlength = struct.unpack("!HHIH", packet[pos:pos + 10])
            pos += 10
            if pos + rdlength > len(packet):
                return None
            if rtype == 1 and rclass & 0x7FFF == 1 and rdlength == 4 and _normal(owner) == wanted:
                addresses.add(socket.inet_ntoa(packet[pos:pos + 4]))
                ttl = rttl if ttl is None else min(ttl, rttl)
            pos += rdlength
        if not addresses or ttl is None:
            return None
        return sorted(addresses), ttl
    except (struct.error, ValueError, IndexError):
        return None


def _question(name: str, query_id: int) -> bytes | None:
    encoded = b""
    for label in name.rstrip(".").split("."):
        raw = label.encode("ascii", "ignore") if label.isascii() else b""
        if not 1 <= len(raw) <= 63:
            return None
        encoded += bytes([len(raw)]) + raw
    return struct.pack("!6H", query_id, 0, 1, 0, 0, 0) + encoded + b"\x00" + struct.pack("!HH", 1, 1)


def query_local(name: str) -> tuple[list[str], int] | None:
    """Blocking, at most about SEND_COUNT * SEND_WAIT seconds: a one-shot mDNS query for `name`'s A records
    from an ephemeral port, so the answer comes back by unicast. None when there is none or on any error."""
    name = name.rstrip(".")
    if not name.lower().endswith(".local"):
        return None
    query_id = random.randrange(65536)
    question = _question(name, query_id)
    if question is None:
        return None
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    except OSError:
        return None
    try:
        sock.bind(("", 0))
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 255)
        deadline_per_send = SEND_WAIT
        for _ in range(SEND_COUNT):
            sock.sendto(question, MDNS_GROUP)
            end = time.monotonic() + deadline_per_send
            while (left := end - time.monotonic()) > 0:
                sock.settimeout(left)
                try:
                    packet, _ = sock.recvfrom(9000)
                except TimeoutError:
                    break
                if (found := parse_a_records(packet, query_id, name)) is not None:
                    return found
        return None
    except OSError:
        return None
    finally:
        sock.close()


def install(query: bool) -> None:
    """Wrap socket.getaddrinfo (once per process). query: may send one-shot queries (the core); False
    answers only from set_known (module processes, where a query would be blocked and hang)."""
    global _installed, _query_enabled
    with _lock:
        _query_enabled = query
        if _installed:
            return
        _installed = True
    socket.getaddrinfo = _getaddrinfo


def set_known(hosts: dict[str, list[str]]) -> None:
    """Replace the names that are answered first, from these addresses (empty lists are ignored)."""
    known = {_normal(name): list(addresses) for name, addresses in hosts.items() if addresses}
    with _lock:
        _known.clear()
        _known.update(known)


def _answer(addresses: list[str], port, type_, proto, flags) -> list:
    result: list = []
    for address in addresses:
        result.extend(_real_getaddrinfo(address, port, socket.AF_INET, type_, proto, flags | socket.AI_NUMERICHOST))
    return result


def _getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
    if (not isinstance(host, str) or family not in (socket.AF_UNSPEC, socket.AF_INET)
            or not _normal(host).endswith(".local")):
        found = _real_getaddrinfo(host, port, family, type, proto, flags)
        # A module process. Sorted, not left out: a home-network IPv6 address the owner typed is open to it
        return found if _query_enabled else sorted(found, key=lambda info: info[0] != socket.AF_INET)
    name = _normal(host)
    with _lock:
        known = list(_known.get(name, ()))
        query = _query_enabled
        cached = _cache.get(name)
    if known:
        return _answer(known, port, type, proto, flags)
    if query:
        if cached and time.monotonic() < cached[0]:
            return _answer(cached[1], port, type, proto, flags)
        found = query_local(name)
        if found:
            addresses, ttl = found
            with _lock:
                _cache[name] = (time.monotonic() + min(ttl, CACHE_LIMIT), addresses)
                _last[name] = addresses
            return _answer(addresses, port, type, proto, flags)
    try:
        return _real_getaddrinfo(host, port, family, type, proto, flags)
    except socket.gaierror:
        with _lock:
            last = list(_last.get(name, ()))
        if last:
            return _answer(last, port, type, proto, flags)
        raise
