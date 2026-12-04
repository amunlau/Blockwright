"""Write an editable reading guide from the same view and edges used by the drawing."""
import argparse
import json
from pathlib import Path
import sys


def validate_explanation(view, visible):
    guide = view.get("explanation")
    if guide is None:
        return []
    nonempty = lambda value: isinstance(value, str) and bool(value.strip())
    if not isinstance(guide, dict) or not nonempty(guide.get("question")):
        return ["explanation.question: give the question this view answers"]
    steps = guide.get("steps")
    if not isinstance(steps, list) or not steps:
        return ["explanation.steps: supply at least one reading step"]
    errors = []
    for i, step in enumerate(steps):
        prefix = f"explanation.steps[{i}]"
        if not isinstance(step, dict) or not nonempty(step.get("text")):
            errors.append(prefix + ": give the engineering explanation")
            continue
        edges = step.get("edges")
        if not isinstance(edges, list) or any(not nonempty(e) or e not in visible for e in edges):
            errors.append(prefix + ".edges: cite only visible edge IDs")
    if "boundary" in guide and not nonempty(guide["boundary"]):
        errors.append("explanation.boundary: give a nonempty scope statement")
    return errors


def view_notes(model, view):
    guide = view.get("explanation")
    if not guide:
        return ""
    edges = {e["id"]: e for e in model["edges"]}
    def endpoints(key):
        edge = edges[key]
        arrow = "↔" if edge.get("direction") == "both" else "→"
        return f"{edge['source']} {arrow} {edge['target']}"
    lines = [guide["question"], ""]
    for i, step in enumerate(guide["steps"], 1):
        lines.append(f"{i}. {step['text']}")
        if step["edges"]:
            lines.append("   " + " / ".join(endpoints(e) for e in step["edges"]))
    if guide.get("boundary"):
        lines.extend(["", guide["boundary"]])
    return "\n".join(lines)


def main():
    from check_model import check_model
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("model", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    model = json.loads(args.model.read_text(encoding="utf-8-sig"))
    issues = check_model(model)
    if issues:
        raise ValueError("\n".join(issues))
    pages = []
    for view in model["views"]:
        notes = view_notes(model, view)
        if not notes:
            raise ValueError(f"Add an explanation to view {view['id']}")
        pages.append(f"## {view['title']}\n\n{notes}")
    document = f"# {model['title']}\n\n" + "\n\n".join(pages) + "\n"
    with args.output.open("x", encoding="utf-8") as out:
        out.write(document)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        sys.exit(f"explanation: {exc}")
