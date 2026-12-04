"""Draw transmitted byte sequences, variable fields, and named checksum ranges."""

import argparse
import json
from pathlib import Path
import re
import sys

from figure_visio import vsdx_bytes
from palette import family_fill
from signal_figure import INK, MUTED, WIDTH, WIRE, accent, field_role, integer, label, need, pptx_bytes, svg_bytes, wrap


IDENTIFIER = re.compile(r"[A-Za-z][A-Za-z0-9_]*\Z")
LEFT, RIGHT = 188, WIDTH - 36


def identifier(value):
    return isinstance(value, str) and IDENTIFIER.fullmatch(value)


def controls(field):
    return [field[k]["field"] for k in ("optional", "repeat", "bytesFrom") if k in field]


def validate(spec):
    for k in ("title", "assumptions", "reading"):
        need(label(spec.get(k)), f"Specify {k}")
    need(spec.get("bitOrder") in ("msb-first", "lsb-first"), "Specify bitOrder within a transmitted octet")
    need(spec.get("byteOrder") in ("big-endian", "little-endian"), "Specify byteOrder for multibyte integers")
    fields, prior, flags = spec["fields"], {}, {}
    need(isinstance(fields, list) and fields, "Declare the fields in transmission order")
    for field in fields:
        name = field["id"]
        need(identifier(name) and name not in prior and name not in flags and label(field.get("label")),
             f"Invalid field name or label: {name}")
        need(("bytes" in field) != ("bytesFrom" in field), f"{name}: specify bytes or bytesFrom")
        if "bytes" in field:
            need(integer(field["bytes"]) and field["bytes"] > 0, f"{name}: invalid byte width")
        for key in ("optional", "repeat", "bytesFrom"):
            if key not in field:
                continue
            rule = field[key]
            need(isinstance(rule, dict) and isinstance(rule.get("field"), str), f"{name}: invalid {key} rule")
            ctrl = prior.get(rule["field"])
            need(ctrl and "bytes" in ctrl and not controls(ctrl),
                 f"{name}: controller must be a preceding, fixed, mandatory field")
            bits = 8 * ctrl["bytes"]
            if key == "optional":
                bit, active, symbol = rule.get("bit"), rule.get("equals"), rule.get("symbol")
                need(integer(bit) and 0 <= bit < bits and integer(active) and active in (0, 1),
                     f"{name}: flag bit or polarity out of range")
                identity = (ctrl["id"], bit, active)
                need(identifier(symbol) and symbol != name and symbol not in prior
                     and flags.get(symbol, identity) == identity, f"{name}: ambiguous optional symbol")
                flags[symbol] = identity
            else:
                lo, hi = rule.get("min"), rule.get("max")
                need(integer(lo) and integer(hi) and 0 <= lo <= hi and hi.bit_length() <= bits,
                     f"{name}: invalid {key} range")
        prior[name] = field
    rows = spec["rows"]
    need(isinstance(rows, list) and rows and all(isinstance(row, list) and row for row in rows)
         and [key for row in rows for key in row] == list(prior),
         "Rows must list every field exactly once, in transmission order")
    covers, indices = {}, {key: i for i, key in enumerate(prior)}
    for cover in spec.get("coverage", []):
        ident, start, end = cover["id"], cover["first"], cover["last"]
        need(identifier(ident) and ident not in covers and label(cover.get("label")),
             "Give each coverage range a unique ID and a label")
        need(start in prior and end in prior and indices[start] <= indices[end],
             f"{ident}: unknown or reversed coverage endpoints")
        if "storesIn" in cover:
            target = cover["storesIn"]
            need(target in prior, f"{ident}: unknown checksum storage")
            inside = indices[start] <= indices[target] <= indices[end]
            treatment = cover.get("storageTreatment", "excluded")
            need(treatment in (("as-is", "zero") if inside else ("excluded",)),
                 f"{ident}: specify whether covered checksum bytes are zero or as-is")
        else:
            need("storageTreatment" not in cover, f"{ident}: storageTreatment requires storesIn")
        covers[ident] = cover
    for sample in spec.get("instances", []):
        total, spans = materialize(prior, covers, sample["values"])
        need(type(sample.get("totalBytes")) is int and total == sample["totalBytes"],
             "Instance totalBytes differs from its field widths")
        need(sample.get("ranges") == spans, "Instance ranges differ from inclusive named coverage")
    return prior, covers


def materialize(fields, coverage, values):
    required = {name for f in fields.values() for name in controls(f)}
    need(isinstance(values, dict) and set(values) == required, "Instance needs exactly its controller values")
    for name, val in values.items():
        need(integer(val) and val >= 0 and val.bit_length() <= fields[name]["bytes"]*8,
             f"{name}: controller value does not fit the field")
    offsets, cursor = {}, 0
    for key, field in fields.items():
        width = field.get("bytes", 1)
        for prop in ("bytesFrom", "repeat"):
            if prop in field:
                rule = field[prop]
                n = values[rule["field"]]
                need(rule["min"] <= n <= rule["max"], f"{key}: {prop} controller outside declared bounds")
                width *= n
        if "optional" in field:
            r = field["optional"]
            if (values[r["field"]] >> r["bit"]) & 1 != r["equals"]:
                width = 0
        offsets[key] = [cursor, cursor + width]
        cursor += width
    ranges = {key: [offsets[c["first"]][0], offsets[c["last"]][1]] for key, c in coverage.items()}
    return cursor, ranges


def length_term(field):
    factors = []
    if "bytes" in field and field["bytes"] != 1:
        factors.append(str(field["bytes"]))
    if "bytesFrom" in field:
        factors.append(field["bytesFrom"]["field"])
    if "repeat" in field:
        factors.append(field["repeat"]["field"])
    if "optional" in field:
        factors.append(field["optional"]["symbol"])
    return " × ".join(factors) or "1"


def scene(spec):
    fields, covers = validate(spec)
    indices = {key: i for i, key in enumerate(fields)}
    fixed_lengths = {f[k]["field"] for f in fields.values() for k in ("repeat","bytesFrom") if k in f}
    checksums = {c["storesIn"] for c in covers.values() if "storesIn" in c}
    cover_roles = ("data", "control", "clock", "interface")
    items = []

    def text(key, x, y, value, size=14, color=INK, align="left"):
        items.append(("text", key, (x, y, value, size, color, align)))

    def line(key, points, color, width=1.5):
        items.append(("line", key, (points, color, width)))

    def paragraph(key, value, x, y, size=13, color=MUTED, limit=77):
        for row in wrap(value, limit):
            text(key, x, y, row, size, color)
            y += size + 6
        return y

    y = paragraph("title", spec["title"], 36, 32, 24, INK, 43) + 1
    y = paragraph("assumptions", spec["assumptions"], 36, y)
    bit = "bit 7 先发" if spec["bitOrder"] == "msb-first" else "bit 0 先发"
    byte = "高字节先发" if spec["byteOrder"] == "big-endian" else "低字节先发"
    y = paragraph("orders", f"每字节 {bit}，多字节整数{byte}。按行从左至右连续发送。格宽仅表示字段顺位。", 36, y)
    y += 18
    fixed, terms = 0, []
    for ri, row in enumerate(spec["rows"]):
        tag = f"row:{ri+1}"
        text(tag+":title", 36, y, f"传输行 {ri+1}", 17)
        offset = " + ".join(([str(fixed)] if fixed or not terms else []) + terms)
        y = paragraph(tag+":offset", f"起始字节偏移   {offset}", LEFT, y, 14, MUTED, 61) + 1
        cell_w = (RIGHT-LEFT)/len(row)
        for j, key in enumerate(row):
            f, x = fields[key], LEFT+j*cell_w
            dynamic = bool(controls(f))
            if "colorRole" in f:
                role = f["colorRole"]
            elif "optional" in f:
                role = "decision"
            elif "repeat" in f:
                role = "storage"
            elif "bytesFrom" in f:
                role = "data"
            elif key in fixed_lengths:
                role = "control"
            elif key in checksums:
                role = "status"
            else:
                role = field_role(f)
            field_key = f"field:{key}"
            items.append(("rect", field_key, (x, y, cell_w, 67, family_fill(role), WIRE)))
            for n, value in enumerate((f["label"], key, length_term(f)+" B")):
                size = (15, 12, 13)[n]
                units = sum(1 if ord(ch) > 255 else .65 for ch in value)
                need(units*size+14 <= cell_w, f"{key}: split the row or shorten the field label")
                text(field_key+(":label",":id",":length")[n], x+cell_w/2, y+15+19*n,
                     value, size, INK if n==0 else MUTED, "center")
            if dynamic:
                terms.append(length_term(f))
            else:
                fixed += f["bytes"]
        y += 81
        first_i, last_i = indices[row[0]], indices[row[-1]]
        for ci, (key, c) in enumerate(covers.items()):
            start, end = indices[c["first"]], indices[c["last"]]
            if end < first_i or start > last_i:
                continue
            col = accent(c.get("colorRole",cover_roles[ci % len(cover_roles)]))
            left = LEFT + max(0, start-first_i)*cell_w + 2
            right = LEFT + (min(end,last_i)-first_i+1)*cell_w - 2
            k = f"cover:{key}:row:{ri+1}"
            need(len(wrap(c["label"], 9)) == 1, f"{key}: shorten the bracket label")
            text(k+":label", LEFT-16, y, c["label"], 13, col, "right")
            line(k+":span", [(left,y),(right,y)], col, 2)
            if start >= first_i:
                line(k+":start", [(left,y-7),(left,y)], col, 2)
            else:
                line(k+":continued", [(left+5,y-4),(left,y),(left+5,y+4)], col)
            if end <= last_i:
                line(k+":end", [(right,y-7),(right,y)], col, 2)
            else:
                line(k+":continues", [(right-5,y-4),(right,y),(right-5,y+4)], col)
            y += 21
        y += 20
    text("details:title", 36, y, "长度与校验范围", 17)
    y += 23
    details = []
    for f in fields.values():
        if "optional" in f:
            r = f["optional"]
            details.append(f"{r['symbol']} 为 0 或 1。{r['field']} 的 bit {r['bit']} = {r['equals']} 时，{r['symbol']} = 1。")
        for prop, name in (("repeat","重复次数"),("bytesFrom","每项字节数")):
            if prop in f:
                r = f[prop]
                details.append(f"{f['id']} 的{name}由 {r['field']} 给出，范围 {r['min']} 至 {r['max']}。")
    for i, detail in enumerate(dict.fromkeys(details)):
        y = paragraph(f"rule:{i+1}", detail, 36, y)
    for key, c in covers.items():
        description = f"{c['label']}   {c['first']} 首字节至 {c['last']} 末字节，含两端；只计实际发送的字节。"
        if "storesIn" in c:
            treatment = {"zero":"计算时该字段按零字节处理", "as-is":"计算时使用该字段的实际字节",
                         "excluded":"该字段位于覆盖范围外"}[c.get("storageTreatment", "excluded")]
            description += f"结果在 {c['storesIn']}，{treatment}。"
        y = paragraph("coverage:"+key, description, 36, y)
    return items, y+12


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("output", nargs="?", type=Path, help="new SVG/PPTX/VSDX; omit to validate")
    args = parser.parse_args()
    spec = json.loads(args.model.read_text(encoding="utf-8-sig"))
    objects, height = scene(spec)
    if args.output:
        writers = {".svg": svg_bytes, ".pptx": pptx_bytes, ".vsdx": vsdx_bytes}
        suffix = args.output.suffix.lower()
        need(suffix in writers, "Use .svg, .pptx or .vsdx")
        if args.output.exists():
            raise FileExistsError(args.output)
        payload = writers[suffix](spec, objects, height)
        with args.output.open("xb") as stream:
            try:
                stream.write(payload)
            except OSError:
                stream.close()
                args.output.unlink(missing_ok=True)
                raise
    print(f"{len(spec['fields'])} fields, {len(spec['rows'])} rows, {len(spec.get('coverage',[]))} coverage ranges")


if __name__ == "__main__":
    try:
        main()
    except (KeyError, TypeError, ValueError, OSError, ImportError) as error:
        sys.exit(f"packet_figure: {error}")
