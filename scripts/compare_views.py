"""Compare one architecture view before and after a layout or content revision."""
import argparse
import json
import math
from pathlib import Path

from check_model import check_model
from export_diagram import route


def design_fields(record, *excluded):
    return {key: value for key, value in record.items()
            if key not in ("id", "evidence", "fill", "colorRole") and key not in excluded}


def snapshot(model, view_id):
    errors = check_model(model)
    if errors:
        raise ValueError("\n".join(errors))
    view = next((v for v in model["views"] if v["id"] == view_id), None)
    if view is None:
        raise ValueError(f"Unknown view: {view_id}")
    nodes = {n["id"]: n for n in model["nodes"]}
    inventory = {("node", name) for name in nodes}
    inventory.update(("edge", edge["id"]) for edge in model["edges"])
    inventory.update(("port", name+"."+port["id"])
                     for name, node in nodes.items() for port in node["ports"])
    facts = {}
    for box in view["boxes"]:
        name = box["node"]
        node = nodes[name]
        fields = design_fields(node, "ports", "frameLine")
        fields.setdefault("symbol", "block")
        # A hidden intermediate instance can move an unchanged leaf into a
        # different visible group. Compare its model ancestry across both views.
        ancestors = []
        parent = node.get("parent")
        while parent is not None:
            ancestors.append(parent)
            parent = nodes[parent].get("parent")
        if len(ancestors) > 1:
            fields["parent"] = ancestors
        facts["node", name] = fields
        for port in node["ports"]:
            facts["port", name+"."+port["id"]] = design_fields(port)
    lengths = []
    for edge, _, _, _, path, _ in route(view, model):
        fields = design_fields(edge)
        fields.setdefault("direction", "forward")
        facts["edge", edge["id"]] = fields
        lengths.append(sum(math.dist(a, b) for a, b in zip(path, path[1:])))
    metrics = dict(nodes=len(view["boxes"]), edges=len(view["links"]), width=view["width"],
                   height=view["height"], area=view["width"]*view["height"],
                   wire_length=sum(lengths), longest_route=max(lengths, default=0))
    return facts, metrics, inventory


def same_fact(old, new):
    # JSON booleans are distinct from numbers, including inside structured parameters.
    if isinstance(old, bool) or isinstance(new, bool):
        return old is new
    if isinstance(old, dict) and isinstance(new, dict):
        return old.keys() == new.keys() and all(same_fact(old[k], new[k]) for k in old)
    if isinstance(old, list) and isinstance(new, list):
        return len(old) == len(new) and all(same_fact(a, b) for a, b in zip(old, new))
    return old == new


def changes(before, after, inventory):
    removed_or_changed = []
    for (kind, name), fields in sorted(before.items()):
        current = after.get((kind, name))
        if current is None:
            where = "view (still in model)" if (kind, name) in inventory else "model"
            removed_or_changed.append(f"{kind} {name}: removed from {where}")
            continue
        for field in sorted(current.keys() | fields.keys()):
            if field in fields and field in current and same_fact(fields[field], current[field]):
                continue
            old = repr(fields[field]) if field in fields else "<absent>"
            new = repr(current[field]) if field in current else "<absent>"
            removed_or_changed.append(f"{kind} {name}.{field}: {old} -> {new}")
    return removed_or_changed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--view", required=True)
    args = parser.parse_args()
    try:
        results = [snapshot(json.loads(p.read_text(encoding="utf-8-sig")), args.view)
                   for p in (args.before, args.after)]
    except (OSError, ValueError) as error:
        parser.exit(2, f"compare_views: {error}\n")
    (before, first, _), (after, second, inventory) = results
    delta = changes(before, after, inventory)
    for name in first:
        print(f"{name}: {first[name]:g} -> {second[name]:g}")
    for kind, name in sorted(after.keys() - before.keys()):
        print(f"added {kind}: {name}")
    for note in delta:
        print(note)
    return int(bool(delta))


if __name__ == "__main__":
    raise SystemExit(main())
