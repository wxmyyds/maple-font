# Maple NF CN Emoji SemiBold for Android

Install only `Maple-NF-CN-Emoji-SemiBold.ttf`. It contains the upright static 600
face with Maple's original Latin width, narrow Chinese spacing, Nerd Font
icons and embedded COLR v0 / CPAL color emoji. There is no second font to
install. Color depends on the app's renderer; the emoji bases also carry
monochrome outlines. An app can still choose to replace emoji itself.

## Building

The `Android Emoji SemiBold` workflow runs on pushes to `mobile/android-emoji-600`.
The branch builds static NF and CJK fonts without `--least-styles` because that
option excludes SemiBold. Only the native upright `SemiBold` face is processed,
checked and packaged. Download the `Maple-NF-CN-Emoji-SemiBold` artifact from
a successful run. It includes a preview
rendered from this TTF without relying on system fallback fonts.

The workflow pins all external inputs by SHA-256. It checks Unicode 17's
fully qualified emoji sequences with HarfBuzz, then checks the rendered
color pixels with Pillow. The workflow does not publish a release or change
the default branch.

## Credits and changes

- [Maple Mono](https://github.com/subframe7536/maple-font), copyright 2022
  The Maple Mono Project Authors. See `OFL.txt` for the SIL Open Font License.
- [Twemoji v17.0.3](https://github.com/jdecked/twemoji/tree/v17.0.3) artwork
  by Twitter, Inc. and other contributors, licensed under
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The source is the
  [poppingmoon build of Mozilla twemoji-colr](https://github.com/poppingmoon/twemoji-colr/tree/556bfbaa231f184618357c5c29c803d2a5a87c98).
  The outlines and color layers were scaled, centered and merged into Maple;
  the character mappings and ligatures were adapted for combined text and
  emoji use. See `Twemoji-LICENSE.md` and `CC-BY-4.0.txt`.
- Emoji sequence data: [Unicode Emoji 17.0](https://www.unicode.org/Public/17.0.0/emoji/emoji-test.txt),
  copyright Unicode, Inc., [Unicode License](https://www.unicode.org/license.txt).
