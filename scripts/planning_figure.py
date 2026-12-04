"""Render byte address windows and rectangular FPGA placement regions."""

import argparse
import json
import re
import sys
from pathlib import Path

from figure_visio import vsdx_bytes
from palette import ROLE_COLORS
from signal_figure import INK, MUTED, WIDTH, WIRE, label, need, pptx_bytes, svg_bytes, wrap


def number(value):
    if isinstance(value, str) and re.fullmatch(r"(?:0[xX][0-9a-fA-F]+|[0-9]+)", value):
        return int(value, 16 if value.lower().startswith("0x") else 10)
    need(type(value) is int and value >= 0, f"Expected an unsigned integer, got {value!r}")
    return value


def coordinates(record, field, count):
    values = record[field]
    need(isinstance(values, list) and len(values) == count,
         f"{field}: expected an array of {count} unsigned integers")
    return tuple(number(v) for v in values)


def address_rows(spec):
    bits = number(spec["addressBits"])
    need(1 <= bits <= 128, "Specify a byte address width of 1 to 128 bits")
    lo, hi = coordinates(spec, "window", 2)
    need(lo <= hi < 1 << bits, "Invalid inclusive byte window")
    cursor, rows = lo, []
    for region in sorted(spec["regions"], key=lambda r: number(r["base"])):
        start, size = number(region["base"]), number(region["size"])
        end = start + size - 1
        need(cursor <= start <= end <= hi, f"{region['id']}: overlap, empty range or outside window")
        need(label(region.get("access")) and label(region.get("target")), "Declare access and decoded target")
        if cursor < start:
            rows.append((cursor, start - 1, None))
        rows.append((start, end, region))
        cursor = end + 1
    if cursor <= hi:
        rows.append((cursor, hi, None))
    return rows


def placement(spec):
    cols, rows = coordinates(spec, "grid", 2)
    need(cols > 0 and rows > 0, "Empty floorplan")
    need(label(spec.get("stage")), "State whether placement is proposed, constrained or observed")
    placed = []
    for region in spec["regions"]:
        x, y, w, h = coordinates(region, "rect", 4)
        need(w > 0 and h > 0 and x+w <= cols and y+h <= rows, f"{region['id']}: outside grid or empty")
        need(label(region.get("resource")), "Name the resource or placement constraint")
        for other, ox, oy, ow, oh in placed:
            need(x+w <= ox or ox+ow <= x or y+h <= oy or oy+oh <= y,
                 f"Overlapping exclusive regions: {region['id']} and {other['id']}")
        placed.append((region, x, y, w, h))
    return cols, rows, placed


def scene(spec):
    for key in ("title", "assumptions", "reading"):
        need(label(spec.get(key)), f"Specify {key}")
    regions = spec["regions"]
    need(isinstance(regions, list) and regions, "Specify regions")
    ids = set()
    for region in regions:
        key = region["id"]
        need(label(key) and key not in ids and label(region.get("label")), "Supply unique region IDs and labels")
        need(region.get("colorRole") in ROLE_COLORS, f"{key}: choose a functional color role")
        ids.add(key)

    items = []

    def rect(key, x, y, w, h, fill):
        items.append(("rect", key, (x, y, w, h, fill, WIRE)))

    def lines(key, value, x, y, width, size=16, color=INK):
        # Reserve room for the wider ASCII estimate used by the native text writer.
        for row in wrap(value, max(1, (width-12) / size * .81)):
            items.append(("text", key, (x, y, row, size, color, "left")))
            y += size + 5
        return y

    y = lines("title", spec["title"], 28, 27, WIDTH-56, 24) + 5
    y = lines("assumptions", spec["assumptions"], 28, y, WIDTH-56, 15, MUTED) + 8
    if spec["kind"] == "address-map":
        ranges = address_rows(spec)
        digits = (number(spec["addressBits"]) + 3) // 4
        y = lines("scale", "字节地址含首尾。行高按文字排定。空档仅表示本窗口未列映射。", 28, y, WIDTH-56)
        columns = [(28, 400), (428, 225), (653, 471)]
        def table_row(key, values, fill):
            nonlocal y
            start = len(items)
            bottoms = [lines(key+f":col{i}", value, left+10, y+18, width-20)
                       for i, ((left, width), value) in enumerate(zip(columns, values))]
            h = max(bottoms) - y
            cells = [("rect", key+f":cell{i}", (left, y, width, h, fill, WIRE))
                     for i, (left, width) in enumerate(columns)]
            items[start:start] = cells
            y += h
        table_row("header", ("解码范围（字节）", "区域 / 访问", "目标与用途"), "#FFFFFF")
        for a, b, r in ranges:
            span = f"0x{a:0{digits}X} – 0x{b:0{digits}X}"
            if r is None:
                table_row(f"gap:{a}", (span, "未映射", "—"), "#F3F3F3")
            else:
                table_row(r["id"], (span, r["label"]+" / "+r["access"], r["target"]), ROLE_COLORS[r["colorRole"]])
    elif spec["kind"] == "floorplan":
        cols, rows, placed = placement(spec)
        y = lines("stage", spec["stage"]+f" · {cols} × {rows} 逻辑格，左下为 (0,0)，X 向右，Y 向上。", 28, y, WIDTH-56)
        unit = min(630 / cols, 420 / rows)
        top = y
        rect("device", 28, top, cols*unit, rows*unit, "#F4F4F4")
        # Put compact numbers on the actual geometry and the complete labels beside it.
        for i, (region, x, gy, w, h) in enumerate(placed, 1):
            key, tag = region["id"], str(i)
            left, ry = 28+x*unit, top+(rows-gy-h)*unit
            rect(key, left, ry, w*unit, h*unit, ROLE_COLORS[region["colorRole"]])
            need(w*unit >= (len(tag)+1)*10 and h*unit >= 22, f"{key}: use a larger scale or a detail window for its number")
            items.append(("text", key+":number", (left+w*unit/2, ry+h*unit/2, tag, 17, INK, "center")))
            y = lines(key+":label", f"{i}   {region['label']}", 682, y+8, 442, 18)
            y = lines(key+":coord", f"X [{x}, {x+w})   Y [{gy}, {gy+h})", 682, y, 442, 15, MUTED)
            y = lines(key+":resource", region["resource"], 682, y, 442, 15)
        y = max(y, top+rows*unit)
    else:
        raise ValueError("kind must be address-map or floorplan")
    y = lines("reading", spec["reading"], 28, y+22, WIDTH-56, 15)
    return items, y+9


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("output", type=Path, nargs="?")
    args = parser.parse_args()
    spec = json.loads(args.model.read_text(encoding="utf-8-sig"))
    items, height = scene(spec)
    if args.output:
        writers = {".svg": svg_bytes, ".pptx": pptx_bytes, ".vsdx": vsdx_bytes}
        kind = args.output.suffix.lower()
        need(kind in writers, "Use SVG, PPTX or VSDX")
        data = writers[kind](spec, items, height)
        with args.output.open("xb") as handle:
            try:
                handle.write(data)
            except OSError:
                handle.close()
                args.output.unlink(missing_ok=True)
                raise
    print(f"{len(spec['regions'])} regions, {len(items)} drawing objects")


if __name__ == "__main__":
    try:
        main()
    except (KeyError, TypeError, ValueError, OSError, ImportError) as exc:
        sys.exit(f"planning_figure: {exc}")
