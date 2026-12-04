"""Measure PDF text and raster sampling at the intended placed width."""
import argparse
import math
from pathlib import Path


def positive(value):
    value = float(value)
    if not math.isfinite(value) or value <= 0:
        raise argparse.ArgumentTypeError("expected a finite positive value")
    return value


def glyph_metrics(page):
    """Get transformed glyph boxes and the square root of their em area in points."""
    import pymupdf

    metrics = {}
    # Keep off-page metrics too. Otherwise get_texttrace's unscaled font box
    # can make a glyph outside the crop appear to lie inside it.
    flags = pymupdf.TEXTFLAGS_RAWDICT & ~(pymupdf.TEXT_PRESERVE_IMAGES | pymupdf.TEXT_MEDIABOX_CLIP)
    raw = page.get_text("rawdict", flags=flags, clip=pymupdf.INFINITE_RECT())
    for block in raw["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                if not span.get("alpha", 255):
                    continue
                for char in span["chars"]:
                    key = (span["font"], char["origin"], char["c"])
                    if key not in metrics or span["size"] < metrics[key][0]:
                        metrics[key] = (span["size"], char["bbox"])
    return metrics


def measurements(page, width_mm):
    import pymupdf

    scale = width_mm * 72 / (25.4 * page.rect.width)
    # PDF text / image coordinates are unrotated; placed width is after rotation.
    crop = page.rect * page.derotation_matrix
    text = []
    metrics = glyph_metrics(page)
    for span in page.get_texttrace():
        if span["type"] == 3 or not span["opacity"]:
            continue
        chars = []
        baseline = span["size"]
        small_axis = baseline
        for code, _, origin, bounds in span["chars"]:
            char = chr(code)
            area_size, bounds = metrics.get((span["font"], origin, char), (None, bounds))
            if not pymupdf.Rect(bounds).intersects(crop):
                continue
            chars.append(char)
            if area_size is not None and baseline and not char.isspace():
                # The transformed em area is baseline length times normal height.
                small_axis = min(small_axis, area_size**2 / baseline)
        label = "".join(chars).strip()
        if label:
            text.append((small_axis * scale, label))

    images = []
    for info in page.get_image_info():
        if not pymupdf.Rect(info["bbox"]).intersects(crop):
            continue
        a, b, c, d, _, _ = info["transform"]
        # Largest displayed stretch of one source pixel (including a skewed image).
        a, b = a / info["width"], b / info["width"]
        c, d = c / info["height"], d / info["height"]
        xx, yy, xy = a*a + b*b, c*c + d*d, a*c + b*d
        stretch = math.sqrt((xx + yy + math.hypot(xx - yy, 2*xy)) / 2)
        if stretch:
            images.append((72 / (stretch * scale), info["width"], info["height"]))
    return sorted(text), sorted(images)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--width-mm", type=positive, required=True,
                        help="placed width of the whole cropped page")
    parser.add_argument("--page", type=int, default=1, help="one-based page")
    parser.add_argument("--min-pt", type=positive, help="target minimum for painted PDF text")
    parser.add_argument("--min-ppi", type=positive, help="target minimum for raster placements")
    args = parser.parse_args()
    try:
        import pymupdf
        with pymupdf.open(args.pdf) as doc:
            if not doc.is_pdf or not 1 <= args.page <= len(doc):
                parser.error("select an existing PDF page")
            text, images = measurements(doc[args.page - 1], args.width_mm)
    except (ImportError, RuntimeError, ValueError, OSError) as error:
        parser.exit(2, f"inspect_print: {error}\n")
    print(f"Page {args.page} placed at {args.width_mm:g} mm")
    if text:
        print(f"Smallest painted text (effective em): {text[0][0]:.2f} pt ({text[0][1]})")
    else:
        print("No measurable PDF text; check outlined or raster labels visually.")
    if images:
        ppi, w, h = images[0]
        print(f"Lowest raster sampling: {ppi:.1f} ppi ({w} x {h} pixels)")
    else:
        print("No raster placements detected.")
    if args.min_pt and not text:
        return 2
    return int(bool((args.min_pt and text[0][0] + 1e-6 < args.min_pt)
                    or (args.min_ppi and images and images[0][0] + 1e-6 < args.min_ppi)))


if __name__ == "__main__":
    raise SystemExit(main())
