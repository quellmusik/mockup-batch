"""Render an offline batch of product ads from a CSV."""
import argparse
import csv
import re
import sys
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageColor, ImageDraw, ImageFont, ImageOps, ImageStat

WIDTH = 1080
HEIGHTS = (1080, 1350, 1920)
FONT = Path(__file__).resolve().parent / "assets" / "Inter.ttf"


@lru_cache(maxsize=128)
def font(size, weight=740):
    face = ImageFont.truetype(str(FONT), size)
    face.set_variation_by_axes([32, weight])
    return face


def read_rows(path):
    rows = []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        fields = reader.fieldnames or []
        if len(set(fields)) != len(fields) or not {"headline", "cta"} <= set(fields):
            raise ValueError("CSV needs unique headers including headline and cta")
        for record in reader:
            headline = (record["headline"] or "").strip()
            cta = (record["cta"] or "").strip()
            color = (record.get("bg_color") or "").strip()
            if None in record or not headline or not cta:
                raise ValueError(f"CSV line {reader.line_num}: check field count, headline and CTA")
            if color and not re.fullmatch(r"#?(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})", color):
                raise ValueError(f"CSV line {reader.line_num}: invalid hex color {color!r}")
            rgb = ImageColor.getrgb("#" + color.lstrip("#")) if color else None
            rows.append((headline, cta, rgb))
    if not rows:
        raise ValueError("CSV contains no data rows")
    return rows


def load_image(path, formats):
    with Image.open(path, formats=formats) as image:
        return ImageOps.exif_transpose(image).convert("RGBA")


def gradient(photo, height):
    sample = photo.resize((64, 64), Image.Resampling.BOX)
    mean = ImageStat.Stat(sample.convert("RGB"), sample.getchannel("A")).mean
    start = tuple(round(246 * .82 + c * .18) for c in mean)
    end = tuple(round(239 * .58 + c * .42) for c in mean)
    ramp = Image.linear_gradient("L").resize((1, height))
    return ImageOps.colorize(ramp, start, end).resize((WIDTH, height))


def ink(rgb):
    channels = [v / 255 for v in rgb]
    linear = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in channels]
    luminance = sum(v * w for v, w in zip(linear, (.2126, .7152, .0722)))
    return "#101114" if luminance > .20 else "#ffffff"


def wrapped(text, face, width):
    def fits(line):
        left, _, right, _ = face.getbbox(line)
        return right - left <= width

    lines = []
    for paragraph in text.splitlines():
        line = ""
        for word in paragraph.split():
            candidate = f"{line} {word}" if line else word
            if fits(candidate):
                line = candidate
                continue
            if line:
                lines.append(line)
            line = word
            if not fits(word):
                line = ""
                for char in word:
                    if not fits(line + char) and line:
                        lines.append(line)
                        line = ""
                    line += char
        lines.append(line)
    return lines


def fit(text, width, height, maximum, weight):
    # Each measured box is also used when drawing, including glyph bearings.
    low, high, best = 12, maximum, None
    while low <= high:
        size = (low + high) // 2
        face = font(size, weight)
        lines = wrapped(text, face, width)
        boxes = [face.getbbox(line) for line in lines]
        ascent, descent = face.getmetrics()
        step = max(ascent + descent, max(b[3] for b in boxes) - min(b[1] for b in boxes))
        top = min(i * step + b[1] for i, b in enumerate(boxes))
        bottom = max(i * step + b[3] for i, b in enumerate(boxes))
        widest = max(b[2] - b[0] for b in boxes)
        if widest <= width and bottom - top <= height:
            best = face, lines, boxes, step, top, bottom, widest
            low = size + 1
        else:
            high = size - 1
    if best is None:
        raise ValueError("copy exceeds available space even at 12 px; shorten this field")
    return best


def draw_copy(draw, layout, center_y, color):
    face, lines, boxes, step, top, bottom, _ = layout
    origin_y = center_y - (top + bottom) // 2
    for i, (line, box) in enumerate(zip(lines, boxes)):
        x = (WIDTH - (box[2] - box[0])) // 2 - box[0]
        draw.text((x, origin_y + i * step), line, font=face, fill=color)


def place(canvas, picture, bounds, corner=False):
    x, y, right, bottom = bounds
    fitted = ImageOps.contain(picture, (right - x, bottom - y), Image.Resampling.LANCZOS)
    if not corner:
        x += (right - x - fitted.width) // 2
        y += (bottom - y - fitted.height) // 2
    canvas.paste(fitted, (x, y), fitted)


def render(photo, logo, row, height):
    headline, cta, color = row
    canvas = Image.new("RGB", (WIDTH, height), color) if color else gradient(photo, height)
    draw = ImageDraw.Draw(canvas)
    edge = 250 if height == 1920 else 58
    if logo:
        place(canvas, logo, (64, edge, 236, edge + 58), corner=True)
    title_y = edge + (86 if logo else 12)
    title_h = int((height - 2 * edge) * .24)
    title = fit(headline, WIDTH - 144, title_h, 94, 760)
    draw_copy(draw, title, title_y + title_h // 2, ink(canvas.getpixel((0, title_y))))

    action = fit(cta, WIDTH - 248, 84, 40, 680)
    pill_w = max(220, action[-1] + 100)
    pill_h = max(88, action[5] - action[4] + 38)
    bottom = height - edge
    pill_y = bottom - pill_h
    pill_color = ink(canvas.getpixel((0, pill_y)))
    left = (WIDTH - pill_w) // 2
    draw.rounded_rectangle((left, pill_y, left + pill_w - 1, bottom - 1),
                           radius=pill_h // 2, fill=pill_color)
    draw_copy(draw, action, (pill_y + bottom) // 2, ink(ImageColor.getrgb(pill_color)))
    place(canvas, photo, (72, title_y + title_h + 28, WIDTH - 72, pill_y - 38))
    return canvas


def build(args):
    rows = read_rows(args.csv)
    photo = load_image(args.image, ("PNG", "JPEG"))
    logo = load_image(args.logo, ("PNG",)) if args.logo else None
    args.out.mkdir(parents=True, exist_ok=True)
    names = {f"{i}_1080x{h}.png" for i in range(1, len(rows) + 1) for h in HEIGHTS}
    stale = [p for p in args.out.iterdir() if re.fullmatch(r"\d+_1080x(?:1080|1350|1920)\.png", p.name)
             and p.name not in names]
    if stale:
        raise ValueError("output contains ads from a larger batch; choose a fresh --out directory")
    sheet = Image.new("RGB", (3 * 220, len(rows) * 310), "#e3e4e6")
    pen = ImageDraw.Draw(sheet)
    with TemporaryDirectory(dir=args.out) as temp:
        stage = Path(temp)
        for i, row in enumerate(rows, 1):
            for col, h in enumerate(HEIGHTS):
                try:
                    ad = render(photo, logo, row, h)
                except ValueError as exc:
                    raise ValueError(f"row {i}, 1080x{h}: {exc}") from exc
                ad.save(stage / f"{i}_1080x{h}.png")
                ad.thumbnail((196, 264), Image.Resampling.LANCZOS)
                cx, y = col * 220 + 110, (i - 1) * 310
                sheet.paste(ad, (cx - ad.width // 2, y + 12 + (264 - ad.height) // 2))
                pen.text((cx, y + 290), f"{i}  /  1080 × {h}", anchor="mm",
                         font=font(13, 600), fill="#252628")
        sheet.save(stage / "contact_sheet.png")
        for path in stage.iterdir():
            path.replace(args.out / path.name)
    print(f"Wrote {len(names)} ads and contact_sheet.png to {args.out}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("image", "csv", "logo", "out"):
        parser.add_argument("--" + name, type=Path, required=name != "logo")
    try:
        build(parser.parse_args())
    except (OSError, ValueError, csv.Error) as exc:
        sys.exit(f"mockup: {exc}")


if __name__ == "__main__":
    main()
