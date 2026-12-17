"""Add a layered, orthogonal layout to one view and write a new model."""

import argparse
from bisect import bisect_left, bisect_right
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
from export_diagram import drawio_edge_parent, route as exported_routes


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


def position_labels(view, boxes, links, edges, *, nesting=None):
    blocked = []
    paths = {edge["id"]: path for edge, _, _, _, path, _ in
             exported_routes(view, {"edges": edges.values()})}
    segments = [(a,b) for path in paths.values() for a,b in zip(path,path[1:])]
    occupied = [] if nesting else list(boxes.values())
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
        if nesting:
            obstacles += nesting.obstacles(edges[key], captions=True)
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

    def reserve(self, a, b):
        # A line is two units wide. Penalize parallel runs with less than
        # four units of clear space, but prefer them to sharing a centerline.
        vertical = a[0] == b[0]
        tracks, center = (self.x, a[0]) if vertical else (self.y, a[1])
        for track in tracks[bisect_right(tracks, center-6):bisect_left(tracks, center+6)]:
            span = ((track, a[1]), (track, b[1])) if vertical else ((a[0], track), (b[0], track))
            self.used[tuple(sorted(span))] += 1 if track == center else .25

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
                    self.reserve(a, b)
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


def route(view, boxes, links, edges, returns, nodes, tracks, *, nesting=None):
    sides = defaultdict(list)
    for key, link in links.items():
        start, end = endpoints(edges[key])
        if (start == end and "points" not in link
                and nodes[start].get("symbol") in ("state", "decision")):
            # These symbols have only one attachment per side. Use adjacent
            # midpoints for a loop, keeping any side the author already chose.
            def adjacent(side):
                return "top" if side in ("left", "right") else "right"
            link.setdefault("fromSide", adjacent(link.get("toSide", "right")))
            link.setdefault("toSide", adjacent(link["fromSide"]))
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
    if nesting:
        for header in nesting.headers.values():
            ys.append(header["y"] + header["h"] + 8)
            xs.append(header["x"] + header["w"] + 8)
    for y in tracks.values():
        if y >= H:
            raise ValueError("explicit canvas is too short for the return corridors")
        ys.append(y)
    plans = {}
    canvas = dict(x=0, y=0, w=W, h=H)
    for key, link in links.items():
        if "points" in link:
            continue
        anchors, stubs = [], []
        pair = endpoints(edges[key])
        owner = drawio_edge_parent(nesting.ancestors, *pair) if nesting else None
        bounds = boxes[owner] if owner else canvas
        for idx, (node, prefix) in enumerate(zip(pair, ("from","to"))):
            side = link[prefix+"Side"]
            dot = anchor(boxes[node], side, link.get(prefix+"Pos",.5))
            dx, dy = VECTOR[side]
            if nesting and node in nesting.ancestors[pair[1-idx]]:
                dx, dy = -dx, -dy
            # Keep the escape segment inside the same bounds as its router.
            # A compact, manually positioned child may have less than 16 units
            # of clearance before the opposite side of a parent frame.
            x, y = bounds["x"], bounds["y"]
            right, bottom = x+bounds["w"], y+bounds["h"]
            if dx:
                clearance = right-dot[0] if dx > 0 else dot[0]-x
            else:
                clearance = bottom-dot[1] if dy > 0 else dot[1]-y
            length = min(16, max(0, clearance - (2 if owner else 0)))
            stub = dot[0]+dx*length, dot[1]+dy*length
            xs.append(stub[0])
            ys.append(stub[1])
            anchors.append(dot)
            stubs.append(stub)
        plans[key] = anchors, stubs, owner
    # Leave a small gap around unrelated objects including along shared boundaries.
    def router_for(obstacles, bounds):
        x, y = bounds["x"], bounds["y"]
        expanded = [dict(x=b["x"]-5, y=b["y"]-5, w=b["w"]+10, h=b["h"]+10) for b in obstacles]
        return Router([v for v in xs if x <= v <= x+bounds["w"]],
                      [v for v in ys if y <= v <= y+bounds["h"]], expanded)
    router = router_for(boxes.values(), canvas)
    shared_tracks = router.used
    nested_routers = {}
    for key,(anchors, stubs, owner) in plans.items():
        if nesting:
            start, end = endpoints(edges[key])
            context = (owner, frozenset(nesting.ancestors[start] + nesting.ancestors[end]))
            if context not in nested_routers:
                obstacles = nesting.obstacles(edges[key])
                nested_routers[context] = router_for(obstacles, boxes[owner] if owner else canvas)
                nested_routers[context].used = shared_tracks
            router = nested_routers[context]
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


class NestedBounds:
    """Visible ownership and the title regions that must remain clear."""
    def __init__(self, boxes, nodes, ancestors):
        self.boxes = boxes
        self.ancestors = ancestors
        frames = {parent for chain in ancestors.values() for parent in chain}
        self.headers = {}
        for name in frames:
            b = boxes[name]
            width, height = heading_size(nodes[name])
            self.headers[name] = dict(x=b["x"]+4, y=b["y"]+2, w=min(b["w"]-4, width), h=height)

    def obstacles(self, edge, *, captions=False):
        source, target = endpoints(edge)
        open_frames = set(self.ancestors[source] + self.ancestors[target])
        blocked = [box for name, box in self.boxes.items() if name not in open_frames]
        for name in open_frames:
            blocked.append(self.headers[name])
            if captions:
                # A label attached to a cross-boundary wire must not straddle the frame.
                b = self.boxes[name]
                x, y, w, h = (b[k] for k in ("x", "y", "w", "h"))
                blocked.extend([dict(x=x, y=y, w=w, h=1), dict(x=x, y=y+h-1, w=w, h=1),
                                dict(x=x, y=y, w=1, h=h), dict(x=x+w-1, y=y, w=1, h=h)])
        return blocked


def heading_size(node):
    width, height = label_size(node["label"])
    return math.ceil(width*16/13)+8, math.ceil(height*16/13)+4


def visible_ancestors(boxes, nodes):
    result = {}
    for name in boxes:
        chain = []
        parent = nodes[name].get("parent")
        while parent is not None:
            if parent in boxes:
                chain.append(parent)
            parent = nodes[parent].get("parent")
        result[name] = chain
    return result


def visible_children(ancestors):
    children = defaultdict(list)
    for name, chain in ancestors.items():
        children[chain[0] if chain else None].append(name)
    return children


def place_nested(view, boxes, links, edges, nodes, ancestors, extra_room, stack_groups=False):
    """Lay out siblings at each level using edges projected to that level."""
    children = visible_children(ancestors)
    buckets = defaultdict(dict)
    margins = defaultdict(lambda: dict.fromkeys(VECTOR, 0))
    for key in links:
        source, target = endpoints(edges[key])
        owner = drawio_edge_parent(ancestors, source, target)
        if owner in (source, target):
            # Give a frame port an inside gutter for the incoming/outgoing name.
            fields = ("fromSide", "toSide", "left") if owner == source else ("toSide", "fromSide", "right")
            port_side, peer_side, default = fields
            side = links[key].setdefault(port_side, default)
            if not isinstance(side, str) or side not in VECTOR:
                raise ValueError(f"{key}: unknown side {side}")
            links[key].setdefault(peer_side, side)
            width, height = label_size(edges[key]["label"])
            margins[owner][side] = max(margins[owner][side], width if side in ("left", "right") else height)
            continue
        def member(name):
            path = [name, *ancestors[name]]
            return path[-1] if owner is None else path[path.index(owner)-1]
        a, b = member(source), member(target)
        if a != b:
            buckets[owner][key] = {**edges[key], "source": a+".out", "target": b+".in"}
    # Pins with external peers still consume room on a leaf inside a compound block.
    if extra_room:
        counts = defaultdict(int)
        for key, link in links.items():
            back = edges[key]["kind"].lower() in ("feedback", "backpressure")
            for n, _, side in endpoint_sides(edges[key], link, back):
                counts[n, side] += 1
        for key in extra_room:
            edge = edges[key]
            w, h = label_size(edge["label"])
            for n, _, side in endpoint_sides(edge, links[key], edge["kind"].lower() in ("feedback","backpressure")):
                axis, pitch = ("h", h) if side in ("left","right") else ("w", w)
                if counts[n, side] > 1:
                    boxes[n][axis] = max(boxes[n].get(axis, 0), (counts[n, side]+1)*(pitch+12))
    owners = sorted((o for o in children if o is not None), key=lambda o: len(ancestors[o]), reverse=True)
    for owner in [*owners, None]:
        peers = {n: boxes[n] for n in children[owner]}
        projected = buckets[owner]
        ranks, returns = layers(peers, projected.values(), nodes)
        if stack_groups and len(ranks) > 2:
            # Cross-links can serialize parallel subsystems into a very wide row.
            # Keep the original order within the two proposed columns.
            order = [name for rank in ranks for name in rank]
            groups = [name for name in order if name in children]
            leaves = [name for name in order if name not in children]
            if len(groups) >= 2 and leaves:
                ranks = [leaves, groups]
                for key, edge in projected.items():
                    start, end = endpoints(edge)
                    if start in children or end not in children:
                        returns.add(key)
        local = {}
        place(local, nodes, peers, ranks, {k: {} for k in projected}, projected, returns, {}, extra_room)
        if owner is not None:
            width, height = heading_size(nodes[owner])
            padding = margins[owner]
            for box in peers.values():
                box["x"] += padding["left"]
                box["y"] += height + padding["top"]
            frame = boxes[owner]
            frame["w"] = max(frame.get("w", 0), width+12, local["width"]+padding["left"]+padding["right"])
            frame["h"] = max(frame.get("h", 0), height+local["height"]+padding["top"]+padding["bottom"])
        else:
            view.setdefault("width", local["width"])
            view.setdefault("height", local["height"])
    # Local coordinates stay independent of the number of intervening levels.
    for name in sorted(boxes, key=lambda n: len(ancestors[n])):
        if ancestors[name]:
            parent = boxes[ancestors[name][0]]
            boxes[name]["x"] += parent["x"]
            boxes[name]["y"] += parent["y"]


def has_fixed_routing(links):
    return any(link.get("points", []) != [] or "labelX" in link or "labelY" in link
               for link in links.values())


def layout_nested(model, view, boxes, links, edges, nodes, ancestors, extra_room, stack_groups=False):
    positioned = [b for b in boxes.values() if "x" in b or "y" in b]
    if positioned:
        if not all(all(number(b.get(k)) for k in ("x","y","w","h")) for b in boxes.values()):
            raise ValueError(f"{view['id']}: nested layout needs a blank draft or complete x/y/w/h for every visible box; keep the original and complete or unlock the positions in a copy")
        view.setdefault("width", max(b["x"]+b["w"] for b in positioned)+28)
        view.setdefault("height", max(b["y"]+b["h"] for b in positioned)+28)
    else:
        if has_fixed_routing(links):
            raise ValueError(f"{view['id']}: absolute waypoints and labels require positioned boxes in a nested view")
        for name, box in boxes.items():
            if any(k in box and not (number(box[k]) and box[k] > 0) for k in ("w", "h")):
                raise ValueError(f"{name}: invalid box size")
        place_nested(view, boxes, links, edges, nodes, ancestors, extra_room, stack_groups)
    partial = {**model, "views":[view]}
    issues = check_model(partial, require_routes=False)
    if issues:
        raise ValueError("\n".join(issues))
    bounds = NestedBounds(boxes, nodes, ancestors)
    if positioned:
        # Keep existing elbows when clear or tied to an authored caption. Two
        # locked sides by themselves must still permit routing around a blocker.
        for key, link in links.items():
            if "points" in link or "fromSide" not in link or "toSide" not in link:
                continue
            source, target = endpoints(edges[key])
            if source == target and link["fromSide"] == link["toSide"] and "labelX" not in link:
                # Allocate distinct port slots before constructing a same-side feedback loop.
                continue
            path = next(exported_routes({**view, "links": [link]}, {"edges": [edges[key]]}))[4]
            obstacles = bounds.obstacles(edges[key])
            if "labelX" in link or not any(crosses_box(a, b, box) for a, b in zip(path, path[1:])
                                           for box in obstacles):
                link["points"] = [list(p) for p in path[1:-1]]
    returns = {k for k in links if edges[k]["kind"].lower() in ("feedback","backpressure")}
    if extra_room:
        # A control wire or self-loop can close a cycle even without a feedback
        # tag. If its caption did not fit, retry it on the return side.
        _, cycles = layers(boxes, (edges[k] for k in links), nodes)
        returns.update(cycles.intersection(extra_room))
    route(view, boxes, links, edges, returns, nodes, {}, nesting=bounds)
    blocked = position_labels(view, boxes, links, edges, nesting=bounds)
    if not blocked:
        issues = check_model(partial) or model_warnings(partial)
        if issues:
            raise ValueError("\n".join(issues))
    return blocked


def nested_candidate(model, view, edges, nodes, ancestors, *, stack_groups=False):
    extra_room = {}
    for allowance in (24, 60, None):
        page = deepcopy(view)
        boxes = {b["node"]: b for b in page["boxes"]}
        links = {link["edge"]: link for link in page["links"]}
        blocked = layout_nested(model, page, boxes, links, edges, nodes, ancestors, extra_room, stack_groups)
        if not blocked:
            return page
        if allowance is None or any("x" in b for b in view["boxes"]):
            break
        extra_room.update(dict.fromkeys(blocked, allowance))
    raise ValueError(f"{view['id']}: no clear caption site for {', '.join(blocked)}; adjust local positions and route in a copy")


def nested_page(model, view, edges, nodes, ancestors):
    if any("x" in b or "y" in b for b in view["boxes"]):
        return nested_candidate(model, view, edges, nodes, ancestors)
    # Only siblings containing two groups and a leaf can be rearranged.
    children = visible_children(ancestors)
    if not any(2 <= sum(n in children for n in peers) < len(peers) for peers in children.values()):
        return nested_candidate(model, view, edges, nodes, ancestors)
    try:
        page = nested_candidate(model, view, edges, nodes, ancestors)
    except ValueError as first_error:
        # A fixed canvas can be wide enough for stacked groups but not a row.
        # Both attempts honor the original dimensions and routing constraints.
        try:
            return nested_candidate(model, view, edges, nodes, ancestors, stack_groups=True)
        except ValueError:
            raise first_error from None
    if "width" in view or "height" in view or page["width"] <= 2 * page["height"]:
        return page
    try:
        alternative = nested_candidate(model, view, edges, nodes, ancestors, stack_groups=True)
    except ValueError:
        # The original layout already passed all routing and caption checks.
        return page

    def wire_length(candidate):
        return sum(math.dist(a, b) for _, _, _, _, path, _ in exported_routes(candidate, model)
                   for a, b in zip(path, path[1:]))

    if (max(alternative["width"], alternative["height"]) < page["width"]
            and alternative["width"] * alternative["height"] <= page["width"] * page["height"]
            and wire_length(alternative) <= wire_length(page)):
        return alternative
    return page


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
    fixed_page = ("width" in view and "height" in view
                  and all(all(field in box for field in ("x", "y", "w", "h")) for box in boxes.values()))
    if fixed_page and all(
        "labelX" in link and "labelY" in link
        and ("points" in link or ("fromSide" in link and "toSide" in link))
        for link in links.values()
    ):
        errors = check_model({**model, "views": [view]})
        if errors:
            raise ValueError("\n".join(errors))
        return model
    # Only infer grouping for blank drafts. Older drawings may deliberately
    # put a magnified detail outside its parent, or lock individual waypoints.
    ancestors = visible_ancestors(boxes, nodes)
    has_hierarchy = any(ancestors.values())
    positioned = any("x" in box or "y" in box for box in boxes.values())
    if not positioned and not has_fixed_routing(links):
        # An empty bend list on a blank draft must not lock the default pins
        # or suppress routing. On authored pages it can mean a direct wire.
        for link in links.values():
            link.pop("points", None)
        if has_hierarchy:
            view.setdefault("nativeGroups", True)
    if has_hierarchy and view.get("nativeGroups") is True:
        views[views.index(view)] = nested_page(model, view, edges, nodes, ancestors)
        return model
    if fixed_page:
        # Some pages mix finished feedback paths with unlabeled data paths.
        # Keep the native elbow under each authored caption when filling gaps.
        for link in links.values():
            if all(field in link for field in ("fromSide", "toSide", "labelX", "labelY")):
                link.setdefault("points", [])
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
