"""Export a signal or event figure scene as individually editable native Visio shapes."""

import argparse
from io import BytesIO
import json
from pathlib import Path
import sys
from zipfile import ZipFile

from export_diagram import sub, xml_bytes
from signal_figure import WIDTH, make_scene, validate_model
from visio_export import PX, cell, root, shape_record, user_fields, write_vsdx


def place(shape, left, top, width, height, page_height):
    """Map a scene bounding box into Visio's bottom-up page coordinates."""
    cell(shape, "PinX", (left + width / 2) / PX)
    cell(shape, "PinY", (page_height - top - height / 2) / PX)
    cell(shape, "Width", width / PX)
    cell(shape, "Height", height / PX)
    cell(shape, "LocPinX", width / (2 * PX), "Width/2")
    cell(shape, "LocPinY", height / (2 * PX), "Height/2")


def add_text(shape, data, page_height):
    x, y, value, size, color, align = data
    units = sum(1 if ord(char) > 255 else .67 for char in value)
    width, height = max(35, units * size + 10), 1.55 * size
    left = x - width * {"left": 0, "center": .5, "right": 1}[align]
    place(shape, left, y - height / 2, width, height, page_height)
    cell(shape, "LinePattern", 0)
    cell(shape, "FillPattern", 0)
    cell(shape, "VerticalAlign", 1)
    for margin in ("TopMargin", "BottomMargin", "LeftMargin", "RightMargin"):
        cell(shape, margin, 0)
    char = sub(sub(shape, "Section", N="Character"), "Row", IX=0)
    cell(char, "Size", size / PX)
    cell(char, "Color", color)
    para = sub(sub(shape, "Section", N="Paragraph"), "Row", IX=0)
    cell(para, "HorzAlign", {"left": 0, "center": 1, "right": 2}[align])
    sub(shape, "Text").text = value


def add_geometry(shape, kind, data, page_height):
    if kind == "rect":
        x, y, width, height, fill, stroke = data
        points = [(x, y), (x + width, y), (x + width, y + height), (x, y + height)]
        weight = 1
    elif kind == "polygon":
        points, fill, stroke = data
        weight = 1
    elif kind == "line":
        points, stroke, weight = data
        fill = None
    else:
        raise ValueError(f"Unknown scene object kind {kind!r}")

    xs, ys = zip(*points)
    left, top = min(xs), min(ys)
    # A small editable selection box also works for strictly vertical/horizontal paths.
    width, height = max(max(xs) - left, 1), max(max(ys) - top, 1)
    place(shape, left, top, width, height, page_height)
    cell(shape, "LineWeight", weight / PX)
    cell(shape, "LineColor", stroke)
    cell(shape, "LinePattern", 1)
    cell(shape, "FillPattern", int(fill is not None))
    if fill is not None:
        cell(shape, "FillForegnd", fill)
        points = [*points, points[0]]
    geometry = sub(shape, "Section", N="Geometry", IX=0)
    cell(geometry, "NoFill", int(fill is None))
    for index, (x, y) in enumerate(points, 1):
        row = sub(geometry, "Row", T="MoveTo" if index == 1 else "LineTo", IX=index)
        dx, dy = x - left, height - (y - top)
        cell(row, "X", dx / PX, f"Width*{dx / width:.14g}")
        cell(row, "Y", dy / PX, f"Height*{dy / height:.14g}")


def vsdx_bytes(spec, objects, height, *, width=WIDTH):
    """Match svg_bytes / pptx_bytes. Scene order determines Visio paint order."""
    page = root("PageContents")
    shapes = sub(page, "Shapes")
    for num, (kind, key, data) in enumerate(objects, 1):
        shape = shape_record(shapes, num, kind)
        user_fields(shape, {"Id": f"{num}:{key}", "Object": key, "Kind": kind})
        if kind == "text":
            add_text(shape, data, height)
        else:
            add_geometry(shape, kind, data, height)

    # Reuse the ordinary exporter's document, page dimensions, styles, and window
    # relationships. Only page contents differ between a circuit and a time plot.
    view = {"id": "figure", "title": "Figure 1", "width": width, "height": height,
            "boxes": [], "links": []}
    shell, output = BytesIO(), BytesIO()
    write_vsdx({"nodes": [], "edges": [], "title": spec["title"]}, [view], shell)
    with ZipFile(shell) as template, ZipFile(output, "w") as package:
        for part in template.infolist():
            data = xml_bytes(page) if part.filename == "visio/pages/page1.xml" else template.read(part)
            package.writestr(part, data)
    return output.getvalue()


def build_figure(spec):
    panels = spec.get("panels")
    if not isinstance(panels, list) or not panels:
        raise ValueError("A figure needs at least one panel")
    kinds = {p["kind"] for p in panels}
    if kinds <= {"timing", "fields"}:
        return make_scene(spec, validate_model(spec))
    if kinds <= {"sequence", "occupancy"}:
        from event_figure import build
        return build(spec)
    raise ValueError("Use timing/fields together, or sequence/occupancy together")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.suffix.lower() != ".vsdx":
        parser.error("Use a new .vsdx filename")
    spec = json.loads(args.model.read_text(encoding="utf-8-sig"))
    objects, height = build_figure(spec)
    payload = vsdx_bytes(spec, objects, height)
    stream = args.output.open("xb")
    try:
        with stream:
            stream.write(payload)
    except OSError:
        args.output.unlink(missing_ok=True)
        raise
    print(f"{len(objects)} editable shapes: {args.output}")


if __name__ == "__main__":
    try:
        main()
    except (KeyError, TypeError, ValueError, OSError) as exc:
        sys.exit(f"figure_visio: {exc}")
