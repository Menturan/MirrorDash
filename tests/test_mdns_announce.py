"""The mirror repeating its .local address (features/wifi/announce.py): no real network, no real sleeping."""
import asyncio
import json
import struct
from unittest.mock import AsyncMock

import pytest

from mirrordash_core.features.wifi import announce

BUSCTL = (0, 's "mirrordash.local"\n', "")
IP_JSON = json.dumps([
    {"ifname": "wlan0", "addr_info": [{"local": "192.0.2.10"}]},
    {"ifname": "eth0", "addr_info": [{"local": "192.0.2.20"}]},
])


def test_packet_is_an_authoritative_a_record_with_cache_flush():
    packet = announce.build_packet("mirrordash.local", "192.0.2.10")
    assert struct.unpack("!HHHHHH", packet[:12]) == (0, 0x8400, 0, 1, 0, 0)
    assert packet[12:].startswith(b"\x0amirrordash\x05local\x00")
    rest = packet[12 + 18:]
    assert struct.unpack("!HHIH", rest[:10]) == (1, 0x8001, 120, 4)
    assert rest[10:] == bytes([192, 0, 2, 10])


def test_packet_refuses_a_bad_label():
    assert announce.build_packet("a" * 64 + ".local", "192.0.2.10") is None
    assert announce.build_packet("a..local", "192.0.2.10") is None


def test_host_name_parser():
    assert announce.parse_host_name(0, 's "mirrordash.local"\n') == "mirrordash.local"
    assert announce.parse_host_name(0, 's "mirrordash-2.local"') == "mirrordash-2.local"
    assert announce.parse_host_name(1, 's "mirrordash.local"') is None
    assert announce.parse_host_name(0, "garbage") is None
    assert announce.parse_host_name(0, 's "mirrordash"') is None


def test_address_parser():
    assert announce.parse_addresses(IP_JSON) == [("wlan0", "192.0.2.10"), ("eth0", "192.0.2.20")]
    assert announce.parse_addresses("not json") == []
    assert announce.parse_addresses('{"a": 1}') == []
    assert announce.parse_addresses('[{"ifname": "x"}, {"ifname": "y", "addr_info": [{"local": "bad"}]}]') == []


def fake_commands(monkeypatch, busctl=BUSCTL):
    async def run(*command, **_):
        return busctl if command[0] == "busctl" else (0, IP_JSON, "")
    monkeypatch.setattr(announce, "run_command", run)


def test_round_sends_one_packet_per_address(monkeypatch):
    fake_commands(monkeypatch)
    sent = []
    monkeypatch.setattr(announce, "send_packets", sent.append)
    asyncio.run(announce.AddressAnnouncer().announce())
    assert sent == [[("192.0.2.10", announce.build_packet("mirrordash.local", "192.0.2.10")),
                     ("192.0.2.20", announce.build_packet("mirrordash.local", "192.0.2.20"))]]


def test_round_without_a_name_sends_nothing(monkeypatch):
    fake_commands(monkeypatch, busctl=(127, "", "busctl: not found"))
    sent = []
    monkeypatch.setattr(announce, "send_packets", sent.append)
    asyncio.run(announce.AddressAnnouncer().announce())
    assert sent == []


def test_a_failing_sender_does_not_end_the_loop(monkeypatch):
    fake_commands(monkeypatch)
    calls = []

    def fail(_):
        calls.append(1)
        raise OSError("network down")
    monkeypatch.setattr(announce, "send_packets", fail)

    async def stop_after_two(_):
        if len(calls) >= 2:
            raise asyncio.CancelledError
    monkeypatch.setattr(announce.asyncio, "sleep", stop_after_two)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(announce.AddressAnnouncer()._run())
    assert len(calls) == 2


def test_dev_mode_starts_no_task(monkeypatch):
    monkeypatch.setenv("MIRRORDASH_DEV", "1")
    announcer = announce.AddressAnnouncer()
    asyncio.run(announcer.start())
    assert announcer._task is None


def test_start_creates_a_task_on_a_mirror(monkeypatch):
    monkeypatch.delenv("MIRRORDASH_DEV", raising=False)
    monkeypatch.setattr(announce.AddressAnnouncer, "_run", AsyncMock())

    async def go():
        announcer = announce.AddressAnnouncer()
        await announcer.start()
        assert announcer._task is not None
        await announcer.stop()
    asyncio.run(go())
