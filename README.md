# d20-ble-printer

Print text or images on a **NADAIIN D20** battery-powered sticker/label printer over Bluetooth Low Energy, from Python. No phone app needed.

Unofficial and not affiliated with the maker. Tested on one D20 with macOS only (up to 600 rows per print).

## Install

```
pip install -r requirements.txt
```

Needs Python 3.9+, [bleak](https://github.com/hbldh/bleak) and Pillow 10.1 or newer.

## Use

Turn the printer on and close the phone app first (the printer accepts one BLE connection at a time).

```
python3 d20print.py text "Hello" --size 48 --density 1
python3 d20print.py image photo.png
python3 d20print.py text "Test" --save-preview preview.png --no-print
```

- Print width is 384 dots (about 48 mm). Images are scaled to fit.
- `--density` is 0, 1 or 2 (the effect is small).
- `--save-preview` writes the dithered 1-bit image so you can check it first.
- `--no-print` renders (and saves the preview) without touching Bluetooth, so you can design a slip with no printer.
- The printer is found by its name `D20` or its `AF30` service, so no address is needed.

## Slip markup (`--markup`)

With `--markup`, each line of the text is one item. Use `$'...'` in the shell so `\n` becomes a real newline.

| Line | Result |
|---|---|
| `# text` | centered, bold title (1.4 x the font size) |
| `^ text` | centered body text |
| anything else | left-aligned body text |
| `---` / `[thick]` | rule, 2 px / 4 px |
| `[ornament]` | rule with a diamond in the middle |
| `[stars]` | row of five stars |
| empty line / `[gap]` | small / larger gap |
| `[border]` | anywhere: double frame around the slip |
| `[box]` | anywhere: single frame (`[border]` wins if both are present) |

```
python3 d20print.py text --markup --size 34 $'[border]\n[stars]\n# WINNER\n^ December 2026\n[ornament]\n# Sam\n[stars]'
```

The markup syntax comes from [C15-Compliment-Printer](https://github.com/jackmachiela/C15-Compliment-Printer) by jackmachiela (MIT), a similar project for a different printer; this is an independent re-implementation in Pillow.

## Status: what is tested and what is not

**Verified on a real D20 (macOS, bleak, one unit):** plain text and image printing, the 384-dot width, density 0 to 2, completion notice, one 600-row print.

**Verified without a printer:** the renderer, including the markup (`python -m pytest`, 10 tests, only Pillow needed).

**Not tested on paper:** the slip markup. The frames, stars, ornament and rules are checked in software only. Thin lines, the frame near the paper edge, and the stars at small sizes may print faintly or get clipped by the head, so print one test slip first.

**Not tested at all:**
- Any D20 other than the one tested, other firmware versions, and any OS other than macOS (Linux and Windows are untested).
- Prints longer than 600 rows (about 75 mm). The standalone script only warns; it does not stop you.
- Paper out, cover open and battery level: the D20 does not answer the queries tried (see PROTOCOL.md), so the script cannot tell. A print with no paper reports success.
- Non-Latin text: it uses Pillow's built-in font, so Polish letters and similar have not been checked on paper.
- The C15's battery query (`1E 47 03`) has **not** been tried on the D20 yet.

## Tests

```
pip install pytest pillow
python -m pytest
```

## Protocol

The reverse-engineered BLE protocol, with what was verified and what is still unknown, is in [PROTOCOL.md](PROTOCOL.md).

## License

MIT
