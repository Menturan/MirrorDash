# SPDX-License-Identifier: AGPL-3.0-only
"""The bundled Inter: a plain file for every weight. A variable font piles up in the mirror's memory each
time the screen goes off and on (MEASUREMENTS.md, "The screen's engine")."""
import re
import struct
from pathlib import Path

FONTS = Path(__file__).resolve().parent.parent / "mirrordash_core" / "static" / "fonts"
FVAR = 47  # the variation table's number among WOFF2's known tags


def _tables(woff2: bytes) -> set[int]:
    """The numbers of the known tables in a WOFF2 file's directory (63: a tag spelled out)."""
    at, found = 48, set()

    def size() -> None:  # a UIntBase128: the bytes with the high bit set, then one without
        nonlocal at
        while woff2[at] & 0x80:
            at += 1
        at += 1

    for _ in range(struct.unpack(">H", woff2[12:14])[0]):
        flags = woff2[at]
        at += 1
        tag, version = flags & 0x3F, flags >> 6
        found.add(tag)
        if tag == 63:
            at += 4
        size()
        if version != 3 if tag in (10, 11) else version != 0:  # glyf and loca: 3 is "as it is"
            size()
    return found


def test_every_weight_is_a_plain_file_that_exists():
    faces = re.findall(r"font-weight: ([^;]+);.*?url\('/static/fonts/([^']+)'\)", (FONTS / "inter.css").read_text())
    assert [weight for weight, _ in faces] == ["100", "200", "300", "400", "500", "600", "700"]
    assert {name for _, name in faces} == {path.name for path in FONTS.glob("*.woff2")}
    for _, name in faces:
        tables = _tables((FONTS / name).read_bytes())
        assert {1, 10} <= tables, f"{name}: head and glyf not found, the directory was misread"
        assert FVAR not in tables, f"{name} is a variable font"
