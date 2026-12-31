# SPDX-License-Identifier: AGPL-3.0-only
"""How a date is written, by the "Date format" setting (ARCHITECTURE #72): the words come from the
mirror's language, the order and style from the setting. babel is imported inside the functions: it is
about 5 MB in each process that uses it, and every module runs in its own."""

import re

from mirrordash_core.config import load_config

# The setting's choices: saved value (a CLDR pattern) -> title. 31 December can't be read the other way round.
DATE_FORMATS = {
    "auto": "Automatic (follows the language)",
    "d MMMM y": "31 December 2026",
    "MMMM d, y": "December 31, 2026",
    "dd/MM/y": "31/12/2026",
    "dd.MM.y": "31.12.2026",
    "dd-MM-y": "31-12-2026",
    "MM/dd/y": "12/31/2026",
    "y-MM-dd": "2026-12-31",
    "y/MM/dd": "2026/12/31",
}
# The word choices: day and month, what follows the weekday, what comes before the year
_WORDS = {"d MMMM y": ("d MMM", " ", " "), "MMMM d, y": ("MMM d", ", ", ", ")}
# The number choices: each one without its year (the German style keeps its last dot)
_NUMBERS = {"dd/MM/y": "dd/MM", "dd.MM.y": "dd.MM.", "dd-MM-y": "dd-MM",
            "MM/dd/y": "MM/dd", "y-MM-dd": "MM-dd", "y/MM/dd": "MM/dd"}
_QUOTED = r"'(?:[^']|'')*'"  # literal words in a pattern (Russian "y 'г'."): their letters are no fields


def _locale(globals_config: dict):
    """The mirror's language as babel's locale; English for one babel doesn't know."""
    from babel import Locale, UnknownLocaleError
    try:
        return Locale.parse(str(globals_config.get("language") or "en"))
    except (UnknownLocaleError, ValueError):
        return Locale("en")


def date_pattern(globals_config: dict, weekday: str | None = None, month: str = "short", year: bool = False) -> str:
    """The CLDR pattern to write a day with. weekday: None, "short" or "long"; month: "short" or "long"
    (the number choices have no month names, so it is ignored there)."""
    choice = globals_config.get("date_format")
    if choice in _WORDS:
        day_month, after_weekday, before_year = _WORDS[choice]
        pattern = (f"E{after_weekday}" if weekday else "") + day_month + (f"{before_year}y" if year else "")
    elif choice in _NUMBERS:
        pattern = ("E " if weekday else "") + (choice if year else _NUMBERS[choice])
    else:  # "auto", also when the setting is missing or unknown
        skeleton = ("y" if year else "") + "MMM" + ("E" if weekday else "") + "d"
        pattern = _locale(globals_config).datetime_skeletons[skeleton].pattern

    def width(match) -> str:
        found = match[0]
        if found[0] in "Ec":
            return "EEEE" if weekday == "long" else "EEE"
        if found[0] in "ML" and month == "long":
            return found[0] * 4
        return found
    return re.sub(rf"{_QUOTED}|E+|c+|MMM+|LLL+", width, pattern)


def format_date(day, globals_config: dict, weekday: str | None = None, month: str = "short",
                year: bool = False) -> str:
    """The day (a date or datetime) in words or numbers, in the mirror's language and date format."""
    from babel.dates import format_date as babel_format_date
    return babel_format_date(day, date_pattern(globals_config, weekday, month, year), locale=_locale(globals_config))


def month_first(globals_config: dict) -> bool:
    """Whether the month comes before the day."""
    fields = re.sub(_QUOTED, "", date_pattern(globals_config))
    return re.search("[ML]", fields).start() < fields.index("d")


def admin_date(day, globals_config: dict | None = None, year: bool = False) -> str:
    """format_date for the admin page, which is always in English. On "auto" only the order follows the
    mirror's language, never its literal words. globals_config: the saved one when not given."""
    if globals_config is None:
        globals_config = load_config().get("globals", {})
    choice = globals_config.get("date_format")
    if choice not in _WORDS and choice not in _NUMBERS:
        choice = "MMMM d, y" if month_first(globals_config) else "d MMMM y"
    return format_date(day, {"language": "en", "date_format": choice}, year=year)
