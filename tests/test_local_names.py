"""local_names.py (ARCHITECTURE #70): the answer parser, the one-shot query and the getaddrinfo wrapper.
No real network and no real waiting."""
import socket
import struct

import pytest

from mirrordash_core import local_names as ln


def name_bytes(name: str) -> bytes:
    return b"".join(bytes([len(p)]) + p.encode() for p in name.split(".")) + b"\x00"


def record(owner: bytes, address: str, ttl: int, rtype: int = 1, rclass: int = 0x8001) -> bytes:
    rdata = socket.inet_aton(address)
    return owner + struct.pack("!HHIH", rtype, rclass, ttl, len(rdata)) + rdata


def answer(query_id=7, flags=0x8400, records=(), question=True, counts=None) -> bytes:
    head = struct.pack("!6H", query_id, flags, 1 if question else 0, *(counts or (len(records), 0, 0)))
    body = name_bytes("ha.local") + struct.pack("!HH", 1, 1) if question else b""
    return head + body + b"".join(records)


POINTER = b"\xc0\x0c"  # the question's name, at offset 12


def test_parse_reads_compressed_names_and_the_smallest_ttl():
    packet = answer(records=[record(POINTER, "192.168.1.9", 120), record(POINTER, "192.168.1.2", 60),
                             record(POINTER, "192.168.1.2", 90)])
    assert ln.parse_a_records(packet, 7, "HA.local.") == (["192.168.1.2", "192.168.1.9"], 60)


def test_parse_refuses_what_is_not_our_answer():
    good = [record(POINTER, "192.168.1.9", 120)]
    assert ln.parse_a_records(answer(query_id=8, records=good), 7, "ha.local") is None
    assert ln.parse_a_records(answer(flags=0, records=good), 7, "ha.local") is None
    other = name_bytes("other.local")
    assert ln.parse_a_records(answer(records=[record(other, "1.2.3.4", 5)]), 7, "ha.local") is None
    assert ln.parse_a_records(answer(records=[record(POINTER, "1.2.3.4", 5, rtype=28)]), 7, "ha.local") is None


def test_parse_survives_broken_packets():
    packet = answer(records=[record(POINTER, "192.168.1.9", 120)])
    for cut in range(len(packet)):
        assert ln.parse_a_records(packet[:cut], 7, "ha.local") is None
    assert ln.parse_a_records(packet[:-3], 7, "ha.local") is None
    loop = struct.pack("!6H", 7, 0x8400, 0, 1, 0, 0) + b"\xc0\x0c" + b"\x00" * 10  # points at itself
    assert ln.parse_a_records(loop, 7, "ha.local") is None


class FakeSocket:
    """Answers after `answer_on` sends (None: never); the clock moves by the wait of each timed-out receive."""
    instances: list = []

    def __init__(self, *args):
        self.sent, self.closed, self.timeout = [], False, None
        FakeSocket.instances.append(self)

    def bind(self, addr):
        self.bound = addr

    def setsockopt(self, *args):
        self.options = [*getattr(self, "options", []), args]

    def settimeout(self, value):
        self.timeout = value

    def sendto(self, data, addr):
        if FakeSocket.error:
            raise OSError("network down")
        self.sent.append((data, addr))

    def recvfrom(self, size):
        if FakeSocket.answer_on is not None and len(self.sent) >= FakeSocket.answer_on:
            query_id = struct.unpack("!H", self.sent[0][0][:2])[0]
            return answer(query_id=query_id, records=[record(POINTER, "192.168.1.9", 100)]), ("192.168.1.9", 5353)
        clock.now += self.timeout
        raise TimeoutError

    def close(self):
        self.closed = True


class Clock:
    now = 1000.0


clock = Clock()


@pytest.fixture
def fake(monkeypatch):
    FakeSocket.instances, FakeSocket.answer_on, FakeSocket.error = [], None, False
    clock.now = 1000.0
    monkeypatch.setattr(ln.socket, "socket", FakeSocket)
    monkeypatch.setattr(ln.time, "monotonic", lambda: clock.now)
    return FakeSocket


def test_query_finds_the_answer_to_the_second_send(fake):
    fake.answer_on = 2
    assert ln.query_local("ha.local") == (["192.168.1.9"], 100)
    sock = fake.instances[0]
    assert len(sock.sent) == 2 and sock.sent[0][1] == ("224.0.0.251", 5353) and sock.closed
    assert sock.bound == ("", 0)


def test_query_gives_up_after_three_sends(fake):
    assert ln.query_local("ha.local") is None
    assert len(fake.instances[0].sent) == 3 and fake.instances[0].closed
    assert clock.now == pytest.approx(1000.75)


def test_query_error_and_bad_names_give_none(fake):
    fake.error = True
    assert ln.query_local("ha.local") is None and fake.instances[0].closed
    fake.instances.clear()
    assert ln.query_local("example.com") is None
    assert ln.query_local("a" * 64 + ".local") is None
    assert ln.query_local("a..local") is None
    assert fake.instances == []


# The wrapper, called directly

@pytest.fixture
def wrapper(monkeypatch):
    calls = []

    def real(host, port, family=0, type=0, proto=0, flags=0):
        calls.append((host, port, family, type, proto, flags))
        if isinstance(host, str) and host.endswith(".local") and not flags & socket.AI_NUMERICHOST and family != socket.AF_INET6:
            raise socket.gaierror("no such name")
        return [(socket.AF_INET, type, proto, "", (host, port))]

    queries = []
    monkeypatch.setattr(ln, "_real_getaddrinfo", real)
    monkeypatch.setattr(ln, "_known", {})
    monkeypatch.setattr(ln, "_cache", {})
    monkeypatch.setattr(ln, "_last", {})
    monkeypatch.setattr(ln, "_query_enabled", True)
    monkeypatch.setattr(ln.time, "monotonic", lambda: clock.now)
    clock.now = 1000.0
    result = {"value": (["192.168.1.9"], 100)}

    def fake_query(name):
        queries.append(name)
        return result["value"]

    monkeypatch.setattr(ln, "query_local", fake_query)
    return calls, queries, result


def test_other_lookups_pass_through_untouched(wrapper):
    calls, queries, _ = wrapper
    ln._getaddrinfo("example.com", 80, 0, 1, 6, 2)
    ln._getaddrinfo("ha.local", 80, socket.AF_INET6)
    ln._getaddrinfo("192.168.1.2", 80)
    ln._getaddrinfo(None, 80)
    assert calls == [("example.com", 80, 0, 1, 6, 2), ("ha.local", 80, socket.AF_INET6, 0, 0, 0),
                     ("192.168.1.2", 80, 0, 0, 0, 0), (None, 80, 0, 0, 0, 0)]
    assert queries == []


def test_a_module_process_tries_ipv4_before_the_ipv6_its_sandbox_drops(monkeypatch):
    v6, other_v6 = ((socket.AF_INET6, 1, 6, "", (ip, 443, 0, 0)) for ip in ("2606::1", "2606::2"))
    v4, other_v4 = ((socket.AF_INET, 1, 6, "", (ip, 443)) for ip in ("104.16.0.1", "104.16.0.2"))
    monkeypatch.setattr(ln, "_real_getaddrinfo", lambda *args: [v6, other_v6, v4, other_v4])
    monkeypatch.setattr(ln, "_query_enabled", False)
    assert ln._getaddrinfo("example.com", 443) == [v4, other_v4, v6, other_v6]
    monkeypatch.setattr(ln, "_query_enabled", True)  # the core: the system's order
    assert ln._getaddrinfo("example.com", 443) == [v6, other_v6, v4, other_v4]


def test_known_names_are_answered_without_a_query(wrapper):
    calls, queries, _ = wrapper
    ln.set_known({"HA.local.": ["192.168.1.2", "192.168.1.3"], "empty.local": []})
    out = ln._getaddrinfo("ha.LOCAL", 8123, socket.AF_INET, socket.SOCK_STREAM)
    assert [info[4] for info in out] == [("192.168.1.2", 8123), ("192.168.1.3", 8123)]
    assert queries == [] and calls[0][5] == socket.AI_NUMERICHOST and calls[0][2] == socket.AF_INET
    assert "empty.local" not in ln._known


def test_a_query_answer_has_the_shape_asked_for_and_is_cached_for_its_ttl(wrapper):
    _, queries, _ = wrapper
    out = ln._getaddrinfo("ha.local", 80, 0, socket.SOCK_STREAM, 0, 0)
    assert out == [(socket.AF_INET, socket.SOCK_STREAM, 0, "", ("192.168.1.9", 80))]
    clock.now += 99
    ln._getaddrinfo("ha.local", 80)
    assert queries == ["ha.local"]
    clock.now += 2  # past the TTL of 100
    ln._getaddrinfo("ha.local", 80)
    assert queries == ["ha.local", "ha.local"]


def test_the_cache_is_capped(wrapper):
    _, queries, result = wrapper
    result["value"] = (["192.168.1.9"], 4500)
    ln._getaddrinfo("ha.local", 80)
    clock.now += ln.CACHE_LIMIT + 1
    ln._getaddrinfo("ha.local", 80)
    assert len(queries) == 2


def test_no_answer_uses_the_system_then_the_last_answer(wrapper):
    calls, _, result = wrapper
    result["value"] = None
    with pytest.raises(socket.gaierror):
        ln._getaddrinfo("ha.local", 80)  # nothing known: the original's error
    assert calls[-1][0] == "ha.local"
    result["value"] = (["192.168.1.9"], 100)
    ln._getaddrinfo("ha.local", 80)  # fills the last-known answer
    clock.now += 500
    result["value"] = None
    out = ln._getaddrinfo("ha.local", 80)
    assert out[0][4] == ("192.168.1.9", 80)


def test_without_query_a_lookup_never_asks(wrapper):
    _, queries, _ = wrapper
    ln._query_enabled = False
    with pytest.raises(socket.gaierror):
        ln._getaddrinfo("ha.local", 80)
    assert queries == []


def test_install_is_idempotent_and_sets_the_mode(monkeypatch):
    monkeypatch.setattr(ln, "_installed", False)
    monkeypatch.setattr(ln, "_query_enabled", False)
    monkeypatch.setattr(socket, "getaddrinfo", socket.getaddrinfo)  # restored afterwards
    ln.install(query=True)
    ln.install(query=True)
    assert socket.getaddrinfo is ln._getaddrinfo and ln._query_enabled
