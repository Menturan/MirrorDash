"""A card so wide that it would lie over the cards beside it gets past them, or they past it
(static/js/kiosk/bands.js), in WebKit as the mirror's screen runs. Left out of the default run
like test_visual_card_size.py. Run: uv run pytest tests/test_visual_bands.py"""
import pytest
from test_visual_card_size import _mirror_page

pytestmark = pytest.mark.only_browser("webkit")
GAP = 30  # style.css --widget-gap


def _card(name, position, order, height, width=0):
    return {"module": name, "position": position, "order": order, "width_percent": width, "height_percent": 0,
            "opacity_percent": 100, "html": f"<div style='height: {height}px'>{name}</div>"}


def _box(page, name):
    return page.evaluate(f"(() => {{ const r = document.querySelector('[data-module={name}]').getBoundingClientRect(); return {{top: r.top, bottom: r.bottom}}; }})()")


def test_a_full_width_card_keeps_the_bottom_edge_and_the_corner_goes_above_it(page):
    send = _mirror_page(page)
    send({**_card("hours", "bottom_left", 0, 150), "html": "<div style='height: 150px; width: 900px'>h</div>"})  # fills its column
    send(_card("news", "bottom_center", 0, 80, width=100))
    send(_card("skollov", "bottom_center", 1, 200))
    page.wait_for_timeout(800)  # the cards drawn, then a frame for bands.js
    news, hours, skollov = _box(page, "news"), _box(page, "hours"), _box(page, "skollov")
    assert news["bottom"] == pytest.approx(720 - 60, abs=1)
    assert hours["bottom"] <= news["top"] - GAP + 1 and skollov["bottom"] <= news["top"] - GAP + 1
    assert hours["bottom"] == pytest.approx(skollov["bottom"], abs=1)  # both start the row beyond it


def test_second_it_goes_beyond_the_first_card_of_every_column_and_back_when_narrow(page):
    send = _mirror_page(page)
    send(_card("hours", "bottom_left", 0, 250))
    send(_card("skollov", "bottom_center", 0, 100))
    send(_card("news", "bottom_center", 1, 80, width=100))
    send(_card("waste", "bottom_left", 1, 40))
    page.wait_for_timeout(800)
    news, hours, skollov = _box(page, "news"), _box(page, "hours"), _box(page, "skollov")
    assert hours["bottom"] == pytest.approx(660, abs=1) and skollov["bottom"] == pytest.approx(660, abs=1)
    assert news["bottom"] == pytest.approx(hours["top"] - GAP, abs=1)  # beyond the taller corner, not just Skollov
    assert _box(page, "waste")["bottom"] == pytest.approx(news["top"] - GAP, abs=1)  # second in its corner: beyond the news

    send(_card("news", "bottom_center", 1, 80, width=30))  # a third or less: no row of its own, no margins
    page.wait_for_timeout(800)
    assert _box(page, "news")["bottom"] == pytest.approx(_box(page, "skollov")["top"] - GAP, abs=1)
    assert page.evaluate("document.querySelector('[data-module=news]').style.marginBottom") == ""


def test_two_wide_cards_first_in_the_order_push_the_corners_up_too(page):
    """News, the candles, then three small ones: the corners are first in their columns, yet go above both."""
    send = _mirror_page(page)
    send(_card("news", "bottom_center", 0, 80, width=100))
    send(_card("candles", "bottom_center", 1, 60, width=100))
    for order, (name, position) in enumerate([("skollov", "bottom_center"), ("hours", "bottom_left"), ("ha", "bottom_right")], 2):
        send(_card(name, position, order, 100, width=30))
    page.wait_for_timeout(800)
    news, candles = _box(page, "news"), _box(page, "candles")
    assert candles["bottom"] == pytest.approx(news["top"] - GAP, abs=1)
    for name in ("skollov", "hours", "ha"):
        assert _box(page, name)["bottom"] == pytest.approx(candles["top"] - GAP, abs=1)


def test_a_card_a_little_over_a_third_that_reaches_no_other_column_moves_nothing(page):
    """The weather at 35 % in the top right lies over no card, so the clock and the
    calendar in the top left stay at the top."""
    send = _mirror_page(page)
    send(_card("clock", "top_left", 0, 100))
    send({**_card("weather", "top_right", 0, 350, width=35), "html": "<div style='height: 350px; width: 300px'>w</div>"})
    page.wait_for_timeout(800)
    assert _box(page, "clock")["top"] == pytest.approx(60, abs=1)
    assert page.evaluate("document.querySelector('[data-module=clock]').style.marginTop") == ""


def test_a_carousel_stays_in_the_middle_beside_a_full_width_card(page):
    """The news makes the bottom center as wide as the screen; the carousel there is still only as wide as its
    slides, so it stays in the middle and the corner keeps its place beside it."""
    send = _mirror_page(page)
    send(_card("hours", "bottom_left", 0, 150))
    send(_card("news", "bottom_center", 0, 80, width=100))
    send({**_card("skollov", "bottom_center", 1, 200), "carousel_group": "school", "carousel_interval": 15})
    page.wait_for_timeout(800)
    left, right = page.evaluate("(() => { const r = document.querySelector('[data-module=skollov]').getBoundingClientRect(); return [r.left, r.right]; })()")
    assert (left + right) / 2 == pytest.approx(1280 / 2, abs=1)
    assert _box(page, "hours")["bottom"] == pytest.approx(_box(page, "skollov")["bottom"], abs=1)


def test_a_carousel_sits_at_its_first_slides_place_whatever_order_the_messages_come(page):
    send = _mirror_page(page)
    slide = {"carousel_group": "school", "carousel_interval": 15}
    send(_card("last", "top_left", 3, 40))
    send({**_card("second", "top_left", 2, 40), **slide})  # the later slide comes first
    send({**_card("first", "top_left", 1, 40), **slide})
    send(_card("before", "top_left", 0, 40))
    page.wait_for_timeout(300)
    children = page.evaluate("[...document.getElementById('top_left').children].map(el => el.dataset.module || el.className)")
    assert children == ["before", "carousel-group-container", "last"]


def test_a_card_that_becomes_empty_takes_the_margins_it_caused_with_it(page):
    send = _mirror_page(page)
    send(_card("hours", "bottom_left", 0, 250))
    send(_card("news", "bottom_center", 1, 80, width=100))
    page.wait_for_timeout(800)
    assert _box(page, "news")["bottom"] == pytest.approx(_box(page, "hours")["top"] - GAP, abs=1)  # beyond the corner
    send({**_card("hours", "bottom_left", 0, 250), "html": ""})  # nothing to show: the card is hidden
    page.wait_for_timeout(800)
    assert _box(page, "news")["bottom"] == pytest.approx(660, abs=1)
    assert page.evaluate("document.querySelector('[data-module=news]').style.marginBottom") == ""
