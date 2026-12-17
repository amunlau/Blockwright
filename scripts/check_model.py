"""Check a Blockwright graph and its views without running an exporter."""

import argparse
import json
import math
from pathlib import Path
import re
import sys

from palette import ROLE_COLORS
from export_diagram import box_layers, drawio_ancestors, route

def string(value):
    return isinstance(value, str) and bool(value.strip())


def number(value):
    return type(value) in (int, float) and abs(value) <= sys.float_info.max and math.isfinite(value)


def records(owner, key, path, errors, required=True):
    value = owner.get(key, [] if not required else None)
    if not isinstance(value, list):
        errors.append(f"{path}.{key}: expected an array")
        return
    for index, item in enumerate(value):
        if not isinstance(item, dict):
            errors.append(f"{path}.{key}[{index}]: expected an object")
        else:
            yield item, f"{path}.{key}[{index}]"


def register(obj, key, path, table, errors, dotted=False):
    name = obj.get(key)
    if not string(name) or name.strip() != name or (dotted and "." in name):
        errors.append(f"{path}.{key}: invalid identifier {name!r}")
        return None
    if name in table:
        errors.append(f"{path}.{key}: duplicate {name!r}")
        return None
    table[name] = obj
    return name


def require_text(obj, field, path, errors):
    if not string(obj.get(field)):
        errors.append(f"{path}.{field}: expected non-empty text")


def check_evidence(obj, path, errors):
    if "evidence" not in obj:
        return
    evidence = obj["evidence"]
    if not isinstance(evidence, dict):
        errors.append(f"{path}.evidence: expected a field-to-record object")
        return
    for field, item in evidence.items():
        where = f"{path}.evidence[{field!r}]"
        if not string(field) or not isinstance(item, dict):
            errors.append(f"{where}: expected a named fact and an evidence record")
            continue
        status = item.get("status")
        if status not in ("source", "design", "unknown"):
            errors.append(f"{where}.status: expected source, design or unknown")
        elif status == "source" and not string(item.get("ref")):
            errors.append(f"{where}.ref: source evidence needs a locator")
        elif status == "design" and not (string(item.get("ref")) or string(item.get("note"))):
            errors.append(f"{where}: design evidence needs a decision reference or a note")
        elif status == "unknown":
            if field == "*":
                errors.append(f"{where}: name the particular unknown fact")
            elif field in obj and obj[field] is not None:
                errors.append(f"{where}: omit the value of an unknown fact or set it to null")
            if not string(item.get("note")):
                errors.append(f"{where}.note: describe the missing evidence")
        if status in ("source", "design") and field != "*" and field not in obj:
            errors.append(f"{where}: evidence names a missing field")


def check_hierarchy(nodes, errors):
    parents = {}
    for name, node in nodes.items():
        parent = node.get("parent")
        if parent is None:
            continue
        if not string(parent) or parent not in nodes:
            errors.append(f"node {name!r}: unknown parent {parent!r}")
        else:
            parents[name] = parent
    containers = set(parents.values())
    for name, node in nodes.items():
        if "frameLine" in node and name not in containers:
            errors.append(f"node {name!r}.frameLine: only a container with children may set a frame line")
    finished = set()
    for name in parents:
        current = name
        seen = {}
        while current in parents and current not in finished:
            if current in seen:
                cycle = list(seen)[seen[current]:] + [current]
                errors.append("node parent cycle: " + " -> ".join(cycle))
                break
            seen[current] = len(seen)
            current = parents[current]
        finished.update(seen)


def check_nodes(model, errors):
    nodes, endpoints = {}, {}
    for node, path in records(model, "nodes", "model", errors):
        name = register(node, "id", path, nodes, errors, dotted=True)
        require_text(node, "label", path, errors)
        if "colorRole" in node and (not string(node["colorRole"]) or node["colorRole"] not in ROLE_COLORS):
            errors.append(f"{path}.colorRole: choose one of {', '.join(ROLE_COLORS)}")
        if "fill" in node and not (isinstance(node["fill"], str) and
                                   re.fullmatch(r"#[0-9A-Fa-f]{6}",node["fill"])):
            errors.append(f"{path}.fill: use an RGB hex color such as #D6E8B2")
        if "frameLine" in node and node["frameLine"] not in ("solid", "dashed"):
            errors.append(f"{path}.frameLine: choose 'solid' or 'dashed'")
        if node.get("symbol","block") not in ("block", "decision", "state"):
            errors.append(f"{path}.symbol: choose block, decision or state")
        check_evidence(node, path, errors)
        local = {}
        for port, p in records(node, "ports", path, errors):
            port_id = register(port, "id", p, local, errors, dotted=True)
            if port.get("direction") not in ("in", "out", "inout"):
                errors.append(f"{p}.direction: expected in, out or inout")
            if "fanIn" in port and (port["fanIn"] != "messages" or port.get("direction") != "in"):
                errors.append(f"{p}.fanIn: use 'messages' on a logical input queue or service only")
            width = port.get("width")
            if width is not None and (type(width) is not int or width <= 0):
                errors.append(f"{p}.width: expected a positive integer")
            if port.get("width_expr") is not None and not string(port["width_expr"]):
                errors.append(f"{p}.width_expr: expected a non-empty parameter expression")
            if port.get("protocol") is not None and not string(port["protocol"]):
                errors.append(f"{p}.protocol: expected non-empty text")
            check_evidence(port, p, errors)
            if name and port_id:
                endpoints[f"{name}.{port_id}"] = port
    check_hierarchy(nodes, errors)
    return nodes, endpoints


def check_edges(model, ports, errors):
    edges, input_drivers = {}, {}
    for edge, path in records(model, "edges", "model", errors):
        register(edge, "id", path, edges, errors)
        for field in ("label", "kind"):
            require_text(edge, field, path, errors)
        direction = edge.get("direction", "forward")
        if direction not in ("forward", "both"):
            errors.append(f"{path}.direction: choose 'forward' or 'both'")
        kind = edge.get("kind")
        if string(kind) and kind.strip().lower() in ("bidirectional", "duplex") and direction != "both":
            errors.append(f"{path}: {kind!r} requires direction='both' and two inout ports; "
                          "for independent one-way channels use separate edges")
        check_evidence(edge, path, errors)
        for field in ("source", "target"):
            ref = edge.get(field)
            if not string(ref) or ref not in ports:
                errors.append(f"{path}.{field}: unknown node.port {ref!r}")
        source, target = edge.get("source"), edge.get("target")
        if not all(string(ref) and ref in ports for ref in (source, target)):
            continue
        if source == target:
            errors.append(f"{path}: identical endpoints {source!r}")
        a, b = ports[source], ports[target]
        if direction == "both" and (a.get("direction") != "inout" or b.get("direction") != "inout"):
            errors.append(f"{path}: direction='both' requires inout ports on both ends")
        elif a.get("direction") == "in" or b.get("direction") == "out":
            errors.append(f"{path}: illegal port direction {source} -> {target}")
        if b.get("fanIn") == "messages" and edge.get("kind") not in ("message", "request", "reply", "event"):
            errors.append(f"{path}: message fan-in expects kind message, request, reply or event")
        if b.get("direction") == "in" and b.get("fanIn") != "messages":
            if target in input_drivers:
                errors.append(f"{path}: input {target!r} already connected by {input_drivers[target]}")
            else:
                input_drivers[target] = path
        for key in ("width", "protocol"):
            if a.get(key) is not None and b.get(key) is not None and a[key] != b[key]:
                errors.append(f"{path}: incompatible {key} at {source} and {target}; represent any adapter explicitly")
    return edges


def check_views(model, nodes, edges, errors, require_routes):
    from explain_view import validate_explanation
    views = {}
    hierarchy_valid = not errors
    for view, path in records(model, "views", "model", errors):
        register(view, "id", path, views, errors)
        require_text(view, "title", path, errors)
        if "nativeGroups" in view and type(view["nativeGroups"]) is not bool:
            errors.append(f"{path}.nativeGroups: expected a boolean")
        width, height = view.get("width"), view.get("height")
        bounded = all(number(v) and v > 0 for v in (width, height))
        if not bounded:
            errors.append(f"{path}: canvas width and height must be positive finite numbers")
        boxes, links = {}, {}
        before_boxes = len(errors)
        for box, p in records(view, "boxes", path, errors):
            name = register(box, "node", p, boxes, errors)
            if name and name not in nodes:
                errors.append(f"{p}.node: unknown node {name!r}")
            x, y, w, h = (box.get(k) for k in ("x", "y", "w", "h"))
            if not all(number(v) for v in (x, y, w, h)) or w <= 0 or h <= 0:
                errors.append(f"{p}: expected finite x, y and positive w, h")
            elif bounded and (x < 0 or y < 0 or x + w > width or y + h > height):
                errors.append(f"{p}: box extends outside canvas")
        if not boxes:
            errors.append(f"{path}.boxes: expected at least one node")
        containers = set()
        if hierarchy_valid and boxes.keys() <= nodes.keys():
            frames, _ = box_layers({"boxes": list(boxes.values())}, nodes)
            containers = {box["node"] for box in frames}
            if view.get("nativeGroups") is True and len(errors) == before_boxes:
                # A separate callout can skip a level, but a visible parent in a
                # grouped composition must actually enclose its visible children.
                chains = drawio_ancestors(boxes, nodes)
                for name, chain in chains.items():
                    parent = nodes[name].get("parent")
                    while parent is not None and parent not in boxes:
                        parent = nodes[parent].get("parent")
                    if parent is not None and (not chain or chain[0] != parent):
                        errors.append(f"{path}: {name!r} must fit inside its visible parent {parent!r}")
        for link, p in records(view, "links", path, errors):
            ref = register(link, "edge", p, links, errors)
            if ref and ref not in edges:
                errors.append(f"{p}.edge: unknown edge {ref!r}")
            if ref in edges:
                for key in ("source", "target"):
                    endpoint = edges[ref].get(key)
                    if string(endpoint) and endpoint.split(".", 1)[0] not in boxes:
                        errors.append(f"{p}: {key} node for {endpoint!r} has no box in this view")
                    if string(endpoint):
                        name = endpoint.split(".", 1)[0]
                        node = nodes.get(name, {})
                        field = "fromPos" if key == "source" else "toPos"
                        if (name not in containers and node.get("symbol","block") in ("decision","state")
                                and link.get(field,.5) != .5):
                            errors.append(f"{p}.{field}: use a cardinal midpoint for decision and state shapes")
            for key in ("fromSide", "toSide"):
                if key in link and link[key] not in ("left", "right", "top", "bottom"):
                    errors.append(f"{p}.{key}: unknown side")
            for key in ("fromPos", "toPos"):
                if key in link and (not number(link[key]) or not 0 <= link[key] <= 1):
                    errors.append(f"{p}.{key}: expected position in [0, 1] along the side")
            if "labelX" in link or "labelY" in link:
                lx, ly = link.get("labelX"), link.get("labelY")
                if not number(lx) or not number(ly):
                    errors.append(f"{p}: give both labelX and labelY as finite coordinates")
                elif bounded and not (0 <= lx <= width and 0 <= ly <= height):
                    errors.append(f"{p}: label center is outside canvas")
            points = link.get("points", [])
            if not isinstance(points, list):
                errors.append(f"{p}.points: expected an array of [x, y]")
                continue
            for i, point in enumerate(points):
                if not isinstance(point, list) or len(point) != 2 or not all(number(v) for v in point):
                    errors.append(f"{p}.points[{i}]: expected finite [x, y]")
                elif bounded and not (0 <= point[0] <= width and 0 <= point[1] <= height):
                    errors.append(f"{p}.points[{i}]: waypoint is outside canvas")
        errors.extend(f"{path}.{message}" for message in validate_explanation(view, links))
        if require_routes and not errors:
            try:
                # The exporter rejects coincident pins unless the route has a visible segment.
                for _ in route(view, model):
                    pass
            except ValueError as exc:
                errors.append(f"{path}: {exc}")
    if not views:
        errors.append("model.views: at least one view is required")


def check_model(model, *, require_routes=True):
    """Return fatal errors. Empty means graph and view checks passed."""
    errors = []
    if not isinstance(model, dict):
        return ["model: expected an object"]
    require_text(model, "title", "model", errors)
    check_evidence(model, "model", errors)
    nodes, ports = check_nodes(model, errors)
    if not nodes:
        errors.append("model.nodes: at least one node is required")
    edges = check_edges(model, ports, errors)
    check_views(model, nodes, edges, errors, require_routes)
    return errors


def crosses_box(a, b, box):
    """Return whether a nonzero segment passes through the open box interior."""
    x, y, w, h = (box[k] for k in ("x", "y", "w", "h"))
    if a[0] == b[0]:
        return x < a[0] < x + w and max(min(a[1], b[1]), y) < min(max(a[1], b[1]), y + h)
    if a[1] == b[1]:
        return y < a[1] < y + h and max(min(a[0], b[0]), x) < min(max(a[0], b[0]), x + w)

    # A point on the line is a + t * (b - a). Both open coordinate intervals
    # must overlap over a nonzero part of the segment (0 <= t <= 1).
    dx, dy = b[0] - a[0], b[1] - a[1]
    x_enter, x_leave = sorted(((x - a[0]) / dx, (x + w - a[0]) / dx))
    y_enter, y_leave = sorted(((y - a[1]) / dy, (y + h - a[1]) / dy))
    return max(0, x_enter, y_enter) < min(1, x_leave, y_leave)


def crosses_shape(a, b, box, symbol):
    if a == b:
        return False
    if symbol == "block":
        return crosses_box(a, b, box)

    # In centered coordinates the ellipse is a unit circle and the diamond
    # is |x| + |y| < 1. Its two diagonals provide axes for a square test.
    (x, y), (u, v) = [
        (2 * (px - box["x"]) / box["w"] - 1, 2 * (py - box["y"]) / box["h"] - 1)
        for px, py in (a, b)
    ]
    # A fractional pin coordinate can normalize to 0.9999999999999998.
    # Leave only a rounding tolerance at the open boundary, in unit space.
    limit = 1 - 1e-12
    if symbol == "decision":
        return crosses_box((x + y, x - y), (u + v, u - v),
                           dict(x=-limit, y=-limit, w=2*limit, h=2*limit))
    dx, dy = u - x, v - y
    length = math.hypot(dx, dy)
    if not length:
        return math.hypot(x, y) < limit
    dx, dy = dx / length, dy / length
    nearest = min(length, max(0, -(x * dx + y * dy)))
    return math.hypot(x + nearest * dx, y + nearest * dy) < limit


def model_warnings(model):
    """Inspect independent boxes and the paths drawn by the exporters."""
    if check_model(model):
        return []
    parents = {n["id"]: n.get("parent") for n in model["nodes"]}
    nodes = {n["id"]: n for n in model["nodes"]}
    warnings = []
    for view in model["views"]:
        boxes = view["boxes"]
        # A detached detail can have a logical parent elsewhere on the page.
        # Only enclosures on this view may overlap the child or its wires.
        chains = drawio_ancestors({b["node"]: b for b in boxes}, nodes)
        ancestors = {name: set(chain) for name, chain in chains.items()}
        frames, _ = box_layers(view, nodes)
        containers = {b["node"] for b in frames}
        for i, a in enumerate(boxes):
            for b in boxes[i + 1:]:
                na, nb = a["node"], b["node"]
                if na in ancestors[nb] or nb in ancestors[na]:
                    continue
                if (max(a["x"], b["x"]) < min(a["x"] + a["w"], b["x"] + b["w"])
                        and max(a["y"], b["y"]) < min(a["y"] + a["h"], b["y"] + b["h"])):
                    relationship = "sibling" if parents[na] == parents[nb] else "unrelated"
                    warnings.append(f"{view['id']}: {relationship} boxes overlap: {na}, {nb}")
        for edge, start, end, _, path, _ in route(view, model):
            excluded = ancestors[start] | ancestors[end]
            for box in boxes:
                name = box["node"]
                if name in excluded or (name in (start, end) and name in containers):
                    continue
                symbol = "block" if name in containers else nodes[name].get("symbol", "block")
                if any(crosses_shape(a, b, box, symbol) for a, b in zip(path, path[1:])):
                    warnings.append(f"{view['id']}: route for {edge['id']} crosses box {name}")
    return warnings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("--strict-layout", action="store_true",
                        help="fail on unintended box overlaps or routes crossing shapes")
    args = parser.parse_args()
    try:
        model = json.loads(args.model.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    errors = check_model(model)
    for error in errors:
        print(f"ERROR: {error}", file=sys.stderr)
    if errors:
        return 1
    warnings = model_warnings(model)
    for warning in warnings:
        print(f"WARNING: {warning}", file=sys.stderr)
    if args.strict_layout and warnings:
        return 1
    print(f"OK: {len(model['nodes'])} nodes, {len(model['edges'])} edges, {len(model['views'])} views")
    return 0


if __name__ == "__main__":
    sys.exit(main())
