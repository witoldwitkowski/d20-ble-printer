"""Rendering tests. No printer and no Bluetooth needed (bleak is imported lazily).

Run:  pip install pytest pillow && python -m pytest
"""
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import d20print as d  # noqa: E402

CERT = "[border]\n[stars]\n# WINNER\n^ December 2026\n[ornament]\n# Sam\n^ 14 / 20 correct\n[stars]"


def dark_cols(img):
    return [x for x in range(img.width) if min(img.getpixel((x, y)) for y in range(img.height)) < 128]


def test_plain_text_is_not_interpreted():
    plain = d.render_text("# Hello\n---", 40)
    assert plain.tobytes() == d.render_text("# Hello\n---", 40, False).tobytes()
    assert plain.tobytes() != d.render_text("# Hello\n---", 40, True).tobytes()


def test_certificate_is_head_width_with_ink():
    img = d.render_text(CERT, 36, markup=True)
    raster, rows = d.to_raster(img)
    assert img.width == d.HEAD_PX and rows == img.height and any(raster)


def test_title_is_centered_and_bigger_than_body():
    t, b = d.render_text("# Hi", 30, True), d.render_text("^ Hi", 30, True)
    assert t.height > b.height
    cols = dark_cols(t)
    assert abs((cols[0] + cols[-1]) / 2 - d.HEAD_PX / 2) < 15


@pytest.mark.parametrize("line,thick", [("---", 2), ("[thick]", 4)])
def test_rule_thickness(line, thick):
    img = d.render_text(f"Hi\n{line}\nHi", 30, True)
    full = [y for y in range(img.height) if all(img.getpixel((x, y)) < 128 for x in range(20, d.HEAD_PX - 20))]
    assert len(full) == thick


def test_stars_are_five_blobs():
    img = d.render_text("x\n[stars]\nx", 30, True)
    ys = [y for y in range(img.height)
          if sum(img.getpixel((x, y)) < 128 for x in range(img.width)) > 40 and img.getpixel((10, y)) == 255]
    y = ys[len(ys) // 2]
    runs, prev = 0, False
    for x in range(img.width):
        cur = img.getpixel((x, y)) < 128
        runs += cur and not prev
        prev = cur
    assert runs == 5


def test_frame_tokens_work_anywhere_and_border_wins():
    assert d.render_text("[box]\n# Hi", 30, True).tobytes() == d.render_text("# Hi\n[box]", 30, True).tobytes()
    assert d.render_text("[box]\n[border]\n# Hi", 30, True).tobytes() == d.render_text("[border]\n# Hi", 30, True).tobytes()


def test_long_word_is_broken_not_clipped():
    img = d.render_text("# " + "W" * 40, 40, True)
    right = img.crop((d.HEAD_PX - 8, 0, d.HEAD_PX, img.height))
    assert right.getextrema()[0] == 255


def test_only_frame_tokens_is_refused():
    with pytest.raises(SystemExit):
        d.render_text("[border]", 40, True)


def test_raster_packing_msb_first_black_is_one():
    from PIL import Image
    img = Image.new("L", (d.HEAD_PX, 1), 255)
    img.putpixel((0, 0), 0)
    raster, rows = d.to_raster(img)
    assert rows == 1 and raster[0] == 0x80 and not any(raster[1:])
