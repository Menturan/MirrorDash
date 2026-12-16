"""What the screen map (templates/screen_map.html) shows besides a module's name: the marks for its core
settings that differ from the default, the carousel groups that take turns in one place, and a card wider
than its column as wide as on the mirror."""
from itertools import groupby, zip_longest

from mirrordash_core.forms import DAYS


def day_ranges(days: list) -> str:
    """The days in the week's order, three or more in a row as a range: "Mon–Fri", "Mon–Wed, Sat, Sun"."""
    chosen = [i for i, day in enumerate(DAYS) if day in days]
    runs = [[DAYS[i].capitalize() for _, i in run] for _, run in groupby(enumerate(chosen), lambda n_i: n_i[1] - n_i[0])]
    return ", ".join(f"{run[0]}–{run[-1]}" if len(run) >= 3 else ", ".join(run) for run in runs)


def badges(instance_config: dict) -> list[dict]:
    """The core settings worth a mark on the tile, each {icon, text, label}: a schedule, being shown in
    privacy mode, a size of its own. Nothing for a setting at its default."""
    marks = []
    schedule = instance_config.get("schedule")
    if isinstance(schedule, dict):
        start, end, days = schedule.get("from") or "", schedule.get("to") or "", schedule.get("days")
        some_days = isinstance(days, list) and set(days) != set(DAYS)
        if start or end or some_days:
            hours = f"{start or '00:00'}–{end or '24:00'}" if start or end else ""
            on = day_ranges(days) if some_days else ""
            marks.append({"icon": "fa-calendar-days", "text": " ".join(filter(None, [hours, on])) or "No days",
                          "label": "Schedule"})
    if instance_config.get("show_in_privacy") is True:
        marks.append({"icon": "fa-eye", "text": "", "label": "Shown in privacy mode"})
    sizes = [f"{name} {value}%" for name, value in (("W", instance_config.get("width_percent")),
                                                     ("H", instance_config.get("height_percent")))
             if isinstance(value, int) and value > 0]
    if sizes:
        marks.append({"icon": "fa-expand", "text": " ".join(sizes), "label": "Size of its own"})
    return marks


def stacks(placed: list[dict]) -> list[dict]:
    """The instances at one position as the mirror shows them: {"tile": m} for one on its own, or
    {"group", "interval", "members"} for a carousel group, where its first member is (core.js puts the
    group's container there too)."""
    items, groups = [], {}
    for m in placed:
        group = m.get("carousel_group") or ""
        if not group:
            items.append({"tile": m})
        elif group in groups:
            groups[group]["members"].append(m)
        else:
            groups[group] = {"group": group, "interval": m.get("carousel_interval") or 15, "members": [m]}
            items.append(groups[group])
    return items


# ponytail: the mirror (bands.js) measures whether a card lies over another; the map can't, so it goes by the
# Width setting: a little over a third rarely reaches a neighbour's card, half the screen does.
WIDE = 50


def band_rows(screen_layout: dict, positions: list[str]) -> list[dict]:
    """A band of the map as rows, from its edge inward: {"cells": {position: its items (stacks())}}, and
    {"wide": m, "position"} for a wide card, across the band. A wide card goes by its place in its own position:
    it comes before the items at the same place in the others, as on the mirror (static/js/kiosk/bands.js)."""
    def is_wide(item):
        return len(positions) > 1 and ((item or {}).get("tile") or {}).get("width_percent", 0) >= WIDE

    rows = [{"cells": {p: [] for p in positions}}]
    for items in zip_longest(*(stacks(screen_layout.get(p, [])) for p in positions)):
        wides = [{"wide": item["tile"], "position": p} for p, item in zip(positions, items, strict=True) if is_wide(item)]
        if wides:
            wides.sort(key=lambda row: -row["wide"]["width_percent"])
            rows += [*wides, {"cells": {p: [] for p in positions}}]
        for p, item in zip(positions, items, strict=True):
            if item and not is_wide(item):
                rows[-1]["cells"][p].append(item)
    # A row of cells with nothing in it goes, but an empty band keeps one: the places to drop a module
    filled = [row for row in rows if "wide" in row or any(row["cells"].values())]
    return filled if any("cells" in row for row in filled) else [*filled, rows[-1]]
