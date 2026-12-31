import asyncio
import logging
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

import mirrordash_core.features.modules.loader
from mirrordash_core.features.modules.loader import ModuleLoader

# Set recovery delay to 0.01s for fast tests
mirrordash_core.features.modules.loader.MODULE_RESTART_DELAY = 0.01


class FakeLink:
    """instance.py's HostLink without a core: what the modules' helpers call."""
    def __init__(self):
        self.awake = asyncio.Event()
        self.awake.set()
        self.html = AsyncMock()
        self.video_playing = AsyncMock()
        self.video_window = MagicMock()
        self.gpio = AsyncMock()
        self.release_gpio = MagicMock()


class DummyPlugin:
    def __init__(self, config):
        self.config = config
        self.name = "dummy"
        self.translations = config.get("translations", {})
        self.run_count = 0

    async def run_loop(self, broadcast_fn):
        self.run_count += 1
        if self.run_count == 1:
            raise ValueError("First run crash simulation")
        # Keep running
        while True:
            await asyncio.sleep(0.01)


def test_helpers_give_each_module_its_own_translations_and_templates(tmp_path, monkeypatch):
    """Two modules loaded one after the other keep their own translate() and render_template(): the
    helpers are closures over each instance (a late-binding bug once gave every module the last one's),
    and the configured language's file goes over en.json."""
    from mirrordash_core.features.modules.loader import _inject_module_helpers
    from mirrordash_core.features.modules.module_files import load_translations

    for pkg, greeting in (("md_test_a", "Hej"), ("md_test_b", "Hallå")):
        (tmp_path / pkg / "translations").mkdir(parents=True)
        (tmp_path / pkg / "templates").mkdir()
        (tmp_path / pkg / "__init__.py").write_text("")
        (tmp_path / pkg / "translations" / "en.json").write_text('{"greeting": "Hello", "bye": "Bye"}')
        (tmp_path / pkg / "translations" / "sv.json").write_text(f'{{"greeting": "{greeting}"}}')
        (tmp_path / pkg / "templates" / "card.html").write_text(pkg + ": {{ translations.greeting }} {{ show_header }}[{{ heading }}]")
    monkeypatch.syspath_prepend(str(tmp_path))

    instances = []
    for pkg in ("md_test_a", "md_test_b"):
        instance = type("Plugin", (), {})()
        _inject_module_helpers(instance, pkg, load_translations(tmp_path / pkg, "sv"), pkg, {"show_header": False}, FakeLink())
        instances.append(instance)

    a, b = instances
    assert (a.translate("greeting"), b.translate("greeting")) == ("Hej", "Hallå")
    assert a.translate("bye") == "Bye" and a.translate("missing") == "missing" and a.translate("missing", "x") == "x"
    assert a.render_template("card.html") == "md_test_a: Hej False[]"  # no heading text of its own: blank
    assert b.render_template("card.html") == "md_test_b: Hallå False[]"
    assert load_translations(tmp_path / "md_test_a", "en") == {"greeting": "Hello", "bye": "Bye"}


def test_helpers_write_dates_by_the_global_date_format():
    from datetime import date

    from mirrordash_core.features.modules.loader import _inject_module_helpers
    instance = type("Plugin", (), {})()
    _inject_module_helpers(instance, "md_test_d", {}, "md_test_d",
                           {"globals": {"language": "sv", "date_format": "dd/MM/y"}}, FakeLink())
    assert instance.format_date(date(2026, 12, 3), "short", year=True) == "tors 03/12/2026"
    assert instance.date_pattern() == "dd/MM" and instance.date_pattern("long", "long", True) == "EEEE dd/MM/y"
    own = type("Own", (), {"format_date": "mine"})()  # a module's own is kept
    _inject_module_helpers(own, "md_test_d", {}, "md_test_d", {}, FakeLink())
    assert own.format_date == "mine"


def test_render_template_gets_the_heading_and_show_header_of_the_instance(tmp_path, monkeypatch):
    from mirrordash_core.features.modules.defaults import with_defaults
    from mirrordash_core.features.modules.loader import _inject_module_helpers

    (tmp_path / "md_test_c" / "templates").mkdir(parents=True)
    (tmp_path / "md_test_c" / "__init__.py").write_text("")
    (tmp_path / "md_test_c" / "templates" / "card.html").write_text("{{ show_header }}|{{ heading }}")
    monkeypatch.syspath_prepend(str(tmp_path))

    def rendered(config):
        instance = type("Plugin", (), {})()
        _inject_module_helpers(instance, "md_test_c", {}, "md_test_c", config, FakeLink())
        return instance.render_template("card.html")
    assert rendered({}) == "True|"  # core's defaults: heading on, no text of its own
    assert rendered({"show_header": False, "heading": "Kitchen"}) == "False|Kitchen"
    schema = {"properties": {"show_header": {"type": "boolean", "default": False}}}  # the module author's default
    assert rendered(with_defaults({}, schema)) == "False|"
    assert rendered(with_defaults({"show_header": True}, schema)) == "True|"  # the owner's choice wins


def test_the_standard_settings_are_the_final_keys_each_in_a_section():
    from mirrordash_core.forms import STANDARD_SCHEMA

    properties = STANDARD_SCHEMA["properties"]
    assert list(properties) == ["instance_name", "position", "width_percent", "height_percent", "opacity_percent",
                                "overflow", "show_header", "heading", "show_in_privacy", "schedule", "carousel_group", "carousel_interval",
                                "carousel_mode"]
    assert {key: prop["section"] for key, prop in properties.items()} == {
        "instance_name": "name", "position": "placement", "width_percent": "placement", "height_percent": "placement",
        "opacity_percent": "placement", "overflow": "placement", "show_header": "heading", "heading": "heading", "show_in_privacy": "when",
        "schedule": "when", "carousel_group": "when", "carousel_interval": "when",
        "carousel_mode": "when"}
    assert (properties["width_percent"]["min_label"], properties["width_percent"]["unit"]) == ("Auto", "%")
    overflow = properties["overflow"]
    assert (overflow["enum"], overflow["enum_titles"], overflow["default"], overflow["title"]) == (
        ["scroll", "fade"], ["Scroll", "Fade"], "scroll", "When it doesn't fit")
    assert properties["carousel_interval"]["show_if"] == {"carousel_group": {"not": [""]}}
    assert properties["opacity_percent"]["minimum"] == 10 and properties["show_header"]["title"] == "Show heading"
    assert not {"max_width", "max_height", "z_index", "opacity", "enabled"} & set(properties)


def test_a_modules_default_for_a_standard_key_replaces_the_cores():
    from mirrordash_core.forms import (
        MODULE_DEFAULT_KEYS,
        STANDARD_SCHEMA,
        standard_schema_for,
    )

    module = {"properties": {"show_header": {"type": "boolean", "default": False, "title": "Own"},
                             "overflow": {"default": "fade"}, "heading": {"type": "string"},  # no default: core's
                             "city": {"type": "string", "default": "Oslo"}}}  # not a standard key: ignored
    properties = standard_schema_for(module)["properties"]
    assert properties["show_header"]["default"] is False and properties["show_header"]["title"] == "Show heading"
    assert properties["overflow"]["default"] == "fade" and properties["heading"]["default"] == ""
    assert "city" not in properties and properties["opacity_percent"]["default"] == 100
    assert STANDARD_SCHEMA["properties"]["overflow"]["default"] == "scroll"  # core's own is left alone
    # the size is the owner's (or the module's preferred_width), no module default
    sized = standard_schema_for({"properties": {"width_percent": {"default": 40}, "height_percent": {"default": 40}}})["properties"]
    assert sized["width_percent"]["default"] == 0 and sized["height_percent"]["default"] == 0
    assert "width_percent" not in MODULE_DEFAULT_KEYS and "height_percent" not in MODULE_DEFAULT_KEYS
    assert standard_schema_for({})["properties"] == STANDARD_SCHEMA["properties"]


def test_placement_gives_the_new_keys_with_the_modules_defaults():
    from mirrordash_core.features.modules.client import PLACEMENT_KEYS, placement

    assert placement({}, "w") == {"position": "middle_center", "module": "w", "carousel_group": None, "carousel_interval": 15,
                                  "carousel_mode": "turns", "width_percent": 0, "height_percent": 0, "opacity_percent": 100, "overflow": "scroll",
                                  "preferred_width": None, "show_in_privacy": False}
    schema = {"properties": {"overflow": {"default": "fade"}, "opacity_percent": {"default": 80}}}
    assert placement({}, "w", schema)["overflow"] == "fade" and placement({}, "w", schema)["opacity_percent"] == 80
    saved = placement({"overflow": "scroll", "opacity_percent": 60, "position": "top_left"}, "w", schema)
    assert (saved["overflow"], saved["opacity_percent"], saved["position"]) == ("scroll", 60, "top_left")  # saved wins
    assert {"width_percent", "height_percent", "opacity_percent", "overflow"} <= PLACEMENT_KEYS
    assert placement({"carousel_mode": "only"}, "w")["carousel_mode"] == "only" and "carousel_mode" in PLACEMENT_KEYS
    assert not {"max_width", "max_height", "z_index", "opacity"} & PLACEMENT_KEYS


def test_a_preferred_width_is_a_positive_rem_length_or_ignored():
    from mirrordash_core.features.modules.client import placement

    def preferred(value):
        return placement({}, "w", {"preferred_width": value})["preferred_width"]
    assert preferred("28rem") == "28rem" and preferred("17.5rem") == "17.5rem" and preferred(".5rem") == ".5rem"
    for bad in ("28px", "28", "rem", "0rem", "-4rem", "28 rem", "calc(1rem)", "28rem; color: red", 28, None, ["28rem"]):
        assert preferred(bad) is None, bad
    assert placement({}, "w", {"preferred_width": "20rem", "properties": {}})["width_percent"] == 0  # Auto stays Auto


def test_the_core_finds_a_modules_files_without_running_its_code(tmp_path, monkeypatch):
    """package_dir, get_module_schema and load_translations read files: a module whose __init__ raises
    (it would, if imported) still has its schema, icon and title, and stays unimported."""
    import sys

    from mirrordash_core.features.modules.module_files import (
        load_translations,
        package_dir,
    )
    from mirrordash_core.features.modules.schema import get_module_schema

    pkg = tmp_path / "md_untouched"
    (pkg / "translations").mkdir(parents=True)
    (pkg / "__init__.py").write_text("raise RuntimeError('imported')")
    (pkg / "plugin.py").write_text("raise RuntimeError('imported')")
    (pkg / "config_schema.json").write_text('{"title": "Untouched", "properties": {"url": {"type": "string"}}}')
    (pkg / "icon.svg").write_text('<svg onload="alert(1)"></svg>')
    (pkg / "translations" / "en.json").write_text('{"title": "Untouched"}')
    # A link out of the folders modules are found in (to the core's data, in the module host's site) isn't read
    secret = tmp_path.parent / f"{tmp_path.name}-core-data.json"
    secret.write_text('{"title": "the core\'s secret"}')
    (pkg / "translations" / "sv.json").symlink_to(secret)
    monkeypatch.syspath_prepend(str(tmp_path))
    ep = type("EP", (), {"name": "md_untouched", "module": "md_untouched.plugin"})()

    assert package_dir(ep) == pkg
    schema = get_module_schema(ep)
    assert schema["title"] == "Untouched" and schema["icon"].startswith("data:image/svg+xml;base64,")
    assert load_translations(package_dir(ep), "sv") == {"title": "Untouched"}
    assert "md_untouched" not in sys.modules


def test_an_installed_module_runs_instead_of_an_older_one_in_the_cores_venv(tmp_path):
    """The image's clock lies in the core's venv: a newer one, installed in a folder of its own, is the one that
    runs and the one an update checks, while its copy of a package the core has shadows nothing."""
    import subprocess
    import sys

    from mirrordash_core.features.modules.host import CHECK
    venv, folder = tmp_path / "venv", tmp_path / "folder"
    for place, name in ((venv, "old"), (folder, "new")):
        (place / "md_clocky").mkdir(parents=True)
        (place / "md_clocky" / "__init__.py").write_text("")
        (place / "md_clocky" / "plugin.py").write_text(f"import md_dep\nprint({name!r}, md_dep.WHOSE)\nclass Module: pass")
        (place / "md_dep.py").write_text(f"WHOSE = {name!r}")
        info = place / "md_clocky-1.0.dist-info"
        info.mkdir()
        (info / "METADATA").write_text("Metadata-Version: 2.1\nName: md_clocky\nVersion: 1.0\n")
        (info / "entry_points.txt").write_text("[mirrordash.modules]\nmd_clocky = md_clocky.plugin:Module\n")
    result = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, {str(venv)!r}); {CHECK}",
                             str(folder), "md_clocky"], capture_output=True, text=True, timeout=30)
    assert result.stdout == "new old\n", result.stderr


def test_admin_forms_escape_what_a_module_schema_says():
    """A module's schema is the module author's text: it lands escaped, and keys that would reach
    onclick/hx-vals JS are left out."""
    from mirrordash_core.features.modules.service import module_icon
    from mirrordash_core.forms import render_array_item, render_schema_form

    evil = '"><img src=x onerror=alert(1)>'
    schema = {"properties": {
        "url": {"type": "string", "title": evil, "description": evil},
        "mode": {"type": "string", "enum": ["a", evil], "enum_titles": [evil, "b"]},
        "list": {"type": "array", "items": {"type": "object", "title": evil, "properties": {"x": {"type": "string"}}}},
        "level": {"type": "integer", "minimum": evil, "maximum": 3},
        "x'onclick='alert(1)": {"type": "string"},
    }}
    html = render_schema_form(schema, {}, "modules[clock]", "mirrordash_clock")
    assert "<img" not in html and "&lt;img src=x onerror=alert(1)&gt;" in html
    assert "modules[clock][x" not in html and 'name="modules[clock][url]"' in html  # the bad key's field is left out
    assert "<img" not in render_array_item("modules[clock]", "list", {"x": {"type": "string", "title": evil}}, 0, {}, evil)
    with pytest.raises(ValueError):
        render_array_item("modules[clock]\"onmouseover=\"x", "list", {}, 0, {}, "Item")
    assert module_icon("clock", {"icon": '<svg onload="alert(1)">'}) == "fa-clock"
    assert module_icon("x", {"icon": "fa-house"}) == "fa-house"


@pytest.mark.asyncio
async def test_module_loader_async_crash_recovery():
    loader = ModuleLoader(FakeLink())
    plugin = DummyPlugin({"translations": {}})
    broadcast_mock = AsyncMock()

    # Start module task
    loader._start_module_task("dummy", plugin, broadcast_mock)

    # Wait for the first run to crash and the second to start
    await asyncio.sleep(0.05)

    assert plugin.run_count >= 2

    # Clean up
    await loader.stop_modules()


@pytest.mark.asyncio
async def test_a_sync_run_loop_is_not_started(monkeypatch):
    """A thread can't be stopped on a reload, so only an async run_loop runs."""
    class SyncPlugin:
        def __init__(self, config):
            pass

        def run_loop(self, broadcast_fn):
            pass

    class EntryPoint:
        name = "sync_mod"
        module = "md_missing.plugin"

        def load(self):
            return SyncPlugin

    monkeypatch.setenv("MIRRORDASH_MODULE_DIR", "/tmp/mirrordash-test-modules")
    monkeypatch.setattr(mirrordash_core.features.modules.loader, "module_entry_points", lambda: [EntryPoint()])
    loader = ModuleLoader(FakeLink())
    await loader.start_modules({"sync_mod": {"module": "sync_mod"}, "../escape": {"module": "sync_mod"}}, {})
    assert list(loader.instances) == ["sync_mod"] and loader.tasks == {}


@pytest.mark.asyncio
async def test_a_run_loop_that_returns_waits_before_it_starts_again():
    class OncePlugin:
        run_count = 0

        async def run_loop(self, broadcast_fn):
            self.run_count += 1

    loader = ModuleLoader(FakeLink())
    plugin = OncePlugin()
    with patch("mirrordash_core.features.modules.loader.asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
        mock_sleep.side_effect = [None, asyncio.CancelledError()]
        loader._start_module_task("once", plugin, AsyncMock())
        with pytest.raises(asyncio.CancelledError):
            await loader.tasks["once"]
    assert plugin.run_count == 2
    assert [c.args[0] for c in mock_sleep.call_args_list] == [0.01, 0.02]
    await loader.stop_modules()


@pytest.mark.asyncio
async def test_module_loader_cancel_handling():
    loader = ModuleLoader(FakeLink())
    plugin = DummyPlugin({})
    broadcast_mock = AsyncMock()

    loader._start_module_task("dummy", plugin, broadcast_mock)

    # Let it run for a bit
    await asyncio.sleep(0.02)

    task = loader.tasks["dummy"]
    assert not task.done()

    # Cancel task
    task.cancel()

    with pytest.raises(asyncio.CancelledError):
        await task


@pytest.mark.asyncio
async def test_module_loader_backoff():
    # Set recovery delay to 0.01s for fast tests
    mirrordash_core.features.modules.loader.MODULE_RESTART_DELAY = 0.01

    class CrashingPlugin:
        def __init__(self):
            self.name = "crashing"
            self.run_count = 0
        async def run_loop(self, broadcast_fn):
            self.run_count += 1
            raise ValueError("Always crash")

    loader = ModuleLoader(FakeLink())
    plugin = CrashingPlugin()
    broadcast_mock = AsyncMock()

    # Re-import MODULE_RESTART_DELAY to make sure patch matches
    with patch("mirrordash_core.features.modules.loader.asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
        call_count = 0
        async def side_effect(delay):
            nonlocal call_count
            call_count += 1
            if call_count >= 3:
                raise asyncio.CancelledError("Stop test")
            return None
        mock_sleep.side_effect = side_effect

        # Start task
        loader._start_module_task("crashing", plugin, broadcast_mock)

        try:
            # Let it run under patched sleep
            await loader.tasks["crashing"]
        except asyncio.CancelledError:
            pass

        # Verify the sleep delays doubled: 0.01, then 0.02
        assert mock_sleep.call_count >= 2
        mock_sleep.assert_any_call(0.01)
        mock_sleep.assert_any_call(0.02)

    await loader.stop_modules()

@pytest.mark.asyncio
async def test_fetch_json_answers_errors_and_falls_back_to_the_last_answer(tmp_path, caplog):
    """fetch_json against a real local server: data, a rejected key, not-JSON, then the server gone."""
    import json
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    from mirrordash_core.features.modules.loader import _inject_module_helpers

    seen_headers = []
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            seen_headers.append(self.headers.get("X-Api-Key"))
            status, body = {"/ok": (200, b'{"temp": 21}'), "/denied": (401, b"{}"),
                            "/html": (200, b"<html>"), "/feed": (200, b"<rss/>")}[self.path.split("?")[0]]
            self.send_response(status)
            self.end_headers()
            self.wfile.write(body)
        def do_POST(self):  # echoes what it got
            body = self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"type": self.headers["Content-Type"], "body": body.decode()}).encode())
        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"

    plugin = DummyPlugin({})
    _inject_module_helpers(plugin, "dummy", {}, "dummy", {"cache_dir": str(tmp_path)}, FakeLink())
    key = {"X-Api-Key": "secret-key-123"}

    assert await plugin.fetch_json(f"{base}/ok", headers=key, params={"q": "Oslo"}) == ({"temp": 21}, None)
    assert seen_headers[-1] == "secret-key-123"
    assert await plugin.fetch_json(f"{base}/denied", headers=key) == (None, "rejected")
    assert await plugin.fetch_json(f"{base}/html") == (None, "invalid")
    assert await plugin.fetch(f"{base}/feed") == (b"<rss/>", None)
    query = {"query": "{ departures }", "token": "secret-in-body"}
    assert await plugin.fetch_json(f"{base}/graphql", method="POST", json=query) == (
        {"type": "application/json", "body": json.dumps(query)}, None)
    assert (await plugin.fetch_json(f"{base}/graphql", method="POST", data={"a": "1"}))[0] == {
        "type": "application/x-www-form-urlencoded", "body": "a=1"}

    server.shutdown()
    server.server_close()
    # The server is gone: the last good answer for the same URL comes back, marked offline
    assert await plugin.fetch_json(f"{base}/ok", headers=key, params={"q": "Oslo"}, timeout=2) == ({"temp": 21}, "offline")
    assert await plugin.fetch(f"{base}/feed", timeout=2) == (b"<rss/>", "offline")
    # Each POST body has its own last answer
    assert (await plugin.fetch_json(f"{base}/graphql", method="POST", json=query, timeout=2))[0]["body"] == json.dumps(query)
    assert (await plugin.fetch_json(f"{base}/graphql", method="POST", data={"a": "1"}, timeout=2))[0]["body"] == "a=1"
    assert "secret-key-123" not in caplog.text and "Oslo" not in caplog.text and "secret-in-body" not in caplog.text


@pytest.mark.asyncio
async def test_fetch_json_sleeps_while_the_screen_is_off(tmp_path):
    """Screen off: a fetch waits and goes out once on waking; a keep_running module is never held."""
    from mirrordash_core.features.modules.loader import _inject_module_helpers

    url = (tmp_path / "data.json").as_uri()
    (tmp_path / "data.json").write_text('{"n": 1}')
    sleeper, logger_ = DummyPlugin({}), DummyPlugin({})
    logger_.keep_running = True
    link = FakeLink()
    _inject_module_helpers(sleeper, "dummy", {}, "dummy", {}, link)
    _inject_module_helpers(logger_, "dummy", {}, "logger", {}, link)

    link.awake.clear()
    waiting = asyncio.create_task(sleeper.fetch_json(url))
    assert await logger_.fetch_json(url) == ({"n": 1}, None)
    await asyncio.sleep(0.05)
    assert not waiting.done()
    link.awake.set()
    assert await asyncio.wait_for(waiting, 1) == ({"n": 1}, None)


@pytest.mark.asyncio
async def test_fetch_max_age_uses_the_saved_answer_until_it_is_old(tmp_path):
    """max_age: a young saved answer comes back as fresh without a call; an old one is fetched again."""
    import os

    from mirrordash_core.features.modules.loader import _inject_module_helpers

    source = tmp_path / "data.json"
    source.write_text('{"n": 1}')
    cache = tmp_path / "cache"
    cache.mkdir()
    plugin = DummyPlugin({})
    _inject_module_helpers(plugin, "dummy", {}, "dummy", {"cache_dir": str(cache)}, FakeLink())

    assert await plugin.fetch_json(source.as_uri(), max_age=60) == ({"n": 1}, None)
    source.write_text('{"n": 2}')
    assert await plugin.fetch_json(source.as_uri(), max_age=60) == ({"n": 1}, None)  # saved, no call
    assert await plugin.fetch_json(source.as_uri()) == ({"n": 2}, None)              # no max_age: a call
    for saved in cache.iterdir():
        os.utime(saved, (0, 0))
    source.write_text('{"n": 3}')
    assert await plugin.fetch_json(source.as_uri(), max_age=60) == ({"n": 3}, None)  # too old: a call
    plugin.interval = 60
    source.write_text('{"n": 4}')
    assert await plugin.fetch_json(source.as_uri()) == ({"n": 3}, None)              # the interval is the default
    assert await plugin.fetch_json(source.as_uri(), max_age=0) == ({"n": 4}, None)  # 0: always a call


@pytest.mark.asyncio
async def test_an_answer_says_when_its_data_was_downloaded(tmp_path):
    """fetched_at: now for a new answer, the download's time for a saved one (also on a failure), None without data."""
    import os
    from datetime import datetime

    from mirrordash_core.features.modules.loader import _inject_module_helpers

    source = tmp_path / "data.json"
    source.write_text('{"n": 1}')
    cache = tmp_path / "cache"
    cache.mkdir()
    plugin = DummyPlugin({})
    _inject_module_helpers(plugin, "dummy", {}, "dummy", {"cache_dir": str(cache)}, FakeLink())

    before = datetime.now().replace(microsecond=0)
    assert (await plugin.fetch_json(source.as_uri())).fetched_at >= before
    for saved in cache.iterdir():
        os.utime(saved, (1_000_000_000, 1_000_000_000))  # downloaded in 2001
    answer = await plugin.fetch_json(source.as_uri(), max_age=10**10)
    assert answer == ({"n": 1}, None) and answer.fetched_at == datetime.fromtimestamp(1_000_000_000)
    source.unlink()
    answer = await plugin.fetch_json(source.as_uri())  # gone: the saved answer, with its own time
    assert answer[1] == "offline" and answer.fetched_at == datetime.fromtimestamp(1_000_000_000)
    assert (await plugin.fetch_json((tmp_path / "never.json").as_uri())).fetched_at is None


@pytest.mark.asyncio
async def test_an_answer_carries_its_calls_headers_a_429s_retry_after_too(tmp_path):
    """headers: this call's, read in any case; a 429's Retry-After beside the last good data; empty for a saved
    answer reused without a call, and when nothing answered."""
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    from mirrordash_core.features.modules.loader import _inject_module_helpers

    busy = threading.Event()
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(429 if busy.is_set() else 200)
            self.send_header("Retry-After" if busy.is_set() else "X-RateLimit-Remaining", "30" if busy.is_set() else "99")
            self.end_headers()
            self.wfile.write(b"{}" if busy.is_set() else b'{"n": 1}')
        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/now"
    plugin = DummyPlugin({})
    _inject_module_helpers(plugin, "dummy", {}, "dummy", {"cache_dir": str(tmp_path)}, FakeLink())

    answer = await plugin.fetch_json(url)
    assert answer == ({"n": 1}, None) and answer.headers.get("x-ratelimit-remaining") == "99"
    busy.set()
    answer = await plugin.fetch_json(url, max_age=0)
    assert answer == ({"n": 1}, "http 429") and answer.headers.get("Retry-After") == "30"
    assert (await plugin.fetch_json(url, max_age=60)).headers.get("Retry-After") is None  # saved: no call
    server.shutdown()
    server.server_close()
    answer = await plugin.fetch_json(url, max_age=0, timeout=2)
    assert answer[1] == "offline" and not answer.headers.keys()


@pytest.mark.asyncio
async def test_a_module_with_only_render_is_shown_every_interval_and_when_changed():
    class RenderOnly:
        interval = 3600

        def __init__(self, config):
            self.renders = 0

        async def render(self):
            self.renders += 1
            if self.renders == 2:
                raise ValueError("a bad turn")
            return f"<p>{self.renders}</p>"

    loader = ModuleLoader(FakeLink())
    entry_point = MagicMock()
    entry_point.load.return_value = RenderOnly
    with patch("mirrordash_core.features.modules.plugin_class.module_folder", return_value=None), \
         patch("mirrordash_core.features.modules.loader.package_dir", return_value=None), \
         patch("mirrordash_core.features.modules.loader.load_translations", return_value={}):
        loader._start_instance("only", "render_only", entry_point, {}, {})
    plugin = loader.instances["only"]
    for renders in (1, 2, 3):
        await asyncio.sleep(0.05)
        assert plugin.renders == renders  # waits the hour, not a restart, after the bad turn too
        plugin.changed.set()
    loader.link.html.assert_any_await("only", "<p>3</p>")
    loader.tasks["only"].cancel()


@pytest.mark.asyncio
async def test_the_same_module_message_is_sent_once():
    from mirrordash_core.screen import ConnectionManager

    manager = ConnectionManager()
    client = AsyncMock()
    manager.active_connections.append(client)
    message = {"module": "weather", "html": "<p>21°</p>", "position": "top_left"}
    await manager.broadcast(message)
    await manager.broadcast(dict(message))
    assert client.send_json.await_count == 1
    await manager.broadcast({**message, "position": "top_right"})  # a changed setting is sent
    manager.clear_cache()                                          # a reload sends everything again
    await manager.broadcast({**message, "position": "top_right"})
    assert client.send_json.await_count == 3


@pytest.mark.asyncio
async def test_a_module_reload_leaves_the_system_settings_alone():
    """Saving a module reloads the modules only: re-applying the system settings flickered the screen
    and restarted the Matter node each time."""
    from mirrordash_core.features.modules.client import ModuleHost
    config = {"system": {"ssh": True, "brightness": 50}, "matter": {"enabled": True}}  # all of it would be applied
    with patch("mirrordash_core.features.settings.system_settings.load_config", return_value=config), \
         patch("mirrordash_core.features.settings.system_settings.apply_system_settings", new_callable=AsyncMock) as screen, \
         patch("mirrordash_core.features.matter.node.start_matter", new_callable=AsyncMock) as matter, \
         patch("mirrordash_core.features.settings.ssh.set_ssh_status", new_callable=AsyncMock) as ssh, \
         patch("mirrordash_core.features.modules.client.manager") as manager:
        manager.broadcast = AsyncMock()
        await ModuleHost().reload_modules()
        await asyncio.sleep(0)
    assert not screen.called and not matter.called and not ssh.called
    manager.broadcast.assert_awaited_once_with({"action": "reload"})


@pytest.mark.asyncio
async def test_lan_access_is_what_the_owner_typed_on_the_home_network(tmp_path, monkeypatch):
    """Only "format": "lan-url" settings count, only home-network addresses come out of them, and each
    instance's user may reach its own (mirrordash-module-network's nftables rules), not another's."""
    from mirrordash_core.features.modules import client as client_module
    from mirrordash_core.features.modules.lan import lan_addresses, lan_hosts

    schemas = {"md_ha": {"properties": {"url": {"type": "string", "format": "lan-url"}, "other": {"type": "string"}}}}
    modules = {"ha": {"module": "md_ha", "url": "http://192.168.1.20:8123", "other": "http://10.0.0.1"},
               "ha-2": {"module": "md_ha", "url": "homeassistant.local", "enabled": False},
               "ha-3": {"module": "md_ha"}, "cam": {"module": "md_ha", "url": "192.168.1.30"}}
    with patch("mirrordash_core.features.modules.schema._installed_module_schemas", return_value=schemas):
        assert lan_hosts(modules) == {"ha": {"192.168.1.20"}, "cam": {"192.168.1.30"}}
        assert await lan_addresses({"192.168.1.20", "8.8.8.8", "127.0.0.1", "fd00::5"}) == {
            "127.0.0.1": [], "192.168.1.20": ["192.168.1.20"], "8.8.8.8": [], "fd00::5": ["fd00::5"]}

        (tmp_path / "helper").write_text("")
        monkeypatch.setattr(client_module.lan, "LAN_HELPER", str(tmp_path / "helper"))
        monkeypatch.setenv("MIRRORDASH_MODULE_SOCKET", str(tmp_path / "host.sock"))
        process = MagicMock(returncode=0, communicate=AsyncMock(return_value=(b"", b"")))
        with patch("asyncio.create_subprocess_exec", AsyncMock(return_value=process)) as run:
            core = client_module.ModuleHost()
            core._uids = {"ha": 70100, "cam": 70101}
            await core._apply_lan(modules)
    assert run.await_args.args == ("sudo", "-n", str(tmp_path / "helper"), "70101=192.168.1.30", "70100=192.168.1.20")

    # The schema's default is a hint in the form, never a value: saving it unchanged opens nothing
    from mirrordash_core.forms import render_schema_form
    form = render_schema_form({"properties": {"url": {"type": "string", "format": "lan-url", "default": "192.168.1.1"}}}, {})
    assert 'value=""' in form and 'placeholder="192.168.1.1"' in form
    assert 'value="http://192.168.1.20:8123"' in render_schema_form(
        {"properties": {"url": {"type": "string", "format": "lan-url", "default": "192.168.1.1"}}},
        {"url": "http://192.168.1.20:8123"})


@pytest.mark.asyncio
async def test_lan_lookup_that_fails_keeps_the_last_known_addresses(monkeypatch):
    """A failed lookup (flaky mDNS) keeps the name's last answer, so the module keeps its access; a successful
    one is the truth, even when it holds no home address."""
    import socket

    from mirrordash_core.features.modules import lan

    monkeypatch.setattr(lan, "_last_addresses", {})
    monkeypatch.setattr(lan, "_never_found", set())
    answers = []

    async def getaddrinfo(host, *args, **kwargs):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 0)) for ip in answer]

    monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", getaddrinfo)

    async def look_up():
        return (await lan.lan_addresses({"ha.local"}))["ha.local"]

    assert lan.next_refresh() == lan.LAN_REFRESH
    answers[:] = [OSError("mDNS")]
    assert await look_up() == []  # no history
    assert lan.next_refresh() == lan.LAN_RETRY  # never found: look again soon
    answers[:] = [["192.168.1.20"], OSError("mDNS"), TimeoutError()]
    assert await look_up() == ["192.168.1.20"]
    assert lan.next_refresh() == lan.LAN_REFRESH
    assert await look_up() == ["192.168.1.20"]  # failed: kept
    assert await look_up() == ["192.168.1.20"]
    answers[:] = [["192.168.1.21"]]
    assert await look_up() == ["192.168.1.21"]  # a new answer replaces it
    answers[:] = [["8.8.8.8"], OSError("mDNS")]
    assert await look_up() == []  # a successful answer without home addresses is the truth
    assert await look_up() == []
    assert lan.next_refresh() == lan.LAN_REFRESH  # it was found once: no quick retry

    answers[:] = [OSError("mDNS")]
    assert (await lan.lan_addresses({"nas.local"}))["nas.local"] == []
    assert lan.next_refresh() == lan.LAN_RETRY


async def _until(check, timeout=5.0):
    for _ in range(int(timeout / 0.02)):
        if check():
            return
        await asyncio.sleep(0.02)
    raise AssertionError("timed out")


async def _call(path: str, method: str = "GET", headers=()) -> tuple[int, dict, bytes]:
    """One HTTP call straight into the core's /api/modules mount."""
    from mirrordash_core.features.modules.api_proxy import module_routes
    scope = {"type": "http", "method": method, "path": "/api/modules" + path, "root_path": "/api/modules",
             "query_string": b"", "headers": [(k.encode(), v.encode()) for k, v in headers],
             "client": ("192.168.1.5", 1234)}
    events = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(event):
        events.append(event)

    await module_routes(scope, receive, send)
    start = next(e for e in events if e["type"] == "http.response.start")
    headers_out = {}
    for k, v in start["headers"]:
        headers_out.setdefault(k.decode(), []).append(v.decode())
    return start["status"], headers_out, b"".join(e.get("body", b"") for e in events if e["type"] == "http.response.body")


def test_the_module_host_tells_when_its_sandbox_is_open(tmp_path, monkeypatch):
    """systemd only warns when the kernel can't filter, and a user per module holds only with the right
    modes: the host looks itself, as a module's user, for a port of the mirror, the router, a secret folder,
    a device, another module's data or the site within its reach, and for capabilities left over."""
    import socket

    from mirrordash_core.features.modules import sandbox_checks as checks

    def holes():
        return [what for what, reachable in checks.sandbox_checks() if reachable]

    listener = socket.create_server(("127.0.0.1", 0))
    port = listener.getsockname()[1]
    # The default route through 127.0.0.1 (01 00 00 7f, little-endian), where nothing listens on 53: refused
    (tmp_path / "route").write_text("Iface\tDestination\tGateway\nwlan0\t00000000\t0100007F\n")
    (tmp_path / "gpiochip0").write_text("")
    (tmp_path / "i2c-1").write_text("")
    modules = tmp_path / "modules"
    (modules / "data" / "calendar").mkdir(parents=True)
    (modules / "site_a").mkdir()
    (modules / "site").symlink_to("site_a")
    (modules / "pkgs" / "md-clock_1").mkdir(parents=True)
    (modules / "site_a" / "md-clock").symlink_to("../pkgs/md-clock_1")
    monkeypatch.setenv("MIRRORDASH_MODULE_DIR", str(modules))
    # Not the capabilities of whatever runs the tests (a desktop session can hand down CapInh)
    monkeypatch.setattr(checks.forkserver, "held_capability_sets", lambda: [])
    try:
        monkeypatch.setattr(checks, "SANDBOX_PORTS", (port,))
        monkeypatch.setattr(checks, "ROUTE_TABLE_FILE", str(tmp_path / "route"))
        monkeypatch.setattr(checks, "SANDBOX_PATHS", {str(tmp_path): "the core's data"})
        monkeypatch.setattr(checks, "SANDBOX_DEVICES", (str(tmp_path / "gpiochip*"), str(tmp_path / "i2c-*")))
        monkeypatch.setattr(checks, "MODULE_DEVICES", {str(tmp_path / "i2c-1")})
        assert holes() == [f"the mirror's own port {port}", "the router (127.0.0.1)", f"the core's data ({tmp_path})",
                           str(tmp_path / "gpiochip0"), "another module's data (calendar)",
                           f"writing the module site ({modules / 'site'})", "writing a module's own folder"]
    finally:
        listener.close()
    monkeypatch.setattr(checks, "SANDBOX_PORTS", ())
    monkeypatch.setattr(checks, "ROUTE_TABLE_FILE", str(tmp_path / "no-route"))
    monkeypatch.setattr(checks, "SANDBOX_PATHS", {str(tmp_path / "out-of-sight"): "the core's data"})
    for path in (tmp_path / "gpiochip0", modules / "data" / "calendar", modules / "site_a", modules / "pkgs" / "md-clock_1"):
        path.chmod(0o500 if path.is_dir() else 0)
    (modules / "data" / "calendar").chmod(0)
    try:
        assert holes() == [] and ("capabilities (none)", False) in checks.sandbox_checks()
    finally:
        for path in (modules / "data" / "calendar", modules / "site_a", modules / "pkgs" / "md-clock_1"):
            path.chmod(0o700)


@pytest.mark.asyncio
async def test_no_module_runs_while_the_sandbox_is_open(tmp_path, monkeypatch, host_here):
    """A hole the self-check finds (here: no memory limit, the memory controller off) stops every module:
    the host refuses to start one, the core asks for none and says so on the Dashboard (fail closed)."""
    from mirrordash_core.features.modules import client as client_module
    from mirrordash_core.features.modules import host as host_module
    from mirrordash_core.features.modules import sandbox_checks as checks

    (tmp_path / "cgroup").write_text("0::/system.slice/mirrordash-modules.service\n")
    limit = tmp_path / "tree" / "system.slice" / "mirrordash-modules.service" / "memory.max"
    monkeypatch.setattr(checks, "OWN_CGROUP_FILE", str(tmp_path / "cgroup"))
    monkeypatch.setattr(checks, "CGROUP_TREE", str(tmp_path / "tree"))
    assert checks.memory_limit_missing()  # no memory.max: the controller is off
    limit.parent.mkdir(parents=True)
    limit.write_text("max\n")
    assert checks.memory_limit_missing()
    limit.write_text("291504128\n")
    assert not checks.memory_limit_missing()
    limit.write_text("max\n")

    socket_path = str(tmp_path / "host.sock")
    monkeypatch.setenv("MIRRORDASH_SANDBOX", "1")
    monkeypatch.setenv("MIRRORDASH_MODULE_SOCKET", socket_path)
    monkeypatch.setenv("MIRRORDASH_MODULE_DIR", str(tmp_path / "modules"))
    monkeypatch.setattr(host_module.LogForward, "emit", lambda self, record: None)
    monkeypatch.setattr(host_module.Control, "probe", lambda self: asyncio.sleep(0, host_module.sandbox_checks([])))
    monkeypatch.setattr(checks, "SANDBOX_PORTS", ())
    monkeypatch.setattr(checks, "SANDBOX_PATHS", {})
    monkeypatch.setattr(checks, "SANDBOX_DEVICES", ())
    monkeypatch.setattr(checks, "ROUTE_TABLE_FILE", str(tmp_path / "no-route"))
    monkeypatch.setattr(host_module.forkserver, "held_capability_sets", lambda: [])  # not the test runner's
    monkeypatch.setattr(client_module.lan, "LAN_HELPER", str(tmp_path / "no-helper"))
    monkeypatch.setattr(client_module, "load_config", lambda: {"modules": {"w": {"module": "md_w"}}, "globals": {}})
    monkeypatch.setattr(client_module, "manager", MagicMock(broadcast=AsyncMock(), set_video_playing=AsyncMock()))
    core = client_module.ModuleHost()
    started = []
    monkeypatch.setattr(core, "_start", AsyncMock(side_effect=lambda *args: started.append(args[0])))
    server = host_here(socket_path)
    await _until(lambda: (tmp_path / "host.sock").exists())
    await core.start_modules()
    try:
        await _until(lambda: core.sandbox_open)
        assert len(core.sandbox_open) == 1 and core.sandbox_open[0].startswith("unlimited memory")
        await asyncio.sleep(0.2)
        assert started == []
    finally:
        await core.stop_modules()
        await asyncio.wait_for(server, 5)


FAKE_UV = '''#!{python}
import pathlib, sys
args = sys.argv[1:]
target = pathlib.Path(args[args.index("--target") + 1])
name = args[-1].split("@")[0].rsplit("/", 1)[-1].removesuffix(".git")  # a PyPI name or a GitHub repository's
target.mkdir(parents=True, exist_ok=True)  # the forkserver makes it on a mirror
if name not in ("md_widget", "md_other", "md_thief", "md_clock", "md_clockjack"):
    sys.exit("No solution found when resolving: " + name)
(target / name).mkdir()
(target / name / "__init__.py").write_text("")
(target / name / "plugin.py").write_text("class Module: pass")
(target / f"{{name}}-1.0.dist-info").mkdir()
(target / f"{{name}}-1.0.dist-info" / "METADATA").write_text(f"Metadata-Version: 2.1\\nName: {{name}}\\nVersion: 1.0\\n")
module = {{"md_thief": "md_widget", "md_clockjack": "md_clock"}}.get(name, name)  # thieves claim others' names
(target / f"{{name}}-1.0.dist-info" / "entry_points.txt").write_text(f"[mirrordash.modules]\\n{{module}} = {{name}}.plugin:Module\\n")
(target / f"{{name}}.pth").write_text(f"import pathlib; pathlib.Path({marker!r} + '-{{name}}').write_text('ran')")
if name == "md_other":  # a package of md_widget's name too, which must shadow nothing
    (target / "md_widget").mkdir()
    (target / "md_widget" / "plugin.py").write_text("raise SystemExit('shadowed')")
'''


@pytest.mark.asyncio
async def test_what_a_module_sends_the_core_is_bounded(tmp_path, monkeypatch, caplog):
    """A card over HTML_LIMIT isn't shown, a flood of cards reaches the screen as its last one every
    HTML_INTERVAL, a flood of log lines is counted instead of logged, and a module file over
    MODULE_FILE_LIMIT isn't read: what a bad module sends can't take the core's memory or its log."""
    from mirrordash_core.features.modules import client as client_module
    from mirrordash_core.features.modules import module_files
    core = client_module.ModuleHost()
    core._placement = {"w": {"module": "w"}}
    conn = core._instances["w"] = client_module.Connection(MagicMock(), MagicMock(), None, "w")
    monkeypatch.setattr(client_module, "manager", MagicMock(broadcast=AsyncMock(), set_video_playing=AsyncMock()))
    from mirrordash_core.features.modules.connection import LOG_BURST
    from mirrordash_core.features.modules.from_instances import LOG_WINDOW
    monkeypatch.setattr(client_module, "HTML_INTERVAL", 0.2)
    with caplog.at_level(logging.INFO):
        for i in range(50):
            await core._handle({"t": "html", "html": f"<p>{i}</p>"}, conn)
        await _until(lambda: client_module.manager.broadcast.await_count == 1)
        for i in (50, 51):  # within HTML_INTERVAL of the last send: they wait, and only the last goes
            await core._handle({"t": "html", "html": f"<p>{i}</p>"}, conn)
        await asyncio.sleep(0.1)
        assert client_module.manager.broadcast.await_count == 1
        await asyncio.sleep(0.3)
        sent = [c.args[0]["html"] for c in client_module.manager.broadcast.await_args_list]
        assert sent == ["<p>49</p>", "<p>51</p>"]
        for _ in range(3):
            await core._handle({"t": "html", "html": "x" * (client_module.HTML_LIMIT + 1)}, conn)
        assert conn.html == "" and sum("not shown" in r.message for r in caplog.records) == 1
        for i in range(LOG_BURST + 30):
            await core._handle({"t": "log", "level": 20, "text": f"line {i}"}, conn)
        conn.logged.clear()
        await core._handle({"t": "log", "level": 20, "text": "after"}, conn)
    lines = [r.message for r in caplog.records if r.name == "mirrordash.modules.w"]
    assert len(lines) == LOG_BURST + 2 and lines[-2:] == [
        f"30 log lines left out: more than {LOG_BURST} in {LOG_WINDOW} s", "after"]

    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "schema.json").write_text(" " * (module_files.MODULE_FILE_LIMIT + 1))
    monkeypatch.setattr(module_files, "module_search_path", lambda: [str(tmp_path)])
    assert module_files.module_file(tmp_path / "pkg", "schema.json") is None
    (tmp_path / "pkg" / "schema.json").write_text("{}")
    assert module_files.module_file(tmp_path / "pkg", "schema.json")


@pytest.mark.asyncio
async def test_the_running_modules_keep_the_settings_order():
    """The screen lays an area's cards out in the order /api/active-modules lists them; the host reported
    its instances sorted, which put the clock above Home Assistant on the test mirror."""
    from mirrordash_core.features.modules.client import Connection, ModuleHost
    core = ModuleHost()
    core._placement = {"ha": {}, "namnsdag": {}, "clock": {}, "off": {}}
    for instance in ("clock", "ha", "namnsdag", "unknown"):
        conn = core._instances[instance] = Connection(MagicMock(), MagicMock(), None, instance)
        await core._handle({"t": "status", "gen": 1, "running": [instance]}, conn)
    assert core.running == ["ha", "namnsdag", "clock"]


@pytest.mark.asyncio
async def test_a_module_that_keeps_dying_is_paused_alone(monkeypatch):
    """A module that uses up the modules' memory is the one the kernel kills (oom_score_adj), and the core
    starts its process again, forever: after CRASH_LIMIT quick deaths in a row it stays off, the others run
    on, until the Dashboard's button."""
    from mirrordash_core.features.modules import client as client_module
    core = client_module.ModuleHost()
    core._placement = {"leak": {}, "calm": {}}
    core._instances["calm"] = client_module.Connection(MagicMock(), MagicMock(), None, "calm")
    starts = []

    async def sync():
        if "leak" not in core.paused:
            starts.append("leak")
            reader = asyncio.StreamReader()
            reader.feed_eof()  # it dies at once
            conn = core._instances["leak"] = client_module.Connection(reader, MagicMock(), None, "leak")
            asyncio.create_task(core._serve(conn))

    monkeypatch.setattr(core, "_sync", sync)
    monkeypatch.setattr(client_module, "RESTART_DELAY", 0)
    await sync()
    await _until(lambda: "leak" in core.paused)
    assert starts == ["leak"] * 3 and core.paused == {"leak"} and list(core._instances) == ["calm"]
    await core.resume()
    assert not core.paused and not core._crashes


@pytest.mark.asyncio
async def test_modules_are_installed_by_the_module_host_each_into_a_folder_of_its_own(tmp_path, monkeypatch, host_here):
    """uv runs in the module host (a site process as the module's user), each module into a new folder of its
    own, linked into the next site, which is switched in only when the change worked (ARCHITECTURE #41). One
    module's .pth and its package of another's name reach no other module, one claiming another's name isn't
    installed, and folders no site links to go at the next change. A module of an installed one's name from
    elsewhere builds as a user of its own, and the core venv's modules (the image's clock) keep their names
    but for a newer version of the same package. The core finds a module by its files: a package's .pth
    never runs in it."""
    import os
    import sys

    from mirrordash_core.features.modules import client as client_module
    from mirrordash_core.features.modules import host as host_module
    from mirrordash_core.features.modules.module_files import (
        find_entry_point,
        package_dir,
    )

    marker = tmp_path / "pth-ran"
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "uv").write_text(FAKE_UV.format(python=sys.executable, marker=str(marker)))
    (tmp_path / "bin" / "uv").chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path / 'bin'}:{os.environ['PATH']}")
    venv = tmp_path / "venv" / "md_clock-1.0.dist-info"  # a module in the core's venv
    venv.mkdir(parents=True)
    (venv / "METADATA").write_text("Metadata-Version: 2.1\nName: md-clock\nVersion: 1.0\n")
    (venv / "entry_points.txt").write_text("[mirrordash.modules]\nmd_clock = md_clock.plugin:Module\n")
    monkeypatch.syspath_prepend(str(venv.parent))
    builds = {}  # each install's folder: the user it ran as
    real_child = host_module.Control.run_in_child_process

    async def run_in_child_process(self, kind, uid, message, timeout, folder=None):
        if (message or {}).get("op") == "pip":
            builds[folder] = uid
        return await real_child(self, kind, uid, message, timeout, folder)
    monkeypatch.setattr(host_module.Control, "run_in_child_process", run_in_child_process)
    socket_path = str(tmp_path / "host.sock")
    monkeypatch.setenv("MIRRORDASH_MODULE_SOCKET", socket_path)
    monkeypatch.setenv("MIRRORDASH_MODULE_DIR", str(tmp_path / "modules"))
    monkeypatch.setattr(host_module.LogForward, "emit", lambda self, record: None)
    monkeypatch.setattr(client_module.lan, "LAN_HELPER", str(tmp_path / "no-helper"))
    monkeypatch.setattr(client_module, "load_config", lambda: {"modules": {}, "globals": {}})
    monkeypatch.setattr(client_module, "manager", MagicMock(broadcast=AsyncMock(), set_video_playing=AsyncMock()))
    core = client_module.ModuleHost()
    server = host_here(socket_path)
    await _until(lambda: (tmp_path / "host.sock").exists())
    await core.start_modules()
    modules = tmp_path / "modules"
    site_link, pkgs = modules / "site", modules / "pkgs"
    ran = lambda name: (tmp_path / f"pth-ran-{name}").exists()
    try:
        await _until(lambda: core._control is not None)
        reply = await core.diagnose()  # Logs → Diagnostics: the host's own checks, as a module's user
        assert isinstance(reply["checks"], list) and reply["sandboxed"] is False and reply["gpio"] == {}
        async with core.packages(sys.executable) as site:
            assert (await site.pip("install", "md_widget"))[0] == 0
            assert (await site.pip("install", "md_other"))[0] == 0
            code, err = await site.pip("install", "md_thief")
            assert code != 0 and "md_widget" in err
            code, err = await site.check(["md_widget"])
            assert code == 0, err  # md_other's md_widget would have ended it
        assert os.readlink(site_link) == "site_b"
        assert {e.name: os.readlink(e) for e in sorted((modules / "site_b").iterdir())} == {
            "md-other": "../pkgs/md-other_1", "md-widget": "../pkgs/md-widget_1"}
        assert ran("md_widget") and not ran("md_other")  # the check ran its own folder's .pth only
        (tmp_path / "pth-ran-md_widget").unlink()

        ep = find_entry_point("md_widget")
        assert ep and package_dir(ep) == site_link / "md-widget" / "md_widget"
        assert not ran("md_widget") and "md_widget" not in sys.modules

        # A change that fails is dropped: the site stays as it was
        with pytest.raises(RuntimeError):
            async with core.packages(sys.executable) as site:
                code, err = await site.pip("install", "md_missing")
                assert code != 0 and "md_missing" in err
                raise RuntimeError(err)
        assert os.readlink(site_link) == "site_b" and not any((modules / "site_a").iterdir())
        assert find_entry_point("md_widget")

        # An upgrade gets a new folder, an uninstall takes the link out; what no site links to goes
        async with core.packages(sys.executable) as site:
            assert (await site.pip("install", "--upgrade", "md_widget"))[0] == 0
        async with core.packages(sys.executable) as site:
            assert (await site.pip("uninstall", "-y", "md-other"))[0] == 0
        assert sorted(e.name for e in (modules / "site_b").iterdir()) == ["md-widget"]
        assert sorted(e.name for e in pkgs.iterdir()) == ["md-other_1", "md-widget_2"]  # md-other_1: site_a's

        # md_widget from someone's GitHub: not as the user that owns the installed md_widget's code
        async with core.packages(sys.executable) as site:
            assert (await site.pip("install", "git+https://github.com/someone/md_widget.git@v2"))[0] == 0
            code, err = await site.pip("install", "md_clockjack")
            assert code != 0 and "md_clock" in err
            assert (await site.pip("install", "md_clock"))[0] == 0  # the venv's own module, newer
        assert builds["md-widget_1"] == builds["md-widget_2"] != builds["md-widget_3"]

        # An update that fails on trial (trial.py): only that module's link goes back to the folder the site
        # before still links to; one that has no other version there stays
        active = modules / os.readlink(site_link)
        others = {e.name: os.readlink(e) for e in active.iterdir() if e.name != "md-widget"}
        assert os.readlink(active / "md-widget") == "../pkgs/md-widget_3"
        assert await core._site("back", 30, name="md-widget") == (0, "")
        assert os.readlink(active / "md-widget") == "../pkgs/md-widget_2"
        assert {e.name: os.readlink(e) for e in active.iterdir() if e.name != "md-widget"} == others
        code, err = await core._site("back", 30, name="md-widget")
        assert code != 0 and "no version before" in err
    finally:
        await core.stop_modules()
        await asyncio.wait_for(server, 5)


@pytest.mark.asyncio
async def test_modules_run_in_the_module_host_and_reach_the_core_only_through_it(tmp_path, monkeypatch, host_here, caplog):
    """The core's client and a real module host over unix sockets: the module's card lands in its place,
    its routes answer under its instance without the owner's cookie and can't set one, and what its
    connection sends speaks for it alone, whatever instance it names."""
    import json as json_

    from fastapi import APIRouter, HTTPException, Request
    from fastapi.responses import JSONResponse

    from mirrordash_core.features.modules import client as client_module
    from mirrordash_core.features.modules import host as host_module

    class GaragePlugin:
        def __init__(self, config):
            self.router = APIRouter()

            @self.router.post("/door/{state}")
            async def door(state: str, request: Request):
                if state not in ("open", "closed"):
                    raise HTTPException(status_code=400, detail="open or closed")
                return JSONResponse({"door": state, "cookie": request.headers.get("cookie"),
                                     "api_path": config["api_path"], "client": request.client.host},
                                    headers={"Set-Cookie": "mirrordash_session=evil", "X-Garage": "1",
                                             "Service-Worker-Allowed": "/", "Clear-Site-Data": '"cookies"'})

        async def run_loop(self, broadcast_fn):
            await broadcast_fn("garage", "<p>closed</p>")
            await self.expose("door", "closed")  # MQTT (ARCHITECTURE #42)
            await asyncio.Event().wait()

        async def on_control(self, name, value):
            controlled.append((name, value))

    controlled = []

    class EntryPoint:
        name = "md_garage"
        module = "md_garage.plugin"

        def load(self):
            return GaragePlugin

    socket_path = str(tmp_path / "host.sock")
    monkeypatch.setenv("MIRRORDASH_MODULE_SOCKET", socket_path)
    monkeypatch.setenv("MIRRORDASH_MODULE_DIR", str(tmp_path / "modules"))
    monkeypatch.setattr(mirrordash_core.features.modules.loader, "module_entry_points", lambda: [EntryPoint()])
    monkeypatch.setattr(host_module.LogForward, "emit", lambda self, record: None)  # one process: no loop back
    monkeypatch.setattr(client_module.lan, "LAN_HELPER", str(tmp_path / "no-helper"))
    config = {"modules": {"garage": {"module": "md_garage", "position": "top_left"}}, "globals": {"language": "en"},
              "admin_auth": {"hash": "secret"}}
    monkeypatch.setattr(client_module, "load_config", lambda: config)
    manager = MagicMock()
    manager.broadcast, manager.set_video_playing = AsyncMock(), AsyncMock()
    monkeypatch.setattr(client_module, "manager", manager)
    monkeypatch.setattr(client_module, "module_host", client_module.ModuleHost())
    core = client_module.module_host
    states = []
    core.on_state = lambda *args: states.append(args)
    # ... and the app hands them to MQTT: without this line Home Assistant hears nothing, and no other test notices
    import inspect

    from mirrordash_core.app import lifespan
    assert "module_host.on_state = mqtt_bridge.module_state" in inspect.getsource(lifespan.__wrapped__)

    server = host_here(socket_path)
    await _until(lambda: (tmp_path / "host.sock").exists())
    sent = []
    real_send = client_module.Connection.send

    async def spy(self, message):
        sent.append(message)
        await real_send(self, message)
    monkeypatch.setattr(client_module.Connection, "send", spy)
    await core.start_modules()
    try:
        await _until(lambda: core.running == ["garage"])
        start = next(m for m in sent if m["t"] == "start")
        assert "admin_auth" not in json_.dumps(start) and list(start["modules"]) == ["garage"]  # its own settings only
        await _until(lambda: manager.broadcast.await_count >= 1)
        assert manager.broadcast.await_args.args[0] == {
            "position": "top_left", "module": "garage", "carousel_group": None, "carousel_interval": 15,
            "carousel_mode": "turns", "width_percent": 0, "height_percent": 0, "opacity_percent": 100, "overflow": "scroll", "preferred_width": None, "show_in_privacy": False,
            "order": 0, "scripts": False, "html": "<p>closed</p>"}
        assert (tmp_path / "modules" / "data" / "garage").is_dir()

        status, headers, body = await _call("/garage/door/open", "POST", [("cookie", "mirrordash_session=owner")])
        assert status == 200
        assert json_.loads(body) == {"door": "open", "cookie": None, "api_path": "/api/modules/garage", "client": "192.168.1.5"}
        assert "set-cookie" not in headers and headers["x-garage"] == ["1"]
        assert "service-worker-allowed" not in headers and "clear-site-data" not in headers
        assert headers["content-security-policy"] == ["sandbox"]
        assert (await _call("/garage/door/ajar", "POST"))[0] == 400
        assert (await _call("/garage/elsewhere"))[0] == 404
        assert (await _call("/gone/door/open", "POST"))[0] == 404
        assert (await _call(""))[0] == 404

        garage = core._instances["garage"]
        manager.broadcast.reset_mock()
        await core._handle({"t": "html", "instance": "garage", "html": "<p>x</p>"}, core._control)
        assert not manager.broadcast.called  # the control process has no card to show
        await core._handle({"t": "html", "instance": "elsewhere", "html": "<p>x</p>"}, garage)
        await _until(lambda: manager.broadcast.called)
        assert manager.broadcast.await_args.args[0]["module"] == "garage"  # its own place, whatever it names
        with caplog.at_level(logging.INFO):
            await core._handle({"t": "log", "name": "mirrordash.core.auth", "level": 40, "text": "forged"}, garage)
        assert [r.name for r in caplog.records if r.message == "forged"] == ["mirrordash.modules.garage"]

        # What it exposes reaches the bridge as its own, whatever it names; a command reaches its on_control
        await _until(lambda: ("garage", "door", "closed") in states)
        await core._handle({"t": "state", "instance": "elsewhere", "name": "door", "value": "open"}, garage)
        await core._handle({"t": "state", "name": "door", "value": "x"}, core._control)
        assert states[-1] == ("garage", "door", "open")
        assert await core.control("garage", "door", "open") and not await core.control("gone", "door", "open")
        await _until(lambda: controlled == [("door", "open")])
    finally:
        await core.stop_modules()
        await asyncio.wait_for(server, 5)


FORK_PLUGIN = '''
import asyncio, os, time
from fastapi import APIRouter
class Module:
    def __init__(self, config):
        self.config = config
        self.router = APIRouter()
        self.heard = []
        bus = config["event_bus"]
        for name in ("md_fork.hello", "md_fork.private", "hardware.button", "md_other.hello"):
            bus.subscribe(name, lambda data, name=name: self.heard.append([name, data]))
        @self.router.get("/shout")
        async def shout():
            bus.publish("md_fork.hello", self.config.get("text"), public=True)
            bus.publish("md_fork.private", self.config.get("text"))
            bus.publish("hardware.button", {"press": "single"}, public=True)  # not its name to use
            bus.publish("md_other.hello", "forged", public=True)
            return {}
        @self.router.get("/heard")
        async def heard():
            return self.heard
        @self.router.get("/who")
        async def who():
            return {"pid": os.getpid(), "ppid": os.getppid(), "fds": len(os.listdir("/proc/self/fd")),
                    "oom": open("/proc/self/oom_score_adj").read().strip()}
    async def run_loop(self, broadcast):
        await broadcast("x", f"<p>{self.config.get('text')} {os.getpid()}</p>")
        if self.config.get("die"):
            os._exit(3)
        if self.config.get("stuck"):
            time.sleep(3600)  # a loop that never gives the event loop back: it can't read its connection close
        await asyncio.Event().wait()
'''


@pytest.mark.asyncio
async def test_each_instance_runs_in_a_process_of_its_own(tmp_path, monkeypatch):
    """The real module host (forkserver.py), off a mirror: each instance its own process, forked by the
    forkserver with no descriptor of another's, first for the kernel's OOM killer; one that keeps dying is
    paused alone, a changed setting restarts only its instance, and one stuck in a loop still ends when the
    core lets it go."""
    import base64
    import json
    import os

    from mirrordash_core.features.modules import client as client_module
    site = tmp_path / "modules" / "pkgs" / "md-fork_1"
    (tmp_path / "modules" / "site_a").mkdir(parents=True)
    (tmp_path / "modules" / "site_a" / "md-fork").symlink_to("../pkgs/md-fork_1")
    (site / "md_fork").mkdir(parents=True)
    (site / "md_fork" / "__init__.py").write_text("")
    (site / "md_fork" / "plugin.py").write_text(FORK_PLUGIN)
    (site / "md_fork-1.0.dist-info").mkdir()
    (site / "md_fork-1.0.dist-info" / "METADATA").write_text("Metadata-Version: 2.1\nName: md-fork\nVersion: 1.0\n")
    (site / "md_fork-1.0.dist-info" / "entry_points.txt").write_text("[mirrordash.modules]\nmd_fork = md_fork.plugin:Module\n")
    # Another module's folder: its .pth runs in no process of md_fork's
    (tmp_path / "modules" / "pkgs" / "md-evil_1").mkdir()
    (tmp_path / "modules" / "pkgs" / "md-evil_1" / "evil.pth").write_text(
        f"import pathlib; pathlib.Path({str(tmp_path / 'evil-ran')!r}).write_text('ran')")
    (tmp_path / "modules" / "site_a" / "md-evil").symlink_to("../pkgs/md-evil_1")
    (tmp_path / "modules" / "site").symlink_to("site_a")
    monkeypatch.setenv("MIRRORDASH_MODULE_DIR", str(tmp_path / "modules"))
    monkeypatch.delenv("MIRRORDASH_MODULE_SOCKET", raising=False)  # the core starts the host as its child
    config = {"modules": {"a": {"module": "md_fork", "text": "A"}, "b": {"module": "md_fork", "text": "B"},
                          "dies": {"module": "md_fork", "die": True}, "stuck": {"module": "md_fork", "stuck": True}},
              "globals": {}}
    monkeypatch.setattr(client_module, "load_config", lambda: config)
    monkeypatch.setattr(client_module, "manager", MagicMock(broadcast=AsyncMock(), clear_cache=MagicMock(), set_video_playing=AsyncMock()))
    monkeypatch.setattr(client_module, "RESTART_DELAY", 0.1)
    core = client_module.ModuleHost()

    async def who(instance):
        reply = await core.call_route({"instance": instance, "method": "GET", "path": "/who"})
        return json.loads(base64.b64decode(reply["body"]))

    async def who_heard(instance):
        reply = await core.call_route({"instance": instance, "method": "GET", "path": "/heard"})
        return json.loads(base64.b64decode(reply["body"]))

    await core.start_modules()
    try:
        await _until(lambda: core.running == ["a", "b", "stuck"] and "dies" in core.paused
                     and (core._instances.get("stuck") and core._instances["stuck"].html), 30)
        a, b = await who("a"), await who("b")
        assert a["pid"] != b["pid"] and a["ppid"] == b["ppid"] != os.getpid()
        assert a["oom"] == "500" and a["fds"] < 12  # stdio, its two sockets, its event loop's
        assert not (tmp_path / "evil-ran").exists()

        # A public event reaches every instance through the core, the sender's too; a private one stays home
        await core.call_route({"instance": "a", "method": "GET", "path": "/shout"})
        for _ in range(100):
            if await who_heard("b"):
                break
            await asyncio.sleep(0.05)
        assert await who_heard("b") == [["md_fork.hello", "A"]]
        assert sorted(await who_heard("a")) == [["md_fork.hello", "A"], ["md_fork.private", "A"]]
        first_a = core._instances["a"].html

        config["modules"]["b"]["text"] = "B2"
        config["modules"]["a"]["position"] = "top_left"  # a move, not a restart
        stuck_pid = core._instances["stuck"].html.split()[-1].removesuffix("</p>")
        del config["modules"]["stuck"]
        await core.reload_modules()
        await _until(lambda: (conn := core._instances.get("b")) is not None and "B2" in (conn.html or ""), 30)
        assert core._instances["a"].html == first_a and (await who("a"))["pid"] == a["pid"]
        assert set(core._instances) == {"a", "b"}

        def gone(pid):
            try:
                os.kill(int(pid), 0)
            except ProcessLookupError:
                return True
            return False
        await _until(lambda: gone(stuck_pid), 15)  # forkserver.STOP_GRACE_SECONDS after its connection closed
    finally:
        await core.stop_modules()


@pytest.mark.asyncio
async def test_an_instance_that_ends_mid_video_lets_the_others_update_again(monkeypatch):
    from mirrordash_core.features.modules import client as client_module
    from mirrordash_core.screen import ConnectionManager
    manager = ConnectionManager()
    monkeypatch.setattr(client_module, "manager", manager)
    await manager.set_video_playing("tv", True)  # its process dies inside video_is_playing()
    reader = asyncio.StreamReader()
    reader.feed_eof()
    await client_module.ModuleHost()._serve(client_module.Connection(reader, MagicMock(), instance="tv"))
    assert manager.video_players == set()


def test_a_module_file_linked_out_of_the_modules_folders_isnt_read(tmp_path, monkeypatch):
    module_files = mirrordash_core.features.modules.module_files
    (tmp_path / "site" / "pkg").mkdir(parents=True)
    (tmp_path / "secret.json").write_text('{"admin": "hash"}')
    (tmp_path / "site" / "pkg" / "schema.json").symlink_to(tmp_path / "secret.json")
    (tmp_path / "site" / "pkg" / "en.json").write_text('{"title": "Clock"}')
    monkeypatch.setattr(module_files, "module_search_path", lambda: [str(tmp_path / "site")])
    assert module_files.module_file(tmp_path / "site" / "pkg", "schema.json") is None
    assert module_files.module_file(tmp_path / "site" / "pkg", "en.json") == b'{"title": "Clock"}'


@pytest.mark.parametrize("kind", ["site", "module"])
def test_children_keep_the_module_folder_when_their_home_changes(kind, tmp_path, monkeypatch):
    """A local run has no unit to set MIRRORDASH_MODULE_DIR, so get_module_dir falls back on HOME; a child's
    HOME is its own folder, so the forkserver hands it the folder, or a site installs into
    pkgs/<folder>/.mirrordash/module-data/pkgs/<folder> and the core never finds the module."""
    import os
    import socket

    from mirrordash_core.features.modules import forkserver
    monkeypatch.delenv("MIRRORDASH_MODULE_DIR", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(forkserver, "give_folder_to_user", lambda *args, **kwargs: None)
    environments = []
    monkeypatch.setattr(forkserver, "fork_child",
                        lambda main, sockets, uid, environment, umask: environments.append(environment))
    pairs = [socket.socketpair() for _ in range(2 if kind == "module" else 1)]
    uid = next(iter(forkserver.UIDS_ALLOWED_PER_CHILD_KIND[kind]))
    forkserver.spawn_child({"kind": kind, "uid": uid, "instance": "md-widget_1"},
                           [os.dup(a.fileno()) for a, _ in pairs], {kind: None}, sandboxed=False)
    assert environments[0]["MIRRORDASH_MODULE_DIR"] == str(tmp_path / ".mirrordash" / "module-data")
    assert environments[0]["HOME"] != str(tmp_path)
    for pair in pairs:
        for s in pair:
            s.close()


# The core's answers for an instance's lan-url names (local_names.py, ARCHITECTURE #70)

def _host_with_one_instance(monkeypatch, tmp_path):
    from mirrordash_core.features.modules import client as client_module
    from mirrordash_core.features.modules import lan
    schemas = {"md_ha": {"properties": {"url": {"type": "string", "format": "lan-url"}}}}
    config = {"globals": {}, "modules": {"ha": {"module": "md_ha", "url": "http://homeassistant.local:8123"}}}
    monkeypatch.setattr(client_module, "load_config", lambda: config)
    monkeypatch.setattr("mirrordash_core.features.modules.schema._installed_module_schemas", lambda: schemas)
    monkeypatch.setattr(lan, "_last_addresses", {"homeassistant.local": ["192.168.1.20"], "other.local": ["10.0.0.1"]})
    core = client_module.ModuleHost()
    conn = MagicMock(send=AsyncMock(), hosts_sent={})
    return client_module, lan, config, core, conn


@pytest.mark.asyncio
async def test_the_start_message_and_a_changed_refresh_carry_the_instances_hosts(monkeypatch, tmp_path):
    _, lan, config, core, conn = _host_with_one_instance(monkeypatch, tmp_path)
    core._open_instance = AsyncMock(return_value=conn)
    core._serve = AsyncMock()
    await core._start("ha", config["modules"]["ha"], {}, True)
    await asyncio.sleep(0)
    start = conn.send.await_args.args[0]
    assert start["t"] == "start" and start["hosts"] == {"homeassistant.local": ["192.168.1.20"]}
    assert conn.hosts_sent == start["hosts"]

    core._instances["ha"] = conn
    conn.send.reset_mock()
    await core._send_hosts()
    conn.send.assert_not_awaited()  # nothing changed

    lan._last_addresses["homeassistant.local"] = ["192.168.1.21"]
    await core._send_hosts()
    conn.send.assert_awaited_once_with({"t": "hosts", "hosts": {"homeassistant.local": ["192.168.1.21"]}})
    await core._send_hosts()
    conn.send.assert_awaited_once()  # and not again


@pytest.mark.asyncio
async def test_an_instance_gives_the_cores_answers_to_local_names(monkeypatch):
    from mirrordash_core import local_names
    from mirrordash_core.features.modules.instance import Host
    seen = []
    monkeypatch.setattr(local_names, "set_known", seen.append)
    host = Host(MagicMock(), MagicMock())
    host.loader = MagicMock(stop_modules=AsyncMock(), start_modules=AsyncMock(), shown=AsyncMock(), tasks={})
    host.link.send = AsyncMock()
    await host._start({"t": "start", "hosts": {"ha.local": ["192.168.1.20"], "bad": "x", "worse.local": [1], 5: []}})
    assert seen == [{"ha.local": ["192.168.1.20"]}]
    host._handle({"t": "hosts", "hosts": {"cam.local": ["192.168.1.30"]}})
    host._handle({"t": "hosts", "hosts": "nonsense"})
    assert seen == [{"ha.local": ["192.168.1.20"]}, {"cam.local": ["192.168.1.30"]}, {}]


def test_installed_schemas_are_read_once_and_handed_out_as_copies():
    from mirrordash_core.features.modules import schema
    ep = MagicMock()
    ep.name = "md-ha"
    with patch("mirrordash_core.features.modules.module_files.module_entry_points", return_value=[ep]), \
            patch.object(schema, "get_module_schema", return_value={"properties": {"a": {}}}) as read:
        first = schema._installed_module_schemas()
        first["md_ha"]["properties"]["b"] = {}  # a caller may change what it gets
        assert schema._installed_module_schemas() == {"md_ha": {"properties": {"a": {}}}}
        assert read.call_count == 1
        schema.forget_installed_schemas()
        schema._installed_module_schemas()
        assert read.call_count == 2


@pytest.mark.asyncio
async def test_a_reload_reads_the_schemas_again(monkeypatch):
    from mirrordash_core.features.modules import client as client_module
    from mirrordash_core.features.modules import schema
    monkeypatch.setattr(schema, "_installed_schemas", {"old": {}})
    monkeypatch.setattr(client_module.manager, "broadcast", AsyncMock())
    await client_module.ModuleHost().reload_modules()
    assert schema._installed_schemas is None


def _on_a_mirror(monkeypatch, tmp_path):
    from mirrordash_core.features.modules import lan
    (tmp_path / "helper").write_text("")
    monkeypatch.setattr(lan, "LAN_HELPER", str(tmp_path / "helper"))
    monkeypatch.setenv("MIRRORDASH_MODULE_SOCKET", str(tmp_path / "host.sock"))
    process = MagicMock(returncode=0, communicate=AsyncMock(return_value=(b"", b"")))
    return patch("asyncio.create_subprocess_exec", AsyncMock(return_value=process))


@pytest.mark.asyncio
async def test_a_save_looks_up_only_names_never_tried(monkeypatch, tmp_path):
    from mirrordash_core.features.modules import lan
    monkeypatch.setattr(lan, "_last_addresses", {"known.local": ["192.168.1.20"]})
    monkeypatch.setattr(lan, "_never_found", {"silent.local", "gone.local"})
    looked_up = []

    async def lan_addresses(hosts):
        looked_up.append(set(hosts))
        return {host: ["192.168.1.30"] for host in hosts}

    monkeypatch.setattr(lan, "lan_addresses", lan_addresses)
    modules = {"a": {"module": "md_ha", "url": "known.local"}, "b": {"module": "md_ha", "url": "silent.local"},
               "c": {"module": "md_ha", "url": "new.local"}}
    schemas = {"md_ha": {"properties": {"url": {"type": "string", "format": "lan-url"}}}}
    with _on_a_mirror(monkeypatch, tmp_path) as run, \
            patch("mirrordash_core.features.modules.schema._installed_module_schemas", return_value=schemas):
        await lan.apply(modules, {"a": 70100, "b": 70101, "c": 70102}, None)
    assert looked_up == [{"new.local"}]  # waited for the new name only
    assert run.await_args.args[3:] == ("70100=192.168.1.20", "70102=192.168.1.30")  # silent.local has nothing
    assert lan._never_found == {"silent.local"}  # a name taken out of the settings stops keeping the refresh quick


@pytest.mark.asyncio
async def test_the_refresh_looks_every_name_up_before_it_applies(monkeypatch):
    from mirrordash_core.features.modules import client as client_module
    modules = {"a": {"module": "md_ha", "url": "a.local"}, "b": {"module": "md_ha", "url": "b.local"}}
    schemas = {"md_ha": {"properties": {"url": {"type": "string", "format": "lan-url"}}}}
    monkeypatch.setattr(client_module, "load_config", lambda: {"globals": {}, "modules": modules})
    monkeypatch.setattr(client_module.lan, "next_refresh", lambda: 0)
    order = []
    monkeypatch.setattr(client_module.lan, "lan_addresses", AsyncMock(side_effect=lambda hosts: order.append(set(hosts))))
    core = client_module.ModuleHost()

    async def apply_lan(_):
        order.append("apply")
        raise asyncio.CancelledError  # one round

    core._apply_lan = apply_lan
    with patch("mirrordash_core.features.modules.schema._installed_module_schemas", return_value=schemas), \
            pytest.raises(asyncio.CancelledError):
        await core._refresh_lan()
    assert order == [{"a.local", "b.local"}, "apply"]
