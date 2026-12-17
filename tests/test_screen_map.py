"""The screen map's marks and carousel stacks (features/modules/screen_map.py)."""
from mirrordash_core.admin import templates
from mirrordash_core.features.modules import routes  # noqa: F401  registers screen_rows
from mirrordash_core.features.modules.screen_map import (
    badges,
    band_rows,
    stacks,
    step_past,
)
from mirrordash_core.forms import DAYS

BOTTOM = ["bottom_left", "bottom_center", "bottom_right"]


def _tile(name, order=0, **settings):
    return {"id": name.lower(), "order": order, "name": name, "icon": "fa-clock", "enabled": True, "module": "m", "package": None,
            "disabled_reason": None, "carousel_group": "", "carousel_interval": None, "width_percent": 0,
            "badges": badges(settings), **settings}


def _map(layout):
    return templates.env.get_template("screen_map.html").render(screen_layout=layout, interactive=True)


def test_no_marks_for_settings_at_their_default():
    assert badges({}) == []
    assert badges({"schedule": {"days": list(DAYS), "from": "", "to": ""}, "show_in_privacy": False,
                   "width_percent": 0, "height_percent": 0}) == []


def test_marks_for_a_schedule_privacy_and_a_size():
    marks = badges({"schedule": {"days": ["sun", "sat"], "from": "18:00", "to": ""}, "show_in_privacy": True,
                    "width_percent": 40, "height_percent": 0})
    assert [(m["icon"], m["text"]) for m in marks] == [
        ("fa-calendar-days", "18:00–24:00 Sat, Sun"),  # the week's order, a blank end is midnight
        ("fa-eye", ""),
        ("fa-expand", "W 40%"),
    ]
    assert badges({"schedule": {"days": [], "from": "", "to": ""}})[0]["text"] == "No days"
    assert badges({"schedule": {"days": ["fri", "mon", "tue", "wed", "thu"]}})[0]["text"] == "Mon–Fri"
    assert badges({"schedule": {"days": ["mon", "tue", "wed", "sat", "sun"]}})[0]["text"] == "Mon–Wed, Sat, Sun"
    assert badges({"schedule": "junk", "width_percent": "40"}) == []


def test_a_carousel_group_is_one_stack_where_its_first_member_is():
    placed = [{"id": "a"}, {"id": "b", "carousel_group": "cal", "carousel_interval": 20}, {"id": "c"},
              {"id": "d", "carousel_group": "cal"}, {"id": "e", "carousel_group": "other"}]
    items = stacks(placed)
    assert [item.get("tile", {}).get("id") or [m["id"] for m in item["members"]] for item in items] == [
        "a", ["b", "d"], "c", ["e"]]
    assert items[1]["group"] == "cal" and items[1]["interval"] == 20
    assert items[3]["interval"] == 15  # the setting's default


def test_the_map_draws_a_group_as_a_stack_and_the_marks():
    html = _map({"top_left": [_tile("Familj", carousel_group="cal", carousel_interval=20),
                              _tile("Clock", show_in_privacy=True), _tile("Uno", carousel_group="cal")]})
    stack = html[html.index('<div class="mirror-stack">'):html.index('aria-label="Clock on the mirror"')]
    assert "every 20 s" in stack and "Familj" in stack and "Uno" in stack  # both members, before Clock
    assert '<span class="sr-only">Shown in privacy mode</span>' in html
    assert 'aria-label="Move Uno down"' in html  # the arrows still go by the whole position


def test_the_bottom_row_stacks_upward_so_its_arrows_turn_round():
    """On the mirror the first module at a bottom position is the lowest (style.css #bottom_*): its arrow up
    moves it later in the order, and it has no arrow down."""
    def arrow(html, direction):
        i = html.index(f'aria-label="Move Skollov {direction}"')
        return html[i:html.index("<i ", i)]
    bottom, top = (_map({position: [_tile("Skollov"), _tile("News")]}) for position in ("bottom_center", "top_left"))
    assert "direction=down" in arrow(bottom, "up") and "hidden" not in arrow(bottom, "up") and "hidden" in arrow(bottom, "down")
    assert "direction=down" in arrow(top, "down") and "hidden" not in arrow(top, "down") and "hidden" in arrow(top, "up")


def _band(*names_and_columns):
    """The bottom band with these in the settings' order; a name in capitals is a wide card."""
    layout = {}
    for order, (name, column) in enumerate(names_and_columns):
        layout.setdefault(f"bottom_{column}", []).append(_tile(name, order, width_percent=100 if name.isupper() else 30))
    return layout


def _rows(layout):
    return [row["wide"]["name"] if "wide" in row else [[i["tile"]["name"] for i in items] for items in row["cells"].values()]
            for row in band_rows(layout, BOTTOM)]


def test_the_order_decides_the_rows_whatever_the_position():
    """As the mirror lays it out (bands.js): a wide card goes beyond those before it, those after it beyond it."""
    news, candles, hours, skollov = ("NEWS", "center"), ("CANDLES", "center"), ("Hours", "left"), ("Skollov", "center")
    ha = ("Ha", "right")
    three = [["Hours"], ["Skollov"], ["Ha"]]
    assert _rows(_band(news, hours, skollov, ha, candles)) == ["NEWS", three, "CANDLES"]
    assert _rows(_band(news, candles, hours, skollov, ha)) == ["NEWS", "CANDLES", three]  # the corners too
    assert _rows(_band(hours, news, skollov)) == [[["Hours"], [], []], "NEWS", [[], ["Skollov"], []]]
    assert _rows(_band(news)) == ["NEWS", [[], [], []]]  # the places to drop a module are still there
    assert _rows({}) == [[[], [], []]]


def test_a_module_that_is_off_is_never_wide_in_the_map():
    """The mirror draws nothing for it, so it stays in the map (to be turned on there) in its own column."""
    layout = _band(("NEWS", "center"), ("Hours", "left"))
    layout["bottom_center"][0]["enabled"] = False
    assert _rows(layout) == [[["Hours"], ["NEWS"], []]]
    html = _map(layout)
    assert 'data-instance="news" data-position="bottom_center" data-width="0"' in html and 'data-wide="50"' in html


def test_a_step_goes_past_a_whole_row_or_the_next_in_its_column():
    rows = band_rows(_band(("NEWS", "center"), ("Hours", "left"), ("Skollov", "center"), ("Waste", "left"), ("CANDLES", "center")), BOTTOM)
    assert step_past(rows, "candles", -1) == "hours" and step_past(rows, "news", 1) == "waste"  # the row's first and last
    assert step_past(rows, "hours", 1) == "waste" and step_past(rows, "hours", -1) == "news"
    assert step_past(rows, "skollov", 1) == "candles"  # alone in its column there: past the wide card
    assert step_past(rows, "news", -1) is None and step_past(rows, "candles", 1) is None


def test_the_map_draws_the_rows_with_their_ends():
    html = _map(_band(("NEWS", "center"), ("Hours", "left"), ("Skollov", "center"), ("CANDLES", "center")))
    assert html.count('data-first="hours" data-last="skollov"') == 1
    assert html.index("mirror-tile-grip") < html.index("fa-clock")  # the grip is leftmost


def test_a_carousel_at_the_bottom_stacks_upward_too_and_a_step_goes_past_all_of_it():
    """Its first module is the lowest, as the arrows and a drop take it; at the top it is the highest."""
    def layout(position):
        return {position: [_tile("Lunch", 0, carousel_group="fam"), _tile("Holidays", 1, carousel_group="fam"), _tile("Waste", 2)]}

    def name_at(html, name):
        return html.index(f'aria-label="{name} on the mirror"')
    bottom, top = _map(layout("bottom_center")), _map(layout("top_center"))
    assert name_at(bottom, "Holidays") < name_at(bottom, "Lunch") and name_at(top, "Lunch") < name_at(top, "Holidays")
    rows = band_rows(layout("bottom_center"), BOTTOM)
    assert step_past(rows, "lunch", 1) == "holidays" and step_past(rows, "holidays", 1) == "waste"
    assert step_past(rows, "waste", -1) == "lunch"  # not between the two, where it would stay in place
