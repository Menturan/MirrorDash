"""The screen map's marks and carousel stacks (features/modules/screen_map.py)."""
from mirrordash_core.admin import templates
from mirrordash_core.features.modules import routes  # noqa: F401  registers screen_rows
from mirrordash_core.features.modules.screen_map import badges, band_rows, stacks
from mirrordash_core.forms import DAYS

BOTTOM = ["bottom_left", "bottom_center", "bottom_right"]


def _tile(name, **settings):
    return {"id": name.lower(), "name": name, "icon": "fa-clock", "enabled": True, "module": "m", "package": None,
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


def test_a_wide_card_goes_across_the_band_at_its_place():
    """As the mirror lays it out (bands.js): first in its position, News keeps the edge and the others go beyond
    it; second, it goes beyond the first card of every position and before their second."""
    def rows(**layout):
        return [row["wide"]["name"] if "wide" in row else [[i["tile"]["name"] for i in items] for items in row["cells"].values()]
                for row in band_rows({f"bottom_{column}": tiles for column, tiles in layout.items()}, BOTTOM)]
    hours, waste, skollov, news = _tile("Hours"), _tile("Waste"), _tile("Skollov"), _tile("News", width_percent=100)
    assert rows(left=[hours, waste], center=[news, skollov]) == ["News", [["Hours", "Waste"], ["Skollov"], []]]
    assert rows(left=[hours, waste], center=[skollov, news]) == [[["Hours"], ["Skollov"], []], "News", [["Waste"], [], []]]
    assert rows(center=[news]) == ["News", [[], [], []]]  # the places to drop a module are still there
    assert rows() == [[[], [], []]]
    assert rows(left=[_tile("Weather", width_percent=35)]) == [[["Weather"], [], []]]  # a little over a third: in its column


def test_the_map_draws_a_wide_card_as_wide_as_on_the_mirror():
    html = _map({"bottom_left": [_tile("Hours")], "bottom_center": [_tile("News", width_percent=100)]})
    wide = 'style="width: 100%; justify-self: center"'
    assert html.index("Hours settings") < html.index(wide) < html.index("News settings")  # drawn upward: Hours above News
