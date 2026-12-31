# SPDX-License-Identifier: AGPL-3.0-only
"""The type picks a setting's box, the format changes it, never the key's name (ARCHITECTURE #53)."""

import re

import pytest

from mirrordash_core import forms
from mirrordash_core.forms import render_array_item, render_schema_form


@pytest.fixture(autouse=True)
def date_setting(monkeypatch):
    """The saved global settings the forms read; a test changes them (day first: Swedish)."""
    settings = {"language": "sv"}
    monkeypatch.setattr(forms, "load_config", lambda: {"globals": settings})
    return settings


def test_the_type_picks_the_box_the_format_changes_it_never_the_name():
    schema = {"properties": {
        "token": {"type": "string", "title": "Token"},
        "text": {"type": "string", "title": "Text"},
        "color": {"type": "string", "title": "Colour"},
        "days": {"type": "integer", "title": "Days", "minimum": 1, "maximum": 7},
        "provider": {"type": "string", "title": "Provider", "enum": ["open_meteo", "smhi"]},
    }}
    html = render_schema_form(schema, {}, "modules[m]", "m")
    assert 'type="password"' not in html and "<textarea" not in html and 'type="color"' not in html
    assert 'type="range"' not in html and 'type="number"' in html  # minimum and maximum: rules, not a slider
    assert ">Open meteo</option>" in html and ">Smhi</option>" in html  # without enum_titles: readable, not capitals


def test_a_list_items_colour_and_icon_by_their_format():
    item = render_array_item("modules[m]", "calendars", {"color": {"type": "string", "format": "color"},
                                                          "icon": {"type": "string", "format": "icon"},
                                                          "name": {"type": "string"}}, 0, {}, "Calendar")
    assert item.count("color-swatch-btn") == 7 and "data-icon-input" in item
    plain = render_array_item("modules[m]", "calendars", {"color": {"type": "string"}}, 0, {}, "Calendar")
    assert "color-swatch-btn" not in plain


def test_the_colour_picker_is_never_sent_and_the_saved_value_stays_in_the_text_box():
    for saved in ("var(--color-rose-pink)", "#fff", "tomato"):
        item = render_array_item("modules[m]", "calendars", {"color": {"type": "string", "format": "color"}}, 0,
                                 {"color": saved}, "Calendar")
        picker = re.search(r'<input type="color"[^>]*>', item)[0]
        assert " name=" not in picker and "aria-label=" in picker
        assert f'name="modules[m][calendars][0][color]" value="{saved}"' in item


DAY = {"type": "string", "format": "month-day", "title": "First day"}


def day_form(saved, prop=DAY, **schema):
    return render_schema_form({"properties": {"first": prop}, **schema}, {"first": saved}, "modules[m]", "m")


def chosen(html):
    """The hidden input's value and the two drop-downs' selected options."""
    value = re.search(r'data-month-day name="modules\[m\]\[first\]" value="([^"]*)"', html)[1]
    return value, re.findall(r'<option value="(\d\d)" selected', html)


@pytest.mark.parametrize("saved, value, selected", [
    ("12-01", "12-01", ["01", "12"]), ("2016-02-29", "02-29", ["29", "02"]),
    ("02-30", "", []), ("1 December", "", []), ("", "", []),
])
def test_a_day_of_the_year_is_two_drop_downs_and_one_named_value(saved, value, selected):
    html = day_form(saved)
    assert chosen(html) == (value, selected)
    assert html.count('name="') == 1 and 'aria-label="First day, day"' in html and 'aria-label="First day, month"' in html
    assert '<label for="field-modules-m--first"' in html and 'id="field-modules-m--first" class="form-control" data-day' in html
    assert "required" not in html


def test_a_day_of_the_year_offers_only_its_months_days():
    assert 'value="30" disabled hidden' in day_form("02-01") and 'value="29">' in day_form("02-01")
    assert "disabled" not in day_form("")


def test_a_required_day_of_the_year_requires_both_drop_downs():
    assert len(re.findall(r"<select required", day_form("", required=["first"]))) == 2


def test_the_reset_link_says_the_day_in_words():
    assert 'data-default-text="1 December"' in day_form("", DAY | {"default": "12-01"})


def test_a_month_first_date_format_puts_the_month_first(date_setting):
    date_setting["date_format"] = "MMMM d, y"
    html = day_form("12-03", DAY | {"default": "12-01"})
    assert chosen(html) == ("12-03", ["12", "03"])
    assert 'id="field-modules-m--first" class="form-control" data-month' in html and html.count('id="field-modules-m--first"') == 1
    assert 'data-default-text="December 1"' in html


def test_a_date_is_the_browsers_date_picker():
    html = day_form("2026-06-10", {"type": "string", "format": "date"}, required=["first"])
    assert re.search(r'<input required type="date" [^>]*value="2026-06-10"', html)
    assert 'type="date"' in day_form("", {"type": "string", "format": "date"})
