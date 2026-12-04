"""Add a layered, orthogonal layout to one view and write a new model."""

import argparse
from collections import defaultdict, deque
from copy import deepcopy
from functools import lru_cache
from heapq import heappop, heappush
import json
import math
from pathlib import Path
import sys
import unicodedata

from check_model import check_model, check_nodes, check_edges, crosses_box, model_warnings, number
from export_diagram import route as exported_routes


VECTOR = {"left": (-1, 0), "right": (1, 0), "top": (0, -1), "bottom": (0, 1)}


def endpoints(edge):
    return [edge[key].rsplit(".", 1)[0] for key in ("source", "target")]


def layers(names, edges, nodes):
    """Use data edges first. Cycle-closing edges use a separate return corridor."""
    after = {name: set() for name in names}
    before = {name: set() for name in names}
    returns = set()
    for edge in sorted(edges, key=lambda item: item["kind"] != "data"):
        a, b = endpoints(edge)
        if edge["kind"].lower() in ("feedback", "backpressure"):
            returns.add(edge["id"])
            continue
        pending, visited = [b], set()
        while pending:
            nxt = pending.pop()
            if nxt == a:
                break
            if nxt not in visited:
                visited.add(nxt)
                pending.extend(after[nxt])
        else:
            after[a].add(b)
            before[b].add(a)
            continue
        returns.add(edge["id"])
    rank = dict.fromkeys(names, 0)
    degree = {n: len(before[n]) for n in names}
    queue = deque(n for n in names if degree[n] == 0)
    while queue:
        a = queue.popleft()
        for b in sorted(after[a]):
            rank[b] = max(rank[b], rank[a] + 1)
            degree[b] -= 1
            if not degree[b]:
                queue.append(b)
    columns = [[] for _ in range(max(rank.values()) + 1)]
    for name in names:
        columns[rank[name]].append(name)
    position = {n: i for col in columns for i, n in enumerate(col)}
    for cols, neighbors in ((columns, before), (reversed(columns), after)):
        for col in cols:
            def order(name):
                peers = neighbors[name]
                mid = sum(position[p] for p in peers) / len(peers) if peers else position[name]
                return nodes[name].get("parent") or "", mid
            col.sort(key=order)
            position.update((n, i) for i, n in enumerate(col))
    return columns, returns


def collision(a, b, gap):
    return (a["x"] < b["x"] + b["w"] + gap and b["x"] < a["x"] + a["w"] + gap
            and a["y"] < b["y"] + b["h"] + gap and b["y"] < a["y"] + a["h"] + gap)


def label_size(label):
    # Include the native PowerPoint label's white background and minimum width.
    lines = label.split("\n")
    width = max(sum(13 if ord(c) > 255 or unicodedata.east_asian_width(c) in ("W", "F")
                    else 8 for c in line) for line in lines)
    return max(24, width + 12), 17 * len(lines) + 2


def return_tracks(links, edges, returns, extra_room):
    tracks = {}
    y = 8
    for key, link in links.items():
        if key in returns and "points" not in link:
            # Space above each return path for its own caption.
            y += label_size(edges[key]["label"])[1] + 10 + extra_room.get(key, 0)
            tracks[key] = y
    return tracks


def endpoint_sides(edge, link, back):
    source, target = endpoints(edge)
    return ((source, "from", link.get("fromSide", "top" if back else "right")),
            (target, "to", link.get("toSide", "top" if back else "left")))


def place(view, nodes, boxes, columns, links, edges, returns, tracks, extra_room):
    pins = defaultdict(int)
    pitch = defaultdict(lambda: 12)
    for key, link in links.items():
        for node, _, side in endpoint_sides(edges[key], link, key in returns):
            if isinstance(side, str):
                pins[node, side] += 1
                if key in extra_room:
                    w, h = label_size(edges[key]["label"])
                    dimension = h if side in ("left", "right") else w
                    pitch[node, side] = max(pitch[node, side], dimension + 8)
    placed = []
    for name, box in boxes.items():
        lines = nodes[name]["label"].splitlines()
        em = max(sum(1 if unicodedata.east_asian_width(c) in ("W", "F") else .62 for c in line) for line in lines)
        def port_extent(side):
            count = pins[name, side]
            return pitch[name, side] * (count + 1) if count > 1 else 0
        box.setdefault("w", max(150, int(em * 17) + 34, port_extent("top"), port_extent("bottom")))
        box.setdefault("h", max(66, 26 + len(lines) * 22, port_extent("left"), port_extent("right")))
        if not all(number(box[k]) and box[k] > 0 for k in ("w", "h")):
            raise ValueError(f"{name}: invalid box size")
        if "x" in box or "y" in box:
            if not all(number(box.get(k)) and box[k] >= 0 for k in ("x", "y")):
                raise ValueError(f"{name}: locked boxes require both non-negative x and y")
            placed.append(box)
    rank = {name: i for i, col in enumerate(columns) for name in col}
    column_gaps = [48] * len(columns)
    row_gaps = [36] * len(columns)
    forward = []
    for key in links:
        if key in returns:
            continue
        edge = edges[key]
        source, target = endpoints(edge)
        left, right = rank[source], rank[target]
        forward.append((source, target))
        width, height = label_size(edge["label"])
        extra = extra_room.get(key, 0)
        if right == left + 1 or extra:
            column_gaps[left] = max(column_gaps[left], width + 16 + extra)
        for i in (left, right):
            row_gaps[i] = max(row_gaps[i], height + 14 + extra)

    x = 28
    headroom = max(tracks.values(), default=0) + 28
    heights = [sum(boxes[n]["h"] for n in col) + gap * (len(col) - 1)
               for col, gap in zip(columns, row_gaps)]
    starts = [headroom + (max(heights) - height)/2 for height in heights]
    centers = {}
    for i, col in enumerate(columns):
        y = starts[i]
        for name in col:
            box = boxes[name]
            y = box.get("y", y)
            centers[name] = y + box["h"]/2
            y += box["h"] + row_gaps[i]
    events = [[] for _ in columns]
    for source, target in forward:
        low, high = sorted((centers[source], centers[target]))
        for i in range(rank[source], rank[target]):
            events[i].extend(((low, -1), (high, 1)))
    for i, col in enumerate(columns):
        y = starts[i]
        for name in col:
            box = boxes[name]
            if "x" not in box:
                box.update(x=x, y=y)
                while any(collision(box, other, 22) for other in placed):
                    box["y"] = max(other["y"] + other["h"] + 26 for other in placed if collision(box, other, 22))
                placed.append(box)
            y = max(y, box["y"]) + box["h"] + row_gaps[i]
        # Edges in different rows can share the same channel width. Count
        # simultaneous vertical spans, including fan-in at the same height.
        active = peak = 0
        for _, end in sorted(events[i]):
            active -= end
            peak = max(peak, active)
        gap = column_gaps[i] + 12 * max(0, peak-1)
        x += max(boxes[name]["w"] for name in col) + gap

    right = max(b["x"] + b["w"] for b in placed)
    bottom = max(b["y"] + b["h"] for b in placed)
    for key, link in links.items():
        if number(link.get("labelX")) and number(link.get("labelY")):
            w, h = label_size(edges[key]["label"])
            right = max(right, link["labelX"] + w/2)
            bottom = max(bottom, link["labelY"] + h/2)
        points = link.get("points", [])
        if isinstance(points, list):
            for point in points:
                if isinstance(point, list) and len(point) == 2 and all(map(number, point)):
                    right = max(right, point[0])
                    bottom = max(bottom, point[1])
    view.setdefault("width", right + 28)
    view.setdefault("height", bottom + 28)


def anchor(box, side, fraction):
    dx, dy = VECTOR[side]
    x = fraction if dx == 0 else int(dx > 0)
    y = fraction if dy == 0 else int(dy > 0)
    return box["x"] + x * box["w"], box["y"] + y * box["h"]


def simplified(points):
    path = []
    for point in points:
        if path and point == path[-1]:
            continue
        while len(path) >= 2:
            a, b = path[-2:]
            if not ((a[0] == b[0] == point[0] and (b[1]-a[1])*(point[1]-b[1]) >= 0)
                    or (a[1] == b[1] == point[1] and (b[0]-a[0])*(point[0]-b[0]) >= 0)):
                break
            path.pop()
        path.append(point)
    # A route can approach its final stub from between the stub and the pin.
    # Drop that short retrace while retaining deliberate interior return tracks.
    for index in (1, -2):
        if len(path) < 3:
            break
        pin, stub, near = path[:3] if index == 1 else path[-1:-4:-1]
        if ((pin[0] == stub[0] == near[0] and min(pin[1], stub[1]) < near[1] < max(pin[1], stub[1]))
                or (pin[1] == stub[1] == near[1] and min(pin[0], stub[0]) < near[0] < max(pin[0], stub[0]))):
            del path[index]
    return path


def wire_obstacles(segments):
    for a, b in segments:
        dx, dy = b[0]-a[0], b[1]-a[1]
        # One rectangle is exact for orthogonal wiring. Split a manually drawn
        # diagonal to keep its bounding rectangle from blocking an entire panel.
        count = max(1, min(128, math.ceil(min(abs(dx), abs(dy))/6)))
        for i in range(count):
            u, v = i/count, (i+1)/count
            yield dict(x=a[0]+min(u*dx, v*dx)-1, y=a[1]+min(u*dy, v*dy)-1,
                       w=abs(dx)/count+2, h=abs(dy)/count+2)


def caption_site(a, b, size, side, view, obstacles):
    """Slide a caption along this segment; pick the nearest clear interval to its midpoint."""
    if a[0] != b[0] and a[1] != b[1]:
        dx, dy = b[0]-a[0], b[1]-a[1]
        length = math.hypot(dx, dy)
        nx, ny = -dy/length, dx/length
        w, h = size
        radius = (abs(nx)*w + abs(ny)*h)/2 + 10
        for fraction in (.5, .3, .7, .15, .85):
            x, y = a[0]+fraction*dx+side*nx*radius, a[1]+fraction*dy+side*ny*radius
            rect = dict(x=x-w/2, y=y-h/2, w=w, h=h)
            if (w/2+2 <= x <= view["width"]-w/2-2 and h/2+2 <= y <= view["height"]-h/2-2
                    and not any(collision(rect, obstacle, 2) for obstacle in obstacles)):
                return x, y
        return None
    horizontal = a[1] == b[1]
    axis = 0 if horizontal else 1
    across = 1 - axis
    width, height = size[axis], size[across]
    extent, cross_extent = (view["width"], view["height"]) if horizontal else (view["height"], view["width"])
    fixed = a[across] + side * (height/2 + 4)
    if fixed - height/2 < 2 or fixed + height/2 > cross_extent - 2:
        return None
    lo = max(min(a[axis], b[axis]), width/2 + 2)
    hi = min(max(a[axis], b[axis]), extent - width/2 - 2)
    if lo > hi:
        return None
    along, perp = ("x", "y") if horizontal else ("y", "x")
    along_len, perp_len = ("w", "h") if horizontal else ("h", "w")
    forbidden = []
    for rect in obstacles:
        if fixed + height/2 + 2 <= rect[perp] or fixed - height/2 - 2 >= rect[perp] + rect[perp_len]:
            continue
        left = rect[along] - width/2 - 2
        right = rect[along] + rect[along_len] + width/2 + 2
        if right > lo and left < hi:
            forbidden.append((left, right))
    middle = (a[axis] + b[axis])/2
    choices = []
    for left, right in sorted(forbidden):
        if left >= lo:
            choices.append(min(left, max(lo, middle)))
        lo = max(lo, right)
        if lo > hi:
            break
    if lo <= hi:
        choices.append(min(hi, max(lo, middle)))
    if choices:
        along_center = min(choices, key=lambda p: abs(p-middle))
        return (along_center, fixed) if horizontal else (fixed, along_center)


def position_labels(view, boxes, links, edges):
    blocked = []
    paths = {edge["id"]: path for edge, _, _, _, path, _ in
             exported_routes(view, {"edges": edges.values()})}
    segments = [(a,b) for path in paths.values() for a,b in zip(path,path[1:])]
    occupied = list(boxes.values())
    wire_boxes = list(wire_obstacles(segments))
    sizes = {}
    for key, link in links.items():
        w, h = label_size(edges[key]["label"])
        sizes[key] = w,h
        if "labelX" in link:
            occupied.append(dict(x=link["labelX"]-w/2,y=link["labelY"]-h/2,w=w,h=h))
    for key,link in links.items():
        if "labelX" in link:
            continue
        path, (w,h) = paths[key], sizes[key]
        choices = []
        obstacles = occupied + wire_boxes
        for a,b in zip(path,path[1:]):
            length = abs(a[0]-b[0])+abs(a[1]-b[1])
            if length == 0:
                continue
            for side in (-1, 1):
                site = caption_site(a, b, (w, h), side, view, obstacles)
                if site:
                    x, y = site
                    distance = abs(x - (a[0]+b[0])/2) + abs(y - (a[1]+b[1])/2)
                    choices.append(((-length, distance), x, y,
                                    dict(x=x-w/2, y=y-h/2, w=w, h=h)))
        if choices:
            _, x, y, rect = min(choices, key=lambda choice: choice[0])
            link.update(labelX=x, labelY=y)
            occupied.append(rect)
        else:
            blocked.append(key)
    return blocked


class Router:
    """A* over shared rectilinear tracks, with a cost for reusing occupied spans."""
    def __init__(self, xs, ys, boxes):
        self.x = sorted(set(xs))
        self.y = sorted(set(ys))
        self.xi = {v: i for i, v in enumerate(self.x)}
        self.yi = {v: i for i, v in enumerate(self.y)}
        self.obstacles = boxes
        self.used = defaultdict(int)
        self.neighbors = lru_cache(maxsize=None)(self._neighbors)

    def _neighbors(self, point):
        x, y = point
        i, j = self.xi[x], self.yi[y]
        neighbors = []
        for di, dj in VECTOR.values():
            k, l = i + di, j + dj
            if not (0 <= k < len(self.x) and 0 <= l < len(self.y)):
                continue
            dest = (self.x[k], self.y[l])
            if not any(crosses_box(point, dest, box) for box in self.obstacles):
                neighbors.append((dest, bool(di), abs(dest[0]-x) + abs(dest[1]-y)))
        return neighbors

    def find(self, start, end):
        first = (start, -1)
        best, prev = {first: 0}, {}
        queue = [(0, 0, first)]
        while queue:
            _, cost, state = heappop(queue)
            point, prior = state
            if cost != best[state]:
                continue
            if point == end:
                path = [point]
                while state in prev:
                    state = prev[state]
                    path.append(state[0])
                path.reverse()
                for a, b in zip(path, path[1:]):
                    self.used[tuple(sorted((a,b)))] += 1
                return path
            for dest, axis, distance in self.neighbors(point):
                occupied = self.used.get(tuple(sorted((point, dest))), 0)
                turning = 28 if prior != -1 and prior != axis else 0
                score = cost + distance * (1 + occupied * 7) + turning
                nxt = (dest, axis)
                if score >= best.get(nxt, float("inf")):
                    continue
                best[nxt], prev[nxt] = score, state
                estimate = abs(dest[0]-end[0]) + abs(dest[1]-end[1])
                heappush(queue, (score + estimate, score, nxt))
        raise ValueError(f"no free orthogonal route from {start} to {end}; adjust locked boxes or enlarge view")


def route(view, boxes, links, edges, returns, nodes, tracks):
    sides = defaultdict(list)
    for key, link in links.items():
        for node, prefix, side in endpoint_sides(edges[key], link, key in returns):
            link.setdefault(prefix+"Side", side)
            sides[(node, side)].append((link, prefix))
    for (node, _), group in sides.items():
        if nodes[node].get("symbol", "block") in ("decision", "state"):
            continue
        kept = [link.get(prefix+"Pos", .5) for link, prefix in group if prefix+"Pos" in link or "points" in link]
        for i, (link, prefix) in enumerate(group):
            field = prefix+"Pos"
            if field not in link and len(group) > 1 and "points" not in link:
                slots = [round(k/(len(group)+1), 4) for k in range(1, len(group)+1)]
                slot = min((v for v in slots if v not in kept), key=lambda v: abs(v-(i+1)/(len(group)+1)), default=.5)
                link[field] = slot
                kept.append(slot)
    W, H = view["width"], view["height"]
    xs, ys = [8, W-8], [8, H-8]
    for box in boxes.values():
        xs.extend([box["x"]-12, box["x"]+box["w"]+12,box["x"]+box["w"]+30])
        ys.extend([box["y"]-12, box["y"]+box["h"]+12,box["y"]+box["h"]+32])
    for y in tracks.values():
        if y >= H:
            raise ValueError("explicit canvas is too short for the return corridors")
        ys.append(y)
    plans = {}
    for key, link in links.items():
        if "points" in link:
            continue
        anchors, stubs = [], []
        for node, prefix in zip(endpoints(edges[key]), ("from","to")):
            side = link[prefix+"Side"]
            dot = anchor(boxes[node], side, link.get(prefix+"Pos",.5))
            dx, dy = VECTOR[side]
            stub = min(max(dot[0]+dx*16, 0),W), min(max(dot[1]+dy*16,0),H)
            xs.append(stub[0])
            ys.append(stub[1])
            anchors.append(dot)
            stubs.append(stub)
        plans[key] = anchors, stubs
    # Leave a small gap around unrelated objects including along shared boundaries.
    expanded = [dict(x=b["x"]-5, y=b["y"]-5, w=b["w"]+10, h=b["h"]+10) for b in boxes.values()]
    router = Router([x for x in xs if 0 <= x <= W], [y for y in ys if 0 <= y <= H], expanded)
    for key,(anchors, stubs) in plans.items():
        a,b = stubs
        stops = [a,b]
        if key in tracks:
            y = tracks[key]
            stops[1:1] = [(a[0],y),(b[0],y)]
        path = [anchors[0]]
        for start,end in zip(stops,stops[1:]):
            path.extend(router.find(start,end))
        path = simplified(path+[anchors[1]])
        links[key]["points"] = [list(p) for p in path[1:-1]]


def selected_records(items, key, allowed):
    if not isinstance(items, list):
        raise ValueError(f"expected a list of {key} references")
    result = {}
    for item in items:
        value = item.get(key) if isinstance(item,dict) else None
        if not isinstance(value,str) or value not in allowed or value in result:
            raise ValueError(f"unknown or repeated {key} {value!r}")
        result[value] = item
    return result


def layout(model, view_id, selection=None):
    model = deepcopy(model)
    errors = []
    if not isinstance(model,dict):
        raise ValueError("model must be an object")
    nodes, ports = check_nodes(model, errors)
    edges = check_edges(model, ports, errors)
    if errors:
        raise ValueError("\n".join(errors))
    views = model.setdefault("views",[])
    if not isinstance(views,list) or any(not isinstance(v,dict) for v in views):
        raise ValueError("views must be an array of objects")
    ids = [v.get("id") for v in views]
    if any(not isinstance(i, str) or not i.strip() for i in ids) or len(ids) != len(set(ids)):
        raise ValueError("each draft view needs a unique nonempty id")
    view = next((v for v in views if v.get("id")==view_id), None)
    if view is None:
        view = {"id":view_id,"title":model.get("title",view_id)}
        views.append(view)
    elif selection and "boxes" in view:
        raise ValueError("existing view has its own node selection; choose a new view id")
    view.setdefault("title",model.get("title",view_id))
    boxes = selected_records(view.setdefault("boxes",[{"node":n} for n in (selection or nodes)]),"node",nodes)
    if not boxes:
        raise ValueError("no visible nodes")
    candidates = [e for e in edges if all(n in boxes for n in endpoints(edges[e]))]
    links = selected_records(view.setdefault("links",[{"edge":e} for e in candidates]),"edge",candidates)
    # In a fully authored page, two specified sides and no waypoints denote
    # the exporter's native direct/elbow route. Recomputing it would change
    # the path under the user's hand-positioned caption (including inside frames).
    if ("width" in view and "height" in view
            and all(all(field in box for field in ("x", "y", "w", "h")) for box in boxes.values())
            and all("labelX" in link and "labelY" in link
                    and ("points" in link or ("fromSide" in link and "toSide" in link))
                    for link in links.values())):
        errors = check_model({**model, "views": [view]})
        if errors:
            raise ValueError("\n".join(errors))
        return model
    ranks, returns = layers(boxes, [edges[k] for k in links], nodes)
    extra_room = {}
    # Retry from the draft to preserve the author's coordinates and any other pages.
    for allowance in (24, 48, None):
        page = deepcopy(view)
        boxes = {b["node"]: b for b in page["boxes"]}
        links = {link["edge"]: link for link in page["links"]}
        tracks = return_tracks(links, edges, returns, extra_room)
        place(page, nodes, boxes, ranks, links, edges, returns, tracks, extra_room)
        current_page = {**model, "views": [page]}
        errors = check_model(current_page, require_routes=False)
        if errors:
            if extra_room:
                break
            raise ValueError("\n".join(errors))
        route(page, boxes, links, edges, returns, nodes, tracks)
        blocked = position_labels(page, boxes, links, edges)
        if not blocked:
            errors = check_model(current_page)
            if errors:
                raise ValueError("\n".join(errors))
            views[views.index(view)] = page
            return model
        if allowance is not None:
            extra_room.update(dict.fromkeys(blocked, allowance))
    raise ValueError(f"{view_id}: no clear space for label(s) {', '.join(blocked)}; "
                     "adjust the routes, labels or canvas")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--view", required=True)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--nodes", nargs="+", help="node ids to include in a new view")
    args = parser.parse_args()
    try:
        model = json.loads(args.input.read_text(encoding="utf-8-sig"))
        result = layout(model, args.view, args.nodes)
        encoded = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        handle = args.out.open("x", encoding="utf-8")
        try:
            with handle:
                handle.write(encoded)
        except OSError:
            args.out.unlink(missing_ok=True)
            raise
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    current_page = {**result, "views": [v for v in result["views"] if v["id"] == args.view]}
    for message in model_warnings(current_page):
        print(f"WARNING: {message}", file=sys.stderr)
    print(f"{args.out}: view {args.view}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
