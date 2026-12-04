"""fetch(cache=False) never touches the module's cache_dir (urllib is mocked, no network)."""
import asyncio
import io
import json
import urllib.error
from email.message import Message

from mirrordash_core.features.modules import module_fetch

URL = "https://auth.example.org/token"


def make(tmp_path, monkeypatch, outcomes):
    """fetch_json over cache_dir=tmp_path; each call gets the next outcome (an answer or an exception)."""
    awake = asyncio.Event()
    awake.set()
    answers = iter(outcomes)

    def urlopen(*args, **kwargs):
        outcome = next(answers)
        if isinstance(outcome, Exception):
            raise outcome
        response = io.BytesIO(json.dumps(outcome).encode())
        response.headers = Message()
        return response

    monkeypatch.setattr(module_fetch.urllib.request, "urlopen", urlopen)
    return module_fetch._make_fetch(str(tmp_path), "m", awake)[1]


def call(fetch_json, **kwargs):
    return asyncio.run(fetch_json(URL, method="POST", data={"refresh_token": "r"}, **kwargs))


def test_a_cached_call_saves_its_answer_and_shows_it_on_failure(tmp_path, monkeypatch):
    fetch_json = make(tmp_path, monkeypatch, [{"token": "a"}, urllib.error.URLError("down")])
    assert call(fetch_json, max_age=0) == ({"token": "a"}, None)
    assert len(list(tmp_path.iterdir())) == 1
    assert call(fetch_json, max_age=0) == ({"token": "a"}, "offline")


def test_without_cache_nothing_is_saved(tmp_path, monkeypatch):
    fetch_json = make(tmp_path, monkeypatch, [{"token": "a"}])
    assert call(fetch_json, cache=False) == ({"token": "a"}, None)
    assert list(tmp_path.iterdir()) == []


def test_without_cache_a_failure_has_no_old_answer(tmp_path, monkeypatch):
    fetch_json = make(tmp_path, monkeypatch, [{"token": "a"}, urllib.error.URLError("down")])
    call(fetch_json, max_age=0)  # a cached success for the same request
    assert call(fetch_json, cache=False) == (None, "offline")


def test_without_cache_a_young_saved_answer_is_not_reused(tmp_path, monkeypatch):
    fetch_json = make(tmp_path, monkeypatch, [{"token": "a"}, {"token": "b"}])
    call(fetch_json, max_age=0)
    assert call(fetch_json, cache=False, max_age=3600) == ({"token": "b"}, None)
