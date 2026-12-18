# NADAIIN D20 BLE protocol (reverse-engineered)

Findings from hardware tests on one D20 (macOS, bleak), 2026-11-22. The print
sequence follows the protocol notes of the open-source
[fichero-printer](https://github.com/0xMH/fichero-printer) project (LuckPrinter
"AiYin" device class) and was verified on this printer by printing.
`d20print.py` implements everything marked verified.

## Device (verified)
- Advertises as `D20`, advertised service `AF30`. No pairing or bonding.
- GATT: `FF00` service. `FF01` is read-only and returns empty. `FF02` supports
  write, write-without-response and notify. MTU 512 on macOS.
- On macOS the device id is a per-machine UUID, so find the printer by name or
  by the `AF30` service, not by a stored address.
- Only one BLE connection at a time is assumed (close the phone app first).
  After a disconnect it can take several seconds to advertise again.

## Print sequence (verified, all written to FF02 without response)
Chunks of 128 bytes with 30 ms between them. Slower pacing (64 B / 120 ms)
produced worse prints.

| Step | Bytes | Meaning |
|---|---|---|
| 1 | `10 FF 10 00 nn` | Density 0/1/2. Effect is small: 0 is slightly lighter, 1 and 2 look alike. The doc says the printer answers "OK"; the D20 does not. |
| 2 | `10 FF 84 00` | Paper type: gap/label |
| 3 | 12 x `00` | Wake-up |
| 4 | `10 FF FE 01` | Enable printer |
| 5 | `1D 76 30 00 wb 00 hL hH` + data | Raster: `wb` = width in bytes (48 for 384 px), `hL hH` = rows, little-endian. Data is `wb * rows` bytes, 1 bit per pixel, MSB = leftmost, 1 = black. |
| 6 | `1D 0C` | Form feed |
| 7 | `10 FF FE 45` | Stop print |

Then wait for the notification `1C 0F 0C 0D` (see below) before disconnecting.

## Geometry (verified)
- Head width is 384 dots, about 48 mm (measured 48.4 mm with calipers on a
  printed 448 px image, which lost its right 64 px). 8 dots/mm (203 dpi) fits.
- Rows wider than 384 px are cut off on the right. 128 px and 96 px images
  print fine and appear roughly centered on the paper.
- Orientation is upright and not mirrored.
- Verified up to 600 rows (about 75 mm) in one print, complete and straight. Longer is untested.

## Notifications on FF02 (meaning NOT established)
- `01 01 02 B6 00`: sent on every subscribe. Did not change when a charger was
  plugged in. Meaning unknown.
- `01 06`: arrives repeatedly while raster data is sent (7 to 14 times per
  print, count varied with pacing). Meaning unknown.
- `1C 0F 0C 0D`: arrives about 1 to 2 s after the raster finishes. Probably
  "print finished", not proven.
- Info queries from the fichero doc (`10 FF 20 F0`, `10 FF 20 F1`,
  `10 FF 50 F1`, `10 FF 40`) got no useful reply on the D20.

## Print quality notes
- Text, thin lines and Floyd-Steinberg dithered gradients print well.
- Solid black blocks print dark and even.
- Stair-step test images with 6-row bands came out streaky at 448 px; cause not
  found (the head clipping at 384 px may play a part). A power limit on wide
  solid areas was tested and ruled out.

## Not tried
- The status query used by the YHK/C15 family printers, `1E 47 03` (answered there with text like `VOLT=7720mv`). Planned, not yet sent to a D20. Probe idea: subscribe to FF02, send it, log every notification, watch the paper for a stray character.
- Speed command `10 FF C0 nn`, other paper types (`10 FF 84 01/02`), battery or
  status queries, multi-label batches, the Lujiang enable/stop pair
  (`10 FF F1 03` / `10 FF F1 45`), very long prints. Do not send `10 FF 04`
  (factory reset in the fichero doc) or the firmware-update commands.
