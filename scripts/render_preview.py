"""Rasterize one SVG or PDF page at the requested insertion width; preserve the source."""
import argparse
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--page", type=int, default=1, help="one-based PDF page")
    scale = parser.add_mutually_exclusive_group()
    scale.add_argument("--width", type=int, help="target width in pixels")
    scale.add_argument("--dpi", type=int, default=180, help="resolution when width is omitted")
    args = parser.parse_args()
    if args.source.suffix.lower() not in (".svg", ".pdf"):
        parser.error("source must be SVG or PDF")
    formats = {".jpg":"jpeg", ".jpeg":"jpeg", ".png":"png"}
    fmt = formats.get(args.output.suffix.lower())
    if fmt is None or args.page < 1 or args.dpi < 1 or (args.width is not None and args.width < 1):
        parser.error("choose PNG/JPEG and positive page, width or DPI")
    if args.output.exists():
        parser.error("output exists; choose a new revision")
    try:
        import pymupdf
    except ImportError:
        parser.exit(1, "Install the optional PyMuPDF package in the drawing environment to rasterize.\n")
    with pymupdf.open(args.source) as document:
        if args.page > len(document):
            parser.error("page falls outside this document")
        page = document[args.page - 1]
        zoom = args.width / page.rect.width if args.width else args.dpi / 72
        pixels = page.get_pixmap(matrix=pymupdf.Matrix(zoom,zoom), alpha=False)
        pixels.set_dpi(max(1, round(72*zoom)), max(1, round(72*zoom)))
        data = pixels.tobytes(fmt)
    with args.output.open("xb") as target:
        try:
            target.write(data)
            target.flush()
        except OSError:
            target.close()
            args.output.unlink(missing_ok=True)
            raise
    print(f"{args.output}: {pixels.width} x {pixels.height} px")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError) as error:
        sys.exit(f"render: {error}")
