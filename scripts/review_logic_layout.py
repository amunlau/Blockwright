"""Find rendered text touching external wires in a logic-detail PowerPoint PDF export."""
import argparse
import json
from pathlib import Path
import sys

from logic_detail import annotations, pptx_units_per_inch, prepare


def review(spec, document):
    """Inspect one native slide, in memory; report contacts in model coordinates."""
    import pymupdf as pdf

    if not document.is_pdf or len(document) != 1:
        raise ValueError("Use the one-slide PDF exported from the logic-detail PPTX")
    _, _, wires, _ = prepare(spec)
    points_per_unit = 72 / pptx_units_per_inch(spec)
    page = document[0]
    for length, key in ((page.rect.width, "width"), (page.rect.height, "height")):
        if abs(length - spec[key] * points_per_unit) > .55:
            raise ValueError("PDF page dimensions do not match the model's PowerPoint scale")
    spans = [span for block in page.get_text("dict")["blocks"]
             for line in block.get("lines", []) for span in line["spans"] if span["text"].strip()]
    if not spans:
        raise ValueError("Export from PowerPoint with selectable text; this page contains no text spans")
    page_text = "".join("".join(span["text"].split()) for span in spans)
    key_labels = [text for _, _, _, text, _ in annotations(spec)]
    key_labels.extend(part.get("label", part["id"]) for part in spec["parts"] if part["type"] in ("IN", "OUT"))
    for label in key_labels:
        if "".join(label.split()) not in page_text:
            raise ValueError(f"PDF text does not match the model or was converted to outlines: {label}")

    # Preserve the original file. Redacting graphics from an in-memory copy leaves
    # the actual Office-rendered glyphs, including fallback CJK font metrics.
    with pdf.open() as isolated:
        isolated.insert_pdf(document)
        glyph_page = isolated[0]
        glyph_page.add_redact_annot(glyph_page.rect, fill=False, cross_out=False)
        glyph_page.apply_redactions(images=pdf.PDF_REDACT_IMAGE_REMOVE,
                                    graphics=pdf.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED,
                                    text=pdf.PDF_REDACT_TEXT_NONE)
        glyphs = glyph_page.get_displaylist()
        zoom = 4
        transform = pdf.Matrix(zoom, zoom)
        hits = []
        for source, target, path in wires:
            for a, b in zip(path, path[1:]):
                # Every external wire in logic_detail is two model units wide.
                x1, x2 = sorted((a[0], b[0]))
                y1, y2 = sorted((a[1], b[1]))
                box = pdf.Rect(x1-1, y1-1, x2+1, y2+1) * points_per_unit
                patch = glyphs.get_pixmap(matrix=transform, colorspace=pdf.csGRAY, alpha=False, clip=box)
                pixels = patch.samples_mv
                hit = None
                for row in range(patch.height):
                    y = (patch.y + row + .5) / zoom
                    if not box.y0 <= y <= box.y1:
                        continue
                    for col in range(patch.width):
                        x = (patch.x + col + .5) / zoom
                        if box.x0 <= x <= box.x1 and pixels[row * patch.stride + col] < 160:
                            hit = (round(x/points_per_unit, 1), round(y/points_per_unit, 1))
                            break
                    if hit:
                        break
                if hit:
                    hits.append((source, target, hit))
    return hits, min(span["size"] for span in spans)


def main():
    import pymupdf

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("pdf", type=Path, help="PowerPoint's slide-size PDF with selectable text")
    args = parser.parse_args()
    spec = json.loads(args.model.read_text(encoding="utf-8-sig"))
    with pymupdf.open(args.pdf) as document:
        hits, smallest = review(spec, document)
    print(f"Smallest extracted type: {smallest:.2f} pt; external wire segments touched by text: {len(hits)}")
    for source, target, point in hits:
        print(f"{source} -> {target}, near {point}")
    return 1 if hits else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, RuntimeError, ImportError) as error:
        sys.exit(f"review_logic_layout: {error}")
