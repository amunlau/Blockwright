"""Draw a board/interface sheet from component pins and explicit, sheet-qualified net names."""
import argparse
import json
from math import ceil
from collections import defaultdict
from pathlib import Path
import sys

from figure_visio import vsdx_bytes
from palette import ROLE_COLORS
from signal_figure import INK, MUTED, PAPER, WIDTH, WIRE, pptx_bytes, svg_bytes


PIN_KINDS = {
    "in": "IN", "out": "OUT", "inout": "I/O", "open_drain": "OD",
    "tri_state": "3S", "passive": "PAS", "power_in": "PWR IN", "power_out": "PWR OUT",
}
WRITERS = {".pptx": pptx_bytes, ".vsdx": vsdx_bytes, ".svg": svg_bytes}


def identifier(value, field):
    if not isinstance(value, str) or not value or value.strip() != value or not value.isprintable():
        raise ValueError(f"{field} requires a nonempty label with no surrounding spaces or control characters")
    return value


def validate(spec):
    for field in ("title", "reading", "assumptions"):
        identifier(spec.get(field), field)
    external = spec.get("externalNets", [])
    if not isinstance(external, list):
        raise ValueError("externalNets must be a list")
    for name in external:
        identifier(name, "externalNets")
    if len(external) != len(set(external)):
        raise ValueError("Duplicate external net")
    if not isinstance(spec.get("parts"), list) or not spec["parts"]:
        raise ValueError("Provide at least one component")
    refs, nets = set(), defaultdict(list)
    for part in spec["parts"]:
        ref = identifier(part.get("ref"), "component ref")
        if ref in refs:
            raise ValueError(f"Duplicate component {ref}")
        refs.add(ref)
        identifier(part.get("value"), f"{ref} value")
        if part.get("role", "neutral") not in ROLE_COLORS:
            raise ValueError(f"{ref}: unknown role")
        if not isinstance(part.get("pins"), list) or not part["pins"]:
            raise ValueError(f"{ref}: provide at least one pin")
        numbers = set()
        for pin in part["pins"]:
            number = identifier(pin.get("number"), f"{ref} pin number")
            if number in numbers:
                raise ValueError(f"Duplicate pin {ref}.{number}")
            numbers.add(number)
            endpoint = f"{ref}.{number}"
            identifier(pin.get("name"), f"{endpoint} pin name")
            if pin.get("kind") not in PIN_KINDS:
                raise ValueError(f"{endpoint}: unknown pin kind")
            if "noConnect" in pin and not isinstance(pin["noConnect"], bool):
                raise ValueError(f"{endpoint}: noConnect must be boolean")
            if pin.get("noConnect", False) == ("net" in pin):
                raise ValueError(f"{endpoint}: specify either net or noConnect=true")
            if "net" in pin:
                net = identifier(pin["net"], f"{endpoint} net")
                nets[net].append((ref, number, pin["kind"]))
    for net, pins in nets.items():
        if len(pins) == 1 and net not in external:
            raise ValueError(f"{net}: one endpoint; add its peer or declare an external net")
        drivers = [f"{r}.{n}" for r, n, k in pins if k in ("out", "power_out")]
        if len(drivers) > 1:
            raise ValueError(f"{net}: multiple continuously driven outputs: {', '.join(drivers)}")
    if set(external) - nets.keys():
        raise ValueError("externalNets names an unused net")
    return nets


def text_width(value, size):
    return sum(1 if ord(ch) > 255 else .67 for ch in value) * size + 10


def wrapped(value, size, width):
    rows = [""]
    for char in value:
        if rows[-1] and text_width(rows[-1] + char, size) > width:
            rows.append("")
        rows[-1] += char
    return rows


def dimensions(part):
    pins = part["pins"]
    symbols = [p["number"] + "   " + p["name"] for p in pins]
    max_kind = max(text_width(PIN_KINDS[p["kind"]], 13) for p in pins)
    body = max(152, max(text_width(s, 17) for s in symbols) + max_kind + 26)
    label = max(text_width(p.get("net", "NC"), 16) for p in pins)
    # Keep long component values within their symbol; the header may wrap below.
    body = max(body, min(255, text_width(part["ref"] + "   " + part["value"], 19) + 16))
    return body, body + 28 + label


def scene(spec):
    validate(spec)
    objects = []

    def text(key, x, y, value, size=16, color=INK, align="left"):
        objects.append(("text", key, (x, y, value, size, color, align)))

    def line(key, a, b):
        objects.append(("line", key, ([a, b], WIRE, 2)))

    def paragraph(key, value, y, size, width, x=24):
        for index, row in enumerate(wrapped(value, size, width)):
            text(f"{key}/{index}", x, y, row, size)
            y += size + 6
        return y

    dims = [dimensions(p) for p in spec["parts"]]
    for p, (_, needed) in zip(spec["parts"], dims):
        if needed > WIDTH - 48:
            raise ValueError(f"{p['ref']}: pin/name/net labels exceed the sheet width; use a unique short alias and document it")
    gap = 22
    pair_widths = [sum(dim[1] for dim in dims[i:i + 2]) + (gap if i + 1 < len(dims) else 0)
                   for i in range(0, len(dims), 2)]
    columns = 2 if max(pair_widths) <= WIDTH - 48 else 1
    drawn_width = max(pair_widths) if columns == 2 else max(d[1] for d in dims)
    width = max(650, ceil(drawn_width) + 48)
    available = width - 48
    y = paragraph("title", spec["title"], 30, 24, available)
    y = paragraph("reading", spec["reading"], y + 3, 16, available) + 13
    for start in range(0, len(dims), columns):
        bottom = y
        group = spec["parts"][start:start + columns]
        headers = [wrapped(p["ref"] + "   " + p["value"], 19, dims[start + i][0] - 16)
                   for i, p in enumerate(group)]
        header_h = 9 + 24 * max(map(len, headers))
        bridges = {}
        if len(group) == 2:
            for k, (first, second) in enumerate(zip(group[0]["pins"], group[1]["pins"])):
                if "net" in first and first["net"] == second.get("net"):
                    bridges[k] = first["net"]
        for col, part in enumerate(group):
            ref = part["ref"]
            body = dims[start + col][0]
            x = width - 24 - body if col else 24
            pins_top = y + header_h + 15
            h = header_h + 29 * len(part["pins"]) + 4
            objects.append(("rect", f"{ref}/symbol", (x, y, body, h, PAPER, WIRE)))
            fill = ROLE_COLORS[part.get("role", "neutral")]
            objects.append(("rect", f"{ref}/heading", (x, y, body, header_h, fill, WIRE)))
            for k, row in enumerate(headers[col]):
                text(f"{ref}/header/{k}", x + 9, y + 16 + 24 * k, row, 19)
            for k, pin in enumerate(part["pins"]):
                py = pins_top + 29 * k
                key = f"{ref}/pin/{pin['number']}"
                text(key + "/name", x + body - 9 if col else x + 9, py,
                     pin["number"] + "   " + pin["name"], 17, INK, "right" if col else "left")
                text(key + "/kind", x + 9 if col else x + body - 9, py,
                     PIN_KINDS[pin["kind"]], 13, MUTED, "left" if col else "right")
                edge = x if col else x + body
                end = edge - 20 if col else edge + 20
                line(key + "/stub", (edge, py), (end, py))
                if k in bridges:
                    if not col:
                        other_end = width - 24 - dims[start + 1][0] - 20
                        line(key + "/bridge", (end, py), (other_end, py))
                        text(key + "/net", (end + other_end) / 2, py - 11, pin["net"], 16, INK, "center")
                    continue
                if "net" not in pin:
                    line(key + "/nc1", (end - 4, py - 4), (end + 4, py + 4))
                    line(key + "/nc2", (end - 4, py + 4), (end + 4, py - 4))
                text(key + "/net", end - 8 if col else end + 8, py, pin.get("net", "NC"), 16,
                     INK, "right" if col else "left")
            bottom = max(bottom, y + h)
        y = bottom + 22
    y = paragraph("legend", "同名网标电气相连。× NC 表示明确不接。IN / OUT 为输入 / 输出，I/O 为双向，OD 为开漏，3S 为三态，PAS 为无源，PWR 为电源。", y + 3, 14, available)
    if spec.get("externalNets"):
        y = paragraph("external", "本页外延续的网络：" + "、".join(spec["externalNets"]), y, 14, available)
    y = paragraph("assumptions", spec["assumptions"], y + 2, 14, available)
    return objects, y + 8, width


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("output", type=Path, nargs="?", help="new .pptx, .vsdx, or .svg; omit to check")
    args = parser.parse_args()
    spec = json.loads(args.model.read_text(encoding="utf-8-sig"))
    objects, height, width = scene(spec)
    if args.output:
        writer = WRITERS.get(args.output.suffix.lower())
        if writer is None:
            raise ValueError("Use .pptx, .vsdx, or .svg")
        payload = writer(spec, objects, height, width=width)
        with args.output.open("xb") as out:
            try:
                out.write(payload)
            except BaseException:
                out.close()
                args.output.unlink(missing_ok=True)
                raise
    print(f"{len(spec['parts'])} components, {sum(len(p['pins']) for p in spec['parts'])} pins, {len(objects)} editable objects")


if __name__ == "__main__":
    try:
        main()
    except (AttributeError, ValueError, TypeError, KeyError, ImportError, OSError) as error:
        sys.exit(f"board_pin_net: {error}")
