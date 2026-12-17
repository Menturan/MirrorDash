"""What the screen map (templates/screen_map.html) shows besides a module's name: the marks for its core
settings that differ from the default, the carousel groups that take turns in one place, and a card wider
than its column as wide as on the mirror."""
from itertools import groupby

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


def band_of(position: str) -> list[str]:
    """The positions side by side with this one, itself included: one band of the screen."""
    row, _, column = position.partition("_")
    return [f"{row}_{c}" for c in ("left", "center", "right")] if column in ("left", "center", "right") else [position]


def first_tile(item: dict) -> dict:
    return item.get("tile") or item["members"][0]


def band_rows(screen_layout: dict, positions: list[str]) -> list[dict]:
    """A band of the map as rows, from its edge inward: {"cells": {position: its items (stacks())}}, and {"wide": m,
    "position"} for a wide card, across the band. The order of the instances (`order`) decides, whatever their position:
    a wide card goes beyond those before it, and those after it go beyond it, as on the mirror (static/js/kiosk/bands.js).
    A module that is off stays in the map but is never wide: the mirror draws nothing for it, so it sits in its own
    column. "first" and "last" are the instances a module moved past the whole row goes before and after."""
    items = sorted(((p, item) for p in positions for item in stacks(screen_layout.get(p, []))),
                   key=lambda placed: first_tile(placed[1])["order"])
    rows = [{"cells": {p: [] for p in positions}}]
    for position, item in items:
        if len(positions) > 1 and "tile" in item and item["tile"]["enabled"] and item["tile"]["width_percent"] >= WIDE:
            row = {"wide": item["tile"], "position": position}
            rows += [row, {"cells": {p: [] for p in positions}}]
        else:
            row = rows[-1]
            row["cells"][position].append(item)
        row["last"] = first_tile(item)["id"]
        row.setdefault("first", row["last"])
    # A row of cells with nothing in it goes, but an empty band keeps one: the places to drop a module
    filled = [row for row in rows if "first" in row]
    return filled if any("cells" in row for row in filled) else [*filled, rows[-1]]


def step_past(rows: list[dict], instance_id: str, direction: int) -> str | None:
    """The instance that one step away from the band's edge (1) or toward it (-1) moves this one past: the next one at
    its position in its row, else the wide card beyond the row; for a wide card, the whole row. None at the end."""
    for i, row in enumerate(rows):
        beyond = rows[i + direction] if 0 <= i + direction < len(rows) else {}
        past_row = beyond.get("last" if direction > 0 else "first")
        if "wide" in row:
            if row["wide"]["id"] == instance_id:
                return past_row
            continue
        for items in row["cells"].values():
            for place, item in enumerate(items):
                ids = [m["id"] for m in item.get("members") or [item["tile"]]]
                if instance_id in ids:
                    target, beside = ids.index(instance_id) + direction, place + direction
                    if 0 <= target < len(ids):
                        return ids[target]  # within its carousel group
                    # A group is where its first member is, so past that one is past the whole group
                    return first_tile(items[beside])["id"] if 0 <= beside < len(items) else past_row
    return None
