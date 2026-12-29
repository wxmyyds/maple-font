"""Exercise the packaged Android font alone: no system fallback or font stack."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import uharfbuzz as hb
from PIL import Image, ImageDraw, ImageFont

from scripts.font_ops.fonttools import load_font
from scripts.mobile_emoji import FAMILY, emoji_sequences


def shape(font: hb.Font, text: str) -> list[tuple[int, int]]:
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(font, buf)
    return [
        (info.codepoint, pos.x_advance)
        for info, pos in zip(buf.glyph_infos, buf.glyph_positions, strict=True)
    ]


def check(font_path: Path, data: Path) -> None:
    hb_font = hb.Font(hb.Face(hb.Blob.from_file_path(str(font_path))))
    with load_font(font_path) as font:
        assert not {"fvar", "gvar", "avar", "HVAR"}.intersection(font.keys())
        assert font.table("OS/2").usWeightClass == 700
        assert font.table("head").macStyle & 3 == 1
        assert font["name"].getDebugName(1) == FAMILY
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
        logging.info(
            "Glyphs: %d; color bases: %d", len(font.getGlyphOrder()), len(colors)
        )
    sequences = emoji_sequences(data)
    missing = []
    for seq in sequences:
        text = "".join(map(chr, seq))
        result = shape(hb_font, text)
        if len(result) != 1 or result[0][0] not in colors or result[0][1] != 1200:
            missing.append((text, result))
    logging.info(
        "Fully qualified emoji: %d/%d", len(sequences) - len(missing), len(sequences)
    )
    assert len(sequences) > 3900 and not missing, missing[:20]


def preview(path: Path) -> None:
    font = ImageFont.truetype(str(path), 60)
    image = Image.new("RGB", (900, 280), "white")
    draw = ImageDraw.Draw(image)
    for index, text in enumerate(
        (
            "Maple 700   中文测试  123",
            "😀  ❤️  👍🏽  👩‍💻  🇨🇳  1️⃣  🥰",
            "家人 👨‍👩‍👧‍👦   音乐 🎵   火箭 🚀",
        )
    ):
        draw.text((30, 8 + index * 88), text, "#202124", font=font, embedded_color=True)
    # Check the pixels of the smiley, not just the presence of a COLR table.
    area = image.crop((30, 96, 103, 182))
    assert any(max(rgb) - min(rgb) > 70 for rgb in area.get_flattened_data())
    image.save(path.with_name("preview.png"))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    output = Path(sys.argv[1])
    check(output, Path(sys.argv[2]))
    preview(output)
