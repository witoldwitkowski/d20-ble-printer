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
python3 d20print.py text "Test" --save-preview preview.png
```

- Print width is 384 dots (about 48 mm). Images are scaled to fit.
- `--density` is 0, 1 or 2 (the effect is small).
- `--save-preview` writes the dithered 1-bit image so you can check it first.
- The printer is found by its name `D20` or its `AF30` service, so no address is needed.

## Protocol

The reverse-engineered BLE protocol, with what was verified and what is still unknown, is in [PROTOCOL.md](PROTOCOL.md).

## License

MIT
