"""Render transaction sequences and resource-occupancy intervals in a common figure."""
import argparse
import json
from pathlib import Path
import re
import sys

from palette import family_fill
from signal_figure import (GRID, INK, MUTED, WIDTH, WIRE, accent,
                           label, need, number, pptx_bytes, svg_bytes, wrap)


def build(spec):
    for key in ("title", "reading", "assumptions"):
        need(label(spec.get(key)), f"Missing figure {key}")
    need(isinstance(spec.get("panels"), list) and spec["panels"], "Give at least one panel")
    objects = []

    def text(key, x, y, value, align="left", size=15, color=INK):
        objects.append(("text", key, (x, y, value, size, color, align)))

    def line(key, coords, color=GRID, width=1):
        objects.append(("line", key, (coords, color, width)))

    def box(key, x, y, w, h, fill, stroke):
        objects.append(("rect", key, (x, y, w, h, fill, stroke)))

    text("title", 32, 32, spec["title"], size=25)
    y = 68
    for row in wrap(spec["assumptions"], 82):
        text("assumptions", 32, y, row, color=MUTED)
        y += 21
    for pos, panel in enumerate(spec["panels"], 1):
        tag = f"panel-{pos}"
        need(label(panel.get("title")), f"{tag}: give a title")
        text(tag, 32, y + 21, panel["title"], size=19, color=INK)
        y += 65
        lanes = panel["lanes"]
        need(isinstance(lanes, list) and len(lanes) > 0 and all(label(l) for l in lanes)
             and len(set(lanes)) == len(lanes), f"{tag}: give distinct lane names")
        if panel["kind"] == "sequence":
            need(len(lanes) >= 2, f"{tag}: need two distinct participants")
            events = panel["events"]
            need(isinstance(events, list) and events, f"{tag}: empty event list")
            x = {name: 110 + i*(WIDTH-220)/(len(lanes)-1) for i, name in enumerate(lanes)}
            rows = []
            for event in events:
                src, dst = event["from"], event["to"]
                need(src in x and dst in x and src != dst and label(event.get("label")), f"{tag}: bad message")
                if "after" in event:
                    need(event["after"] in {r[0]["id"] for r in rows}, f"{tag}: missing earlier causal event")
                uid = event["id"]
                need(label(uid) and uid not in {r[0]["id"] for r in rows}, f"{tag}: duplicate event ID")
                words = wrap(event["label"], max(4, int(abs(x[src]-x[dst])/16)-2))
                rows.append((event, words))
            bottom = y + sum(39 + 17*(len(words)-1) for _, words in rows) + 24
            for lane, cx in x.items():
                text(tag+"-lane", cx, y, lane, "center")
                line(tag+"-lifeline", [(cx, y+15), (cx, bottom)])
            for ev, words in rows:
                a, b = x[ev["from"]], x[ev["to"]]
                for word in words:
                    y += 17
                    text(ev["id"]+"-label", (a+b)/2, y+6, word, "center", size=14)
                y += 22
                response = any(word in ev["label"].lower() for word in ("响应","返回","答复","reply","response"))
                ink = accent(ev.get("colorRole","data" if response else "control"))
                line(ev["id"], [(a, y), (b, y)], ink, 2)
                offset = -9 if a < b else 9
                objects.append(("polygon", ev["id"]+"-arrow", ([(b,y), (b+offset,y-4), (b+offset,y+4)], ink, ink)))
            y = bottom + 30
        elif panel["kind"] == "occupancy":
            duration = panel["duration"]
            need(number(duration) and duration > 0 and label(panel.get("unit")), f"{tag}: define duration and unit")
            start_x, width = 180, WIDTH-228
            rows = {name: y+36*i for i, name in enumerate(lanes)}
            for name, cy in rows.items():
                text(tag+"-lane", start_x-14, cy, name, "right")
                line(tag+"-baseline", [(start_x,cy), (start_x+width,cy)])
            occupied = {name: [] for name in lanes}
            groups = {}
            group_roles = ("interface","decision","data","clock","compute","status","storage","control")
            ticks = {0, duration}
            need(isinstance(panel.get("intervals"), list) and panel["intervals"], f"{tag}: give occupied intervals")
            for idx, segment in enumerate(panel["intervals"]):
                lane, a, b, value = (segment[k] for k in ("lane","start","end","label"))
                need(lane in rows and number(a) and number(b) and 0 <= a < b <= duration and label(value),
                     f"{tag}: invalid occupied interval {idx}")
                need(all(b <= lo or a >= hi for lo,hi in occupied[lane]), f"{tag}: double booking on {lane}")
                occupied[lane].append((a,b))
                ticks.update((a,b))
                left, w = start_x + a/duration*width, (b-a)/duration*width
                need(len(value) * 14 <= w, f"{tag}: shorten interval label or enlarge this window")
                # With no explicit group, a standalone owner token ("A ...") can
                # identify the same transaction on different resource lanes.
                prefix = re.match(r"^([A-Za-z0-9_-]+)\s+",value)
                group = segment.get("category",prefix[1] if prefix else value)
                need(label(group), f"{tag}: occupancy category must be a nonempty string")
                role = segment.get("colorRole",groups.get(group,group_roles[len(groups)%len(group_roles)]))
                need(group not in groups or role == groups[group], f"{tag}: conflicting category colorRole for {group}")
                groups[group] = role
                box(tag+f"-slot-{idx}", left, rows[lane]-11, w, 22, family_fill(role), WIRE)
                text(tag+"-slot-label", left+w/2, rows[lane], value, "center", 13)
            y = max(rows.values())+27
            for t in sorted(ticks):
                cx = start_x+t/duration*width
                line(tag+"-tick", [(cx,y),(cx,y+5)], MUTED)
                text(tag+"-tick-label", cx,y+16, f"{t:g}", "center", 12)
            text(tag+"-units",start_x-14,y+15,panel["unit"],"right",13)
            y += 52
        else:
            raise ValueError(f"{tag}: unknown panel kind")
    return objects, y + 12


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("model", type=Path)
    cli.add_argument("output", type=Path, nargs="?")
    args = cli.parse_args()
    spec = json.loads(args.model.read_text(encoding="utf-8-sig"))
    objects, height = build(spec)
    if args.output:
        from figure_visio import vsdx_bytes
        writers = {".pptx": pptx_bytes, ".svg": svg_bytes, ".vsdx": vsdx_bytes}
        ext = args.output.suffix.lower()
        need(ext in writers, "Choose SVG, VSDX or PPTX")
        payload = writers[ext](spec, objects, height)
        handle = args.output.open("xb")
        try:
            with handle:
                handle.write(payload)
        except OSError:
            args.output.unlink(missing_ok=True)
            raise
    print(f"{len(spec['panels'])} panels, {len(objects)} drawing objects")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, ImportError) as error:
        sys.exit(f"event_figure: {error}")
