"""Add Twemoji's COLR v0 layers and sequence shaping to static Maple NF CN SemiBold."""

from __future__ import annotations

import argparse
from itertools import pairwise, product
from pathlib import Path
from typing import TYPE_CHECKING

from fontTools.colorLib.builder import buildCOLR
from fontTools.otlLib.builder import buildLigatureSubstSubtable
from fontTools.ttLib.tables._c_m_a_p import CmapSubtable

from scripts.font_ops.fonttools import load_font, save_font_atomic
from scripts.font_ops.names import del_font_name, set_font_name
from scripts.font_ops.variable import get_unicode_cmap
from scripts.pipeline.format.cjk.variable import _merge_gsub_table

if TYPE_CHECKING:
    from scripts.font_ops.fonttools import TTFont

VS_TEXT = 0xFE0E
VS_EMOJI = 0xFE0F
FAMILY = "Maple NF CN Emoji"
POSTSCRIPT = "Maple-NF-CN-Emoji-SemiBold"
VERTICAL_METRIC_PADDING = 1


def _cover_vertical_metrics(font: TTFont) -> None:
    """Keep line metrics large enough for every outline in the merged font."""
    glyf = font.table("glyf")
    bounds = []
    for name in font.getGlyphOrder():
        glyph = glyf[name]
        if glyph.numberOfContours:
            glyph.recalcBounds(glyf)
            bounds.append((glyph.yMin, glyph.yMax))
    if not bounds:
        raise ValueError("Font has no non-empty glyphs")

    min_y = min(y_min for y_min, _ in bounds)
    max_y = max(y_max for _, y_max in bounds)
    head = font.table("head")
    head.yMin = min(head.yMin, min_y)
    head.yMax = max(head.yMax, max_y)

    hhea = font.table("hhea")
    os2 = font.table("OS/2")
    ascender = max(
        max_y + VERTICAL_METRIC_PADDING,
        hhea.ascent,
        os2.sTypoAscender,
        os2.usWinAscent,
    )
    descender = min(
        min_y - VERTICAL_METRIC_PADDING,
        hhea.descent,
        os2.sTypoDescender,
        -os2.usWinDescent,
    )
    if not -32768 <= descender < ascender <= 32767:
        raise ValueError(
            f"Merged glyph bounds exceed vertical metric limits: {min_y}..{max_y}"
        )
    win_descent = max(os2.usWinDescent, -descender)
    if win_descent > 65535:
        raise ValueError(f"Merged glyph descent exceeds Windows metric limits: {min_y}")
    hhea.ascent = os2.sTypoAscender = ascender
    hhea.descent = os2.sTypoDescender = descender
    os2.usWinAscent = ascender
    os2.usWinDescent = win_descent


def emoji_sequences(path: Path) -> list[tuple[int, ...]]:
    """Read the official fully qualified strings from Unicode emoji-test.txt."""
    result = []
    for line in path.read_text(encoding="utf-8").splitlines():
        codes, _, status = line.partition("#")[0].partition(";")
        if status.strip() == "fully-qualified":
            result.append(tuple(int(code, 16) for code in codes.split()))
    return result


def _copy_colors(font: TTFont, emoji: TTFont) -> dict[str, str]:
    # This pinned font has simple outlines for both the layers and the bases.
    # Keep the bases so a renderer ignoring COLR still has an outline to draw.
    order = font.getGlyphOrder()
    names = {name: f"tw{i}" for i, name in enumerate(emoji.getGlyphOrder()) if i >= 3}
    if len(order) + len(names) > 65535 or set(order).intersection(names.values()):
        raise ValueError("Emoji glyph order exceeds TrueType limits or collides")
    upem = font.table("head").unitsPerEm
    scale = upem / emoji.table("head").unitsPerEm
    cell = font.table("hmtx")[get_unicode_cmap(font)[ord("0")]][0]
    advance = 2 * cell
    layers = emoji["COLR"].ColorLayers
    glyf = font.table("glyf")
    metrics = font.table("hmtx")
    for old, new in names.items():
        glyph = emoji["glyf"][old]
        if glyph.isComposite():
            raise ValueError(f"Unexpected composite Twemoji glyph: {old}")
        glyph.removeHinting()
        # Joiners, tags and the combining keycap must not add a cell of their own.
        width = advance if glyph.numberOfContours else 0
        bearing = 0
        if glyph.numberOfContours:
            glyph.coordinates.scale((scale, scale))
            glyph.coordinates.translate(((advance - upem) / 2, 0))
            glyph.coordinates.toInt()
            glyph.recalcBounds(emoji["glyf"])
            bearing = glyph.xMin
        glyf.glyphs[new] = glyph
        metrics[new] = (width, bearing)
    font.setGlyphOrder([*order, *names.values()])
    font["CPAL"] = emoji["CPAL"]
    font["COLR"] = buildCOLR(
        {
            names[base]: [(names[layer.name], layer.colorID) for layer in records]
            for base, records in layers.items()
        },
        version=0,
    )
    return names


def _map_characters(
    font: TTFont,
    emoji: TTFont,
    names: dict[str, str],
    sequences: list[tuple[int, ...]],
) -> dict[str, tuple[str, ...]]:
    # Keep text symbols and ASCII keycap bases in Maple. VS16 selects the
    # color glyph, and VS15 selects Maple's original glyph where available.
    defaults = {seq[0] for seq in sequences if len(seq) == 1}
    variants = {a for seq in sequences for a, b in pairwise(seq) if b == VS_EMOJI}
    original = get_unicode_cmap(font)
    mapping = {}
    options = {}
    uvs = CmapSubtable.newSubtable(14)
    uvs.platformID, uvs.platEncID, uvs.language = 0, 5, 0xFF
    uvs.cmap = {}
    uvs.uvsDict = {VS_EMOJI: [], VS_TEXT: []}
    for cp, old in sorted(get_unicode_cmap(emoji).items()):
        if cp == VS_EMOJI:
            continue
        color = names[old]
        text = original.get(cp, color)
        default = color if cp in defaults else text
        mapping[cp] = default
        options[old] = (default,)
        if cp in variants:
            selected = color if old in emoji["COLR"].ColorLayers else default
            uvs.uvsDict[VS_EMOJI].append(
                (cp, selected if selected != default else None)
            )
            if selected != default:
                options[old] = (default, selected)
        if text != color and old in emoji["COLR"].ColorLayers:
            uvs.uvsDict[VS_TEXT].append((cp, text if text != default else None))
    for table in font["cmap"].tables:
        if table.format == 14:
            raise ValueError("Unexpected variation selector table in Maple input")
        if table.isUnicode() and table.format in (4, 12):
            table.cmap.update(
                (cp, name)
                for cp, name in mapping.items()
                if cp < 65536 or table.format == 12
            )
    font["cmap"].tables.append(uvs)
    return options


def _merge_sequences(
    font: TTFont,
    emoji: TTFont,
    names: dict[str, str],
    options: dict[str, tuple[str, ...]],
) -> None:
    # A format 14 cmap consumes VS16 before GSUB. Match both presentations
    # of shared symbols inside sequences, without changing plain text digits.
    (lookup,) = emoji["GSUB"].table.LookupList.Lookup
    (subtable,) = lookup.SubTable
    selector = get_unicode_cmap(emoji)[VS_EMOJI]
    ligatures = {}
    for first, records in subtable.ligatures.items():
        for record in records:
            parts = [first, *record.Component]
            choices = [options[g] for g in parts if g != selector]
            for key in product(*choices):
                ligatures[key] = names[record.LigGlyph]
    lookup.SubTable = [buildLigatureSubstSubtable(ligatures)]
    _merge_gsub_table(font, emoji)


def build(base: Path, donor: Path, data: Path, output: Path) -> None:
    with load_font(base) as font, load_font(donor) as emoji:
        if (
            "fvar" in font
            or font.table("OS/2").usWeightClass != 600
            or font.table("head").macStyle & 3
        ):
            raise ValueError("Expected static upright SemiBold (600)")
        names = _copy_colors(font, emoji)
        options = _map_characters(font, emoji, names, emoji_sequences(data))
        _merge_sequences(font, emoji, names, options)
        _cover_vertical_metrics(font)
        for name_id, value in {
            # Legacy style linking treats SemiBold as a separate regular face.
            1: f"{FAMILY} SemiBold",
            2: "Regular",
            3: f"{font.table('head').fontRevision:.3f};{POSTSCRIPT}",
            4: f"{FAMILY} SemiBold",
            6: POSTSCRIPT,
            10: "Twemoji by Twitter and contributors (CC BY 4.0), scaled and merged. https://creativecommons.org/licenses/by/4.0/",
            16: FAMILY,
            17: "SemiBold",
        }.items():
            del_font_name(font, name_id)
            set_font_name(font, value, name_id)
        font.table("OS/2").recalcUnicodeRanges(font)
        save_font_atomic(font, output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("donor", type=Path)
    parser.add_argument("data", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    build(args.base, args.donor, args.data, args.output)
