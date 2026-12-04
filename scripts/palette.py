"""Default fills for editable engineering diagrams, with dark text and outlines."""
import hashlib
import re


SWATCHES = {
    "gray": "#D8D8D8", "blush": "#FCEEE6", "yellow": "#FFF2CC",
    "amber": "#FFE391", "green": "#D9F2D0", "blue": "#B3E5F9",
    "peach": "#FAE2D6", "apricot": "#F5C3A9", "orange": "#F09C70",
    "purple": "#ECD3FA", "ink": "#20282E", "line": "#374049", "white": "#FFFFFF",
}

# Keep the same functional role recognizable across views of a design.
ROLE_COLORS = {
    "control": SWATCHES["orange"], "data": SWATCHES["green"],
    "storage": SWATCHES["yellow"], "interface": SWATCHES["blue"],
    "clock": SWATCHES["purple"], "compute": SWATCHES["peach"],
    "status": SWATCHES["blush"], "neutral": SWATCHES["gray"],
    "decision": SWATCHES["amber"],
}


def family_fill(role):
    return ROLE_COLORS[role]


def node_fill(node, container=False):
    if "fill" in node:
        return node["fill"].upper()
    if container:
        return SWATCHES["white"]
    role = node.get("colorRole")
    if role:
        return family_fill(role)
    if node.get("symbol") == "decision":
        return family_fill("decision")
    if node.get("symbol") == "state":
        return family_fill("status")
    # Older graphs may lack role annotations. Repeat all indexed members of a
    # module family in one pale tint; geometry and labels carry its meaning.
    family = re.sub(r"[\d_\[\],-]+", "", str(node.get("parent") or node.get("id") or "block"))
    index = hashlib.sha256(family.encode("utf-8")).digest()[0]
    tints = ("green", "blue", "yellow", "blush", "purple", "peach")
    return SWATCHES[tints[index % len(tints)]]
