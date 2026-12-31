# SPDX-License-Identifier: AGPL-3.0-only
"""The measuring over days (features/measure) in words and rows, for Logs → Diagnostics and its download.
Both read the saved samples: call them in a thread."""

from datetime import datetime

from mirrordash_core.config import load_config
from mirrordash_core.dates import admin_date
from mirrordash_core.features.measure import analysis, watch

ROWS = (("screen", "Screen", "MB"), ("core", "MirrorDash", "MB"), ("modules", "Modules", "MB"),
        ("matter", "Matter", "MB"), ("available", "Free memory", "MB"), ("temp", "Temperature", "°C"))


def _date(t: int) -> str:
    """"Dec 22" (by the date format), in the mirror's time zone, like the bell's."""
    return admin_date(datetime.fromtimestamp(t).astimezone())


def _days(seconds: int) -> str:
    days = seconds // analysis.DAY
    return "less than a day" if not days else "1 day" if days == 1 else f"{days} days"


def measuring() -> dict | None:
    """What to show, or None when the measuring is off and nothing is saved."""
    on = watch.on_until(load_config()) is not None
    result = watch.result()
    now, before = result["now"], result["before"]
    if not (on or now or before):
        return None

    # The file names are <app version>_<OS build>
    app, _, _ = result["version"].partition("_")
    old_app, _, old_build = (result["baseline"] or "").partition("_")
    columns = []
    if now:
        columns.append(("Now", now))
    if before:
        columns.append((old_app if old_app != app else old_build, before))
    rows = [(name, [f"{values[key]:.0f} {unit}" if values.get(key) is not None else "-" for _, values in columns])
            for key, name, unit in ROWS if any(values.get(key) is not None for _, values in columns)]

    span = result["latest"]["t"] - result["since"] if now else 0
    fine = False
    if not on:
        line = "Measuring is off." + (f" The figures are the last ones, from {_date(result['latest']['t'])}."
                                      if now else "")
    elif not now:
        line = "The first figures come within 5 minutes."
    elif result["findings"]:
        line = None
    elif result["ready"]:
        fine, line = True, f"Nothing unusual in {_days(span)}."
    else:
        line = f"Measuring since {_date(result['since'])}. Slow growth shows after {_days(analysis.GROWTH_SPAN)} without a restart."

    return {"findings": [finding["text"] for finding in result["findings"]], "line": line, "fine": fine,
            "headers": [header for header, _ in columns], "rows": rows,
            "measured": f"{app}, measured for {_days(span)}." if now else None}


def measuring_text() -> str:
    """The same for the diagnostics download."""
    view = measuring()
    if not view:
        return "Off, nothing saved."
    lines = view["findings"] + ([view["line"]] if view["line"] else [])
    if view["rows"]:
        table = [("", view["headers"]), *view["rows"]]
        lines += [f"{name:<12}" + "".join(f"{cell:>16}" for cell in cells) for name, cells in table]
    if view["measured"]:
        lines.append(view["measured"])
    return "\n".join(lines)
