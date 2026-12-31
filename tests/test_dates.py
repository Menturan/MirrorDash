# SPDX-License-Identifier: AGPL-3.0-only
"""The "Date format" setting (dates.py, ARCHITECTURE #72): words from the language, order from the setting."""

from datetime import date, datetime

import pytest

from mirrordash_core import dates

DAY = date(2026, 12, 3)  # a Thursday; a day below 10 and a month above it can't be mixed up


def cfg(language="en", choice="auto"):
    return {"language": language, "date_format": choice}


@pytest.mark.parametrize("language, choice, args, text", [
    ("sv", "auto", {}, "3 dec."),
    ("sv", "auto", {"weekday": "short"}, "tors 3 dec."),
    ("sv", "auto", {"weekday": "long", "month": "long", "year": True}, "torsdag 3 december 2026"),
    ("en", "auto", {}, "Dec 3"),
    ("en", "auto", {"weekday": "long"}, "Thursday, Dec 3"),
    ("en", "auto", {"month": "long", "year": True}, "December 3, 2026"),
    ("de", "auto", {"weekday": "short", "month": "long"}, "Do., 3. Dezember"),
    ("de", "auto", {"year": True}, "3. Dez. 2026"),
    ("ru", "auto", {"month": "long", "year": True}, "3 декабря 2026\u202fг."),  # "y 'г'." keeps its literal
    ("ru", "auto", {"weekday": "long"}, "четверг, 3 дек."),
    ("fi", "auto", {"weekday": "short", "month": "long"}, "to 3.12."),  # numbers: no month name to lengthen
    ("ja", "auto", {"weekday": "short"}, "12月3日(木)"),
    ("li", "auto", {}, "Dec 3"),  # babel doesn't know it: English
    ("sv", "nonsense", {}, "3 dec."),
    ("sv", "d MMMM y", {}, "3 dec."),
    ("sv", "d MMMM y", {"weekday": "long", "month": "long", "year": True}, "torsdag 3 december 2026"),
    ("en", "d MMMM y", {"weekday": "short"}, "Thu 3 Dec"),
    ("en", "MMMM d, y", {"weekday": "short"}, "Thu, Dec 3"),
    ("en", "MMMM d, y", {"month": "long", "year": True}, "December 3, 2026"),
    ("en", "dd/MM/y", {}, "03/12"),
    ("en", "dd/MM/y", {"weekday": "short", "month": "long", "year": True}, "Thu 03/12/2026"),
    ("en", "dd.MM.y", {}, "03.12."),
    ("en", "dd.MM.y", {"weekday": "long", "year": True}, "Thursday 03.12.2026"),
    ("en", "dd-MM-y", {}, "03-12"),
    ("en", "dd-MM-y", {"year": True}, "03-12-2026"),
    ("en", "MM/dd/y", {}, "12/03"),
    ("en", "MM/dd/y", {"weekday": "short", "year": True}, "Thu 12/03/2026"),
    ("en", "y-MM-dd", {}, "12-03"),
    ("en", "y-MM-dd", {"year": True}, "2026-12-03"),
    ("en", "y/MM/dd", {}, "12/03"),
    ("sv", "y/MM/dd", {"weekday": "short", "year": True}, "tors 2026/12/03"),
])
def test_a_day_is_written_by_language_and_setting(language, choice, args, text):
    assert dates.format_date(DAY, cfg(language, choice), **args) == text


def test_every_choice_writes_a_day_with_and_without_the_year_and_weekday():
    for choice in dates.DATE_FORMATS:
        for weekday in (None, "short", "long"):
            for year in (False, True):
                text = dates.format_date(DAY, cfg("sv", choice), weekday=weekday, year=year)
                assert ("2026" in text) == year and ("tors" in text) == bool(weekday), (choice, text)


@pytest.mark.parametrize("language, choice, expected", [
    ("sv", "auto", False), ("en", "auto", True), ("ja", "auto", True), ("fi", "auto", False), ("lt", "auto", True),
    ("sv", "MMMM d, y", True), ("en", "d MMMM y", False), ("en", "dd.MM.y", False), ("sv", "MM/dd/y", True),
    ("sv", "y-MM-dd", True),
])
def test_whether_the_month_comes_first(language, choice, expected):
    assert dates.month_first(cfg(language, choice)) is expected


@pytest.mark.parametrize("language, choice, text", [
    ("sv", "auto", "3 Dec 2026"), ("ja", "auto", "Dec 3, 2026"), ("ru", "auto", "3 Dec 2026"),
    ("en", "auto", "Dec 3, 2026"), ("sv", "MMMM d, y", "Dec 3, 2026"), ("de", "dd.MM.y", "03.12.2026"),
])
def test_the_admin_page_is_in_english_in_the_mirrors_order(language, choice, text):
    assert dates.admin_date(datetime(2026, 12, 3, 9, 30), cfg(language, choice), year=True) == text


def test_the_admin_page_reads_the_saved_settings(monkeypatch):
    monkeypatch.setattr(dates, "load_config", lambda: {"globals": cfg("sv")})
    assert dates.admin_date(DAY) == "3 Dec"
