#!/usr/bin/env python3
"""Print text or an image on a NADAIIN D20 sticker printer over BLE.

    d20print.py text "Hello" [--size 48] [--density 1]
    d20print.py image photo.png [--density 1]

Needs: pip install bleak pillow   (Pillow >= 10.1 for scalable default font)
Protocol notes: see PROTOCOL.md. Tested only on one D20, up to 600 rows per print.
"""
import argparse
import asyncio
import sys

from bleak import BleakClient, BleakScanner
from PIL import Image, ImageDraw, ImageFont, ImageOps

HEAD_PX = 384                      # printable width in dots (48 mm at 8 dots/mm)
SERVICE_UUID = "0000af30-0000-1000-8000-00805f9b34fb"   # advertised service
CHAR_UUID = "0000ff02-0000-1000-8000-00805f9b34fb"      # write + notify
DONE_NOTIFY = bytes.fromhex("1c0f0c0d")                 # seen when a print finishes
CHUNK = 128                        # bytes per write-without-response
CHUNK_DELAY = 0.03                 # seconds; slower pacing made prints worse
WARN_ROWS = 600                    # longer prints are untested


def render_text(text: str, size: int) -> Image.Image:
    """Render text, word-wrapped to the head width, as a grayscale image."""
    font = ImageFont.load_default(size=size)
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    lines = []
    for para in text.split("\n"):
        words, cur = para.split(" "), ""
        for w in words:
            trial = (cur + " " + w).strip()
            if probe.textlength(trial, font=font) <= HEAD_PX - 20 or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = w
        lines.append(cur)
    line_h = int(size * 1.25)
    img = Image.new("L", (HEAD_PX, line_h * len(lines) + 20), 255)
    d = ImageDraw.Draw(img)
    for i, line in enumerate(lines):
        d.text((10, 10 + i * line_h), line, font=font, fill=0)
    return img


def load_image(path: str) -> Image.Image:
    img = ImageOps.exif_transpose(Image.open(path)).convert("L")
    height = max(1, round(img.height * HEAD_PX / img.width))
    return img.resize((HEAD_PX, height), Image.LANCZOS)


def to_raster(img: Image.Image) -> tuple[bytes, int]:
    """Dither to 1 bit (Floyd-Steinberg) and pack rows MSB-first, 1 = black."""
    bw = img.convert("1")
    px, rows = bw.load(), bw.height
    width_bytes = HEAD_PX // 8
    data = bytearray()
    for y in range(rows):
        row = bytearray(width_bytes)
        for x in range(HEAD_PX):
            if px[x, y] == 0:
                row[x // 8] |= 0x80 >> (x % 8)
        data += row
    return bytes(data), rows


async def find_printer(timeout: float = 15.0, attempts: int = 3):
    # The printer is sometimes slow to advertise again after a disconnect.
    for _ in range(attempts):
        dev = await BleakScanner.find_device_by_filter(
            lambda d, adv: SERVICE_UUID in [u.lower() for u in adv.service_uuids]
            or (adv.local_name or d.name or "") == "D20",
            timeout=timeout,
        )
        if dev is not None:
            return dev
    sys.exit("D20 not found. Is it on, awake, and not connected to another app?")


async def print_raster(raster: bytes, rows: int, density: int) -> None:
    dev = await find_printer()
    done = asyncio.Event()

    def on_notify(_, data: bytearray) -> None:
        if bytes(data) == DONE_NOTIFY:
            done.set()

    async def send(c: BleakClient, data: bytes) -> None:
        for i in range(0, len(data), CHUNK):
            await c.write_gatt_char(CHAR_UUID, data[i:i + CHUNK], response=False)
            await asyncio.sleep(CHUNK_DELAY)

    header = bytes([0x1D, 0x76, 0x30, 0x00, HEAD_PX // 8, 0x00, rows & 0xFF, rows >> 8])
    steps = [
        bytes([0x10, 0xFF, 0x10, 0x00, density]),   # density 0-2 (effect is small)
        bytes.fromhex("10FF8400"),                  # paper type: gap/label
        bytes(12),                                  # wake-up
        bytes.fromhex("10FFFE01"),                  # enable printer
        header + raster,                            # GS v 0 raster image
        bytes.fromhex("1D0C"),                      # form feed
        bytes.fromhex("10FFFE45"),                  # stop print
    ]
    async with BleakClient(dev, timeout=20) as client:
        await client.start_notify(CHAR_UUID, on_notify)
        await asyncio.sleep(1)                      # status frame 01 01 02 B6 00 arrives here
        for step in steps:
            await send(client, step)
            await asyncio.sleep(0.5)
        try:
            await asyncio.wait_for(done.wait(), 30)
        except asyncio.TimeoutError:
            print("warning: no completion notification within 30 s", file=sys.stderr)
        await asyncio.sleep(1)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="mode", required=True)
    t = sub.add_parser("text")
    t.add_argument("text")
    t.add_argument("--size", type=int, default=48)
    i = sub.add_parser("image")
    i.add_argument("path")
    for p in (t, i):
        p.add_argument("--density", type=int, choices=(0, 1, 2), default=1)
        p.add_argument("--save-preview", metavar="PNG", help="also write the dithered 1-bit image here")
    args = ap.parse_args()

    img = render_text(args.text, args.size) if args.mode == "text" else load_image(args.path)
    raster, rows = to_raster(img)
    if args.save_preview:
        img.convert("1").save(args.save_preview)
    if rows > WARN_ROWS:
        print(f"warning: {rows} rows; prints over {WARN_ROWS} rows are untested", file=sys.stderr)
    print(f"printing {HEAD_PX}x{rows} px, density {args.density}")
    asyncio.run(print_raster(raster, rows, args.density))


if __name__ == "__main__":
    main()
