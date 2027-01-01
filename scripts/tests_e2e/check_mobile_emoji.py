"""Exercise the packaged Android font alone: no system fallback or font stack."""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Protocol, cast

import uharfbuzz
from PIL import Image, ImageDraw, ImageFont

from scripts.font_ops.fonttools import load_font
from scripts.mobile_emoji import FAMILY, emoji_sequences

logger = logging.getLogger(__name__)


# uharfbuzz exports its Cython extension via import *, without Python stubs.
class _GlyphInfo(Protocol):
    codepoint: int


class _Position(Protocol):
    x_advance: int


class _Buffer(Protocol):
    glyph_infos: list[_GlyphInfo]
    glyph_positions: list[_Position]

    def add_str(self, text: str) -> None: ...
    def guess_segment_properties(self) -> None: ...


class _HarfBuzz(Protocol):
    def Face(self, data: bytes) -> object: ...
    def Font(self, face: object) -> object: ...
    def Buffer(self) -> _Buffer: ...
    def shape(self, font: object, buffer: _Buffer) -> None: ...


hb = cast("_HarfBuzz", uharfbuzz)


def shape(font: object, text: str) -> list[tuple[int, int]]:
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(font, buf)
    return [
        (info.codepoint, pos.x_advance)
        for info, pos in zip(buf.glyph_infos, buf.glyph_positions, strict=True)
    ]


def check(font_path: Path, data: Path) -> None:
    hb_font = hb.Font(hb.Face(font_path.read_bytes()))
    with load_font(font_path) as font:
        assert not {"fvar", "gvar", "avar", "HVAR"}.intersection(font.keys())
        assert font.table("OS/2").usWeightClass == 600
        assert font.table("head").macStyle & 3 == 0
        assert font.table("OS/2").fsSelection & 0x61 == 0x40
        assert font["name"].getDebugName(1) == f"{FAMILY} SemiBold"
        assert font["name"].getDebugName(2) == "Regular"
        assert font["name"].getDebugName(6) == font_path.stem
        assert font["name"].getDebugName(16) == FAMILY
        assert font["name"].getDebugName(17) == "SemiBold"
        glyph_bounds = []
        glyf = font.table("glyf")
        for name in font.getGlyphOrder():
            glyph = glyf[name]
            if glyph.numberOfContours:
                glyph.recalcBounds(glyf)
                glyph_bounds.append((glyph.yMin, glyph.yMax))
        assert glyph_bounds
        min_y = min(y_min for y_min, _ in glyph_bounds)
        max_y = max(y_max for _, y_max in glyph_bounds)
        head = font.table("head")
        hhea = font.table("hhea")
        os2 = font.table("OS/2")
        assert head.yMin <= min_y and head.yMax >= max_y, (min_y, max_y)
        assert hhea.descent <= min_y and hhea.ascent >= max_y, (
            hhea.descent,
            hhea.ascent,
            min_y,
            max_y,
        )
        assert os2.sTypoDescender <= min_y and os2.sTypoAscender >= max_y, (
            os2.sTypoDescender,
            os2.sTypoAscender,
            min_y,
            max_y,
        )
        assert os2.usWinDescent >= -min_y and os2.usWinAscent >= max_y, (
            os2.usWinDescent,
            os2.usWinAscent,
            min_y,
            max_y,
        )
        colors = {font.getGlyphID(g) for g in font["COLR"].ColorLayers}
        assert colors and "CPAL" in font
        for char in "A#*0123456789中文\uf120":
            ((gid, width),) = shape(hb_font, char)
            assert gid and gid not in colors, char
            if char.isascii():
                assert width == 600, (char, width)
            if char in "中文":
                assert width == 1000, (char, width)
        assert shape(hb_font, "\u2764\ufe0e")[0][0] not in colors
        for sample in ["😀", "❤️", "👍🏽", "👩‍💻", "🇨🇳", "1️⃣", "👨‍👩‍👧‍👦"]:
            ((gid, width),) = shape(hb_font, sample)
            assert gid in colors and width == 1200, (sample, gid, width)
            assert font["glyf"][font.getGlyphName(gid)].numberOfContours
        logger.info(
            "Glyphs: %d; color bases: %d", len(font.getGlyphOrder()), len(colors)
        )
    sequences = emoji_sequences(data)
    missing = []
    for seq in sequences:
        text = "".join(map(chr, seq))
        result = shape(hb_font, text)
        if len(result) != 1 or result[0][0] not in colors or result[0][1] != 1200:
            missing.append((text, result))
    logger.info(
        "Fully qualified emoji: %d/%d", len(sequences) - len(missing), len(sequences)
    )
    assert len(sequences) > 3900 and not missing, missing[:20]


def preview(path: Path) -> None:
    font = ImageFont.truetype(str(path), 60)
    image = Image.new("RGB", (900, 280), "white")
    draw = ImageDraw.Draw(image)
    for index, text in enumerate(
        (
            "Maple 600   中文测试  123",
            "😀  ❤️  👍🏽  👩‍💻  🇨🇳  1️⃣  🥰",
            "家人 👨‍👩‍👧‍👦   音乐 🎵   火箭 🚀",
        )
    ):
        draw.text((30, 8 + index * 88), text, "#202124", font=font, embedded_color=True)
    # Check the pixels of the smiley, not just the presence of a COLR table.
    area = image.crop((30, 96, 103, 182))
    assert any(
        isinstance(rgb, tuple) and max(rgb) - min(rgb) > 70
        for rgb in area.get_flattened_data()
    )
    image.save(path.with_name("preview.png"))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    output = Path(sys.argv[1])
    check(output, Path(sys.argv[2]))
    preview(output)
