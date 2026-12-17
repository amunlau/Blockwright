"""Inventory native drawing objects; optionally compare an export with its model."""

import argparse
import base64
import json
import math
import posixpath
import re
import sys
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path
from urllib.parse import unquote
from zipfile import BadZipFile, ZipFile


P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
V = "{http://schemas.microsoft.com/office/visio/2012/main}"
S = "{http://www.w3.org/2000/svg}"


def related(archive, part):
    folder, name = posixpath.split(part)
    relfile = posixpath.join(folder, "_rels", name + ".rels")
    return {el.get("Id"): posixpath.normpath(posixpath.join(folder, el.get("Target"))).lstrip("/")
            for el in ET.fromstring(archive.read(relfile)) if el.get("TargetMode") != "External"}


def page(title):
    return {"title": title, "nodes": [], "edges": [], "other": []}


def arrowheads(source, target, extra=False):
    return {"arrow_at_source": source, "arrow_at_target": target, "extra_arrows": extra,
            "arrow_at_target_only": target and not source and not extra}


def pptx_owners(content):
    """Read group membership from the actual OOXML tree, independent of glue IDs."""
    owners = {}
    tree = content.find(P+"spTree")
    for parent in (tree, *tree.iter(P+"grpSp")):
        parent_name = None
        if parent is not tree:
            prop = parent.find(f"{P}nvGrpSpPr/{P}cNvPr")
            parent_name = prop.get("name", "") if prop is not None else ""
        for child in parent:
            prop = child.find("./*/" + P + "cNvPr")
            if prop is not None:
                name = prop.get("name", "")
                owners[name] = "#duplicate" if name in owners else parent_name
    return owners


def ppt_slides(archive):
    part = "ppt/presentation.xml"
    deck = ET.fromstring(archive.read(part))
    rels = related(archive, part)
    for sid in deck.findall(f"{P}sldIdLst/{P}sldId"):
        slide = ET.fromstring(archive.read(rels[sid.get(R + "id")]))
        content = slide.find(P + "cSld")
        result = page(content.get("name", ""))
        result["ppt_owners"] = pptx_owners(content)
        lookup, labels, connections, bends = {}, {}, [], {}
        for shape in content.iter():
            if shape.tag not in {P + t for t in ("sp", "cxnSp", "pic", "graphicFrame", "grpSp")}:
                continue
            prop = shape.find("./*/" + P + "cNvPr")
            if prop is None:
                continue
            name = prop.get("name", "")
            paras = shape.findall(f"{P}txBody/{A}p")
            # PowerPoint's Shift+Enter is a break inside one paragraph.
            text = "\n".join("".join("\n" if el.tag == A+"br" else el.text or ""
                                     for el in p.iter() if el.tag in (A+"t", A+"br"))
                             for p in paras)
            if shape.tag == P+"cxnSp":
                connections.append((shape, prop))
            elif name.startswith("label:"):
                labels[name[6:]] = text
            elif name.startswith("bend:"):
                bends[prop.get("id")] = name
            elif shape.tag == P+"sp":
                key = name.removeprefix("n:") if name.startswith("n:") else "#"+prop.get("id","")
                lookup[prop.get("id")] = key
                xf = shape.find(f"{P}spPr/{A}xfrm")
                geom = [] if xf is None else [c.attrib for c in xf if c.tag in (A+"off", A+"ext")]
                dash = shape.find(f"{P}spPr/{A}ln/{A}prstDash")
                pattern = dash.get("val") if dash is not None else "solid"
                if shape.find(f"{P}spPr/{A}ln/{A}noFill") is not None:
                    pattern = "none"
                elif shape.find(f"{P}spPr/{A}ln/{A}custDash") is not None:
                    pattern = "custom"
                result["nodes"].append({"id": key, "label": text, "local_emu": geom,
                                        "frameLine": "dashed" if pattern in ("dash", "lgDash", "sysDash") else pattern})
            else:
                result["other"].append(name)
        segments = {}
        for shape, prop in connections:
            name = prop.get("name","")
            key = name.removeprefix("e:") if name.startswith("e:") else "#"+prop.get("id","")
            try:
                meta = json.loads(prop.get("descr","{}"))
            except ValueError:
                meta = {}
            if not isinstance(meta, dict):
                meta = {}
            key = meta.get("edge", key)
            head = shape.find(f"{P}spPr/{A}ln/{A}headEnd")
            tail = shape.find(f"{P}spPr/{A}ln/{A}tailEnd")
            piece = {"end_arrow":tail is not None and tail.get("type","none") != "none",
                     "start_arrow":head is not None and head.get("type","none") != "none"}
            for tag, end in (("stCxn","source"),("endCxn","target")):
                anchor = shape.find(".//"+A+tag)
                piece[end] = anchor.get("id") if anchor is not None else None
                piece[end+"_idx"] = anchor.get("idx") if anchor is not None else None
            segments.setdefault(key, []).append((meta.get("segment", 1), piece, meta))
        for key, parts in segments.items():
            parts.sort(key=lambda p:p[0])
            expected_count = parts[0][2].get("segments", 1)
            ok = [p[0] for p in parts] == list(range(1, len(parts)+1)) and len(parts)==expected_count
            for i, (left, right) in enumerate(zip(parts,parts[1:]),1):
                joint = left[1]["target"]
                ok = ok and joint == right[1]["source"] and bends.get(joint)==f"bend:{key}:{i}"
            first, last = parts[0], parts[-1]
            interior = (any(p[1]["start_arrow"] for p in parts[1:]) or
                        any(p[1]["end_arrow"] for p in parts[:-1]))
            result["edges"].append({"id":key,"label":labels.get(key,""),
                                    "source":lookup.get(first[1]["source"]),
                                    "target":lookup.get(last[1]["target"]),
                                    "source_port":first[2].get("source"),"target_port":last[2].get("target"),
                                    "source_idx":first[1]["source_idx"],"target_idx":last[1]["target_idx"],
                                    "continuous":ok,"segments":len(parts),
                                    **arrowheads(first[1]["start_arrow"], last[1]["end_arrow"], interior)})
        yield result


def visio_pages(archive):
    part = "visio/pages/pages.xml"
    rels = related(archive, part)
    for order, pg in enumerate(ET.fromstring(archive.read(part)).findall(V+"Page"), 1):
        result = page(pg.get("Name",""))
        result.update(page_id=pg.get("ID"), order=order)
        link = pg.find(V+"Rel")
        contents = ET.fromstring(archive.read(rels[link.get(R+"id")]))
        bindings, indices = {}, {}
        for conn in contents.iter(V+"Connect"):
            endpoint = conn.get("FromSheet"), conn.get("FromCell")
            bindings[endpoint] = conn.get("ToSheet")
            value = conn.get("ToCell","").removeprefix("Connections.X")
            indices[endpoint] = str(int(value)-1) if value.isdecimal() else None
        # Use the native Shapes tree. Overlapping frames do not imply a group.
        parent_ids = {child: group.get("ID") for group in contents.iter(V+"Shape")
                      for child in group.findall(f"{V}Shapes/{V}Shape")}
        lookup, pending = {}, []
        for shape in contents.iter(V+"Shape"):
            sid = shape.get("ID")
            fields = {row.get("N"): c.get("V") for row in shape.findall(f"{V}Section[@N='User']/{V}Row")
                      for c in row.findall(f"{V}Cell[@N='Value']")}
            key = fields.get("BlockwrightId", "#"+sid)
            txt = shape.find(V+"Text")
            record = {"id": key, "label": "".join(txt.itertext()) if txt is not None else "",
                      "shape_id": sid, "parent_shape_id": parent_ids.get(shape)}
            if "BlockwrightSource" in fields or (sid, "BeginX") in bindings or shape.find(f"{V}Cell[@N='BeginX']") is not None:
                end = shape.find(f"{V}Cell[@N='EndArrow']")
                begin = shape.find(f"{V}Cell[@N='BeginArrow']")
                record.update(source_port=fields.get("BlockwrightSource"), target_port=fields.get("BlockwrightTarget"),
                              **arrowheads(begin is not None and begin.get("V","0")!="0",
                                           end is not None and end.get("V","0")!="0"))
                pending.append((sid, record))
            else:
                lookup[sid] = key
                pattern = shape.find(f"{V}Cell[@N='LinePattern']")
                if pattern is not None:
                    record["frameLine"] = {"1": "solid", "2": "dashed"}.get(pattern.get("V"), "other")
                record["local_inches"] = {c.get("N"):c.get("V") for c in shape.findall(V+"Cell")
                                          if c.get("N") in ("PinX","PinY","Width","Height")}
                result["nodes"].append(record)
        for sid, record in pending:
            record.update(source=lookup.get(bindings.get((sid,"BeginX"))),
                          target=lookup.get(bindings.get((sid,"EndX"))),
                          source_idx=indices.get((sid,"BeginX")), target_idx=indices.get((sid,"EndX")))
            result["edges"].append(record)
        yield result


def drawio_pages(root):
    for pg in ([root] if root.tag == "mxGraphModel" else root.findall("diagram")):
        graph = pg if pg.tag == "mxGraphModel" else pg.find("mxGraphModel")
        if graph is None:
            raw = (pg.text or "").strip()
            if not raw.startswith("<"):
                raw = unquote(zlib.decompress(base64.b64decode(raw), -15).decode())
            graph = ET.fromstring(raw)
        result = page(pg.get("name",""))
        shapes, edges, layers = {}, [], {}
        for item in graph.findall("root/*"):
            cell = item if item.tag == "mxCell" else item.find("mxCell")
            if cell is None:
                continue
            cid = item.get("id") or cell.get("id","")
            label = item.get("label", cell.get("value",""))
            if cell.get("vertex") == "1":
                key = cell.get("bwNode", "#"+cid)
                shapes[cid] = key
                geom = cell.find("mxGeometry")
                style = dict(k.split("=",1) for k in cell.get("style","").split(";") if "=" in k)
                frame_line = "dashed" if style.get("dashed") == "1" else "solid"
                result["nodes"].append({"id":key,"label":label,"parent":cell.get("parent"),
                                        "frameLine":"none" if style.get("strokeColor") == "none" else frame_line,
                                        "local_geometry":geom.attrib if geom is not None else {}})
            elif cell.get("edge") == "1":
                edges.append((cid,label,cell))
            else:
                layers[cid] = cell.get("parent")
        for cid,label,c in edges:
            style = dict(k.split("=",1) for k in c.get("style","").split(";") if "=" in k)
            geom = c.find("mxGeometry")
            points = c.findall("mxGeometry/Array[@as='points']/mxPoint")
            result["edges"].append({"id":c.get("bwEdge","#"+cid),"label":label,
                                    "parent":c.get("parent"),
                                    "relative":geom.get("relative") if geom is not None else None,
                                    "local_bends":[[p.get("x","0"), p.get("y","0")] for p in points],
                                    **arrowheads(style.get("startArrow","none")!="none",
                                                 style.get("endArrow","classic")!="none"),
                                    "source_position":[style.get("exitX"),style.get("exitY")],
                                    "target_position":[style.get("entryX"),style.get("entryY")],
                                    "source":shapes.get(c.get("source")),"target":shapes.get(c.get("target")),
                                    "source_port":c.get("bwSource"),"target_port":c.get("bwTarget")})
        # Earlier Blockwright exports placed everything on the layer. Keep
        # accepting them while checking native groups in newer files.
        result["grouped_layout"] = graph.get("bwLayout") == "grouped" or any(
            node["parent"] in shapes for node in result["nodes"])
        layer_ids = {cid for cid, parent in layers.items() if parent in layers and layers[parent] is None}
        for record in result["nodes"] + result["edges"]:
            parent = record["parent"]
            record["parent_node"] = None if parent in layer_ids else shapes.get(parent, "#missing:"+str(parent))
        yield result


def svg_arrowheads(group, coordinates):
    def pairs(values):
        try:
            points = [tuple(map(float, v.split(","))) for v in values]
        except ValueError:
            return []
        return points if all(len(p)==2 for p in points) else []

    path = pairs(coordinates)
    tips = {}
    for name, ordered in (("source",path), ("target",path[::-1])):
        if ordered:
            tip = ordered[0]
            previous = next((p for p in ordered[1:] if p!=tip),None)
            if previous is not None:
                tips[name] = (tip, previous)
    found = []
    for polygon in group.findall(S+"polygon"):
        # The native SVG writer places the arrow tip first and the base corners next.
        points = pairs(polygon.get("points","").split())
        match = None
        if len(points)==3:
            point, left, right = points
            dx,dy = (point[i]-(left[i]+right[i])/2 for i in range(2))
            for name, (tip, previous) in tips.items():
                vx,vy = (a-b for a,b in zip(tip,previous))
                length = math.hypot(dx,dy)*math.hypot(vx,vy)
                if math.dist(point,tip)<.01 and length and (dx*vx+dy*vy)/length>.99:
                    match = name
                    break
        found.append(match)
    extra = None in found or len(found)!=len(set(found))
    return arrowheads("source" in found, "target" in found, extra)


def svg_page(root):
    result = page(root.findtext(S+"title",""))
    # Coordinates below are in the writer's viewBox. An editor can move the
    # visible geometry without changing its points or Blockwright metadata.
    transformed = set()
    css_motion = re.compile(r"(?:^|[;{])\s*(?:transform|translate|scale|rotate)\s*:", re.I)
    for element in root.iter():
        if element.tag == S+"style" and css_motion.search("".join(element.itertext())):
            # The inventory does not implement selector matching or CSS cascade.
            result["svg_stylesheet_transform"] = True
        if element.get("transform") or css_motion.search(element.get("style", "")):
            transformed.add(element)
        if element in transformed:
            transformed.update(element)
    labels = {g.get("data-edge-label"):"\n".join(t.text or "" for t in g.iter(S+"tspan"))
              for g in root.iter(S+"g") if g.get("data-edge-label")}
    for g in root.iter(S+"g"):
        if g.get("data-node"):
            rect = g.find(S+"rect")
            node = {"id":g.get("data-node"),"label":"\n".join(t.text or "" for t in g.iter(S+"tspan")),
                    "frameLine":svg_frame_line(rect) if rect is not None else None}
            # Gate schematics use data-type and their own local coordinates.
            # Stripping data-view must not disable geometry checks on a graph.
            if root.get("data-view") is not None or g.get("data-type") is None:
                node["svg_box"] = svg_box(g, transformed)
            result["nodes"].append(node)
        if g.get("data-edge"):
            src, dst = g.get("data-source",""), g.get("data-target","")
            key = g.get("data-edge")
            line = g.find(S+"polyline")
            coords = line.get("points","").split() if line is not None else []
            geometry = [line, *g.findall(S+"polygon")]
            result["edges"].append({"id":key,"label":labels.get(key,""),"source":src.rpartition(".")[0],
                                    "svg_transformed":any(el in transformed for el in geometry),
                                    "target":dst.rpartition(".")[0],"source_port":src,"target_port":dst,
                                    "source_xy":coords[0].split(",") if coords else [],
                                    "target_xy":coords[-1].split(",") if coords else [],
                                    **svg_arrowheads(g, coords)})
    if not result["nodes"]:
        result["other"] = ["".join(t.itertext()) for t in root.iter(S+"text")]
    return result


def svg_box(group, transformed):
    """Read the painted outline of a Blockwright node in model coordinates."""
    shape = next((el for el in group if el.tag in (S+"rect", S+"ellipse", S+"polygon")), None)
    if shape is None or shape in transformed:
        return []
    try:
        if shape.tag == S+"rect":
            return [float(shape.attrib[key]) for key in ("x", "y", "width", "height")]
        if shape.tag == S+"ellipse":
            x, y, rx, ry = (float(shape.attrib[k]) for k in ("cx", "cy", "rx", "ry"))
            return [x-rx, y-ry, 2*rx, 2*ry]
        points = [tuple(map(float, p.split(","))) for p in shape.get("points", "").split()]
        if any(len(p) != 2 for p in points):
            return []
        xs, ys = zip(*points)
        return [min(xs), min(ys), max(xs)-min(xs), max(ys)-min(ys)]
    except (ValueError, KeyError):
        return []


def svg_frame_line(rect):
    style = dict(rect.attrib)
    for declaration in rect.get("style", "").split(";"):
        name, separator, value = declaration.partition(":")
        if separator:
            style[name.strip()] = value.strip()
    if style.get("stroke", "none") == "none":
        return "none"
    dash = style.get("stroke-dasharray", "none").strip()
    if dash == "none":
        return "solid"
    lengths = []
    for item in dash.replace(",", " ").split():
        match = re.fullmatch(r"(\+?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)(?:px|pt|pc|mm|cm|in|em|ex|%)?", item)
        if not match:
            return "unknown"
        lengths.append(float(match[1]))
    # SVG repeats odd-length arrays. Zero gaps (and an all-zero pattern) paint continuously.
    if len(lengths) % 2:
        lengths *= 2
    if not any(lengths[1::2]):
        return "solid"
    return "dashed" if any(lengths[::2]) else "other"


def inspect(path):
    ext = path.suffix.lower()
    if ext in (".vsdx",".pptx"):
        with ZipFile(path) as archive:
            return list((ppt_slides if ext==".pptx" else visio_pages)(archive))
    root = ET.parse(path).getroot()
    if root.tag == S+"svg":
        return [svg_page(root)]
    if root.tag in ("mxGraphModel","mxfile"):
        return list(drawio_pages(root))
    raise ValueError("Expected a PPTX, VSDX, draw.io diagram or SVG")


def near_coordinates(actual, expected, absolute_tolerance=.002):
    try:
        return len(actual) == len(expected) and all(
            math.isclose(float(a), b, abs_tol=absolute_tolerance, rel_tol=1e-9) for a,b in zip(actual, expected))
    except (TypeError, ValueError):
        return False


def check_drawio_layout(pg, view, model, nodes, boxes):
    from export_diagram import drawio_ancestors, drawio_edge_parent, route

    errors = []
    ancestors = drawio_ancestors(boxes, nodes)

    def parent_origin(record, owner):
        if record["parent_node"] != owner:
            errors.append(f"{view['id']}/{record['id']}: draw.io parent differs from {owner!r}")
        return (boxes[owner]["x"], boxes[owner]["y"]) if owner is not None else (0, 0)

    for record in pg["nodes"]:
        key = record["id"]
        if key not in boxes:
            continue
        ox, oy = parent_origin(record, next(iter(ancestors[key]), None))
        box, geom = boxes[key], record["local_geometry"]
        actual = [geom.get(k, "0") for k in ("x", "y", "width", "height")]
        if geom.get("relative") == "1" or not near_coordinates(actual, (box["x"]-ox, box["y"]-oy, box["w"], box["h"])):
            errors.append(f"{view['id']}/{key}: draw.io box geometry differs")

    records = {r["id"]: r for r in pg["edges"]}
    for edge, start, end, _, points, _ in route(view, model):
        record = records.get(edge["id"])
        if record is None:
            continue
        ox, oy = parent_origin(record, drawio_edge_parent(ancestors, start, end))
        bends = [(x-ox, y-oy) for x,y in points[1:-1]]
        actual = record["local_bends"]
        if len(actual) != len(bends) or any(not near_coordinates(a,b) for a,b in zip(actual, bends)):
            errors.append(f"{view['id']}/{edge['id']}: draw.io waypoints differ")
        if record["relative"] != "1":
            errors.append(f"{view['id']}/{edge['id']}: missing relative draw.io edge geometry")
    return errors


def compare(pages, model, view_id=None):
    from export_diagram import visible_frame_lines
    views = [v for v in model["views"] if view_id is None or v["id"]==view_id]
    errors = []
    if not views or len(views)!=len(pages):
        errors.append(f"View/page count: expected {len(views)}, got {len(pages)}")
    nodes = {n["id"]:n for n in model["nodes"]}
    edges = {e["id"]:e for e in model["edges"]}
    for view, pg in zip(views, pages):
        if pg.get("svg_stylesheet_transform"):
            errors.append(f"{view['id']}: cannot verify SVG geometry with stylesheet transforms")
        expected_frames = visible_frame_lines(view, nodes)
        expected_sites = {}
        node_sites = {}
        boxes = {b["node"]:b for b in view["boxes"]}
        if "grouped_layout" in pg and (pg["grouped_layout"] or view.get("nativeGroups")):
            errors.extend(check_drawio_layout(pg, view, model, nodes, boxes))
        if view.get("nativeGroups") and "ppt_owners" in pg:
            from export_diagram import pptx_membership, route
            actual = pg["ppt_owners"]
            for name, owner in pptx_membership(view, nodes, route(view, model)).items():
                if name not in actual or actual[name] != owner:
                    errors.append(f"{view['id']}/{name}: expected PowerPoint owner {owner!r}")
        for link in view["links"]:
            edge = edges[link["edge"]]
            for end, prefix, default in (("source","from","right"),("target","to","left")):
                node = edge[end].rpartition(".")[0]
                side, fraction = link.get(prefix+"Side",default), link.get(prefix+"Pos",0.5)
                sites = node_sites.setdefault(node,[(s,0.5) for s in ("top","left","bottom","right")])
                if (side,fraction) not in sites:
                    sites.append((side,fraction))
                x,y = {"left":(0,fraction), "right":(1,fraction),
                       "top":(fraction,0), "bottom":(fraction,1)}[side]
                box = boxes[node]
                expected_sites[edge["id"],end] = (str(sites.index((side,fraction))), (x,y),
                                                   (box["x"]+box["w"]*x,box["y"]+box["h"]*y))
        for kind, key, refs in (("nodes","node",view["boxes"]),("edges","edge",view["links"])):
            ids = [r["id"] for r in pg[kind]]
            expected = [r[key] for r in refs]
            if sorted(ids)!=sorted(expected):
                errors.append(f"{view['id']}: {kind} IDs differ: expected {expected}, got {ids}")
            for r in pg[kind]:
                collection = nodes if kind=="nodes" else edges
                original = collection.get(r["id"])
                if original is None:
                    continue
                if r["label"].split()!=original.get("label","").split():
                    errors.append(f"{view['id']}/{r['id']}: text differs")
                if kind=="nodes" and r["id"] in expected_frames and r.get("frameLine") != expected_frames[r["id"]]:
                    errors.append(f"{view['id']}/{r['id']}: expected frameLine {expected_frames[r['id']]}, found {r.get('frameLine')}")
                if kind=="nodes" and "svg_box" in r and r["id"] in boxes:
                    box = boxes[r["id"]]
                    # Older SVG polygon vertices have six significant digits.
                    tolerance = max(.002, (box["x"] + box["w"])*1e-5, (box["y"] + box["h"])*1e-5)
                    if not near_coordinates(r["svg_box"], [box[k] for k in ("x","y","w","h")], tolerance):
                        errors.append(f"{view['id']}/{r['id']}: SVG box geometry differs or cannot be verified")
                if kind=="edges":
                    if r.get("svg_transformed"):
                        errors.append(f"{view['id']}/{r['id']}: cannot verify transformed SVG connector geometry")
                    both = original.get("direction") == "both"
                    valid_arrows = (r.get("arrow_at_source") is True and r.get("arrow_at_target") is True
                                    and not r.get("extra_arrows")) if both else r.get("arrow_at_target_only") is True
                    if not valid_arrows:
                        required = "source and target arrows only" if both else "target arrow only"
                        errors.append(f"{view['id']}/{r['id']}: expected {required}")
                    if r.get("continuous") is False:
                        errors.append(f"{view['id']}/{r['id']}: disconnected or missing connector segment")
                    for end in ("source","target"):
                        port = original[end]
                        if r[end] != port.rpartition(".")[0] or r[end+"_port"] != port:
                            errors.append(f"{view['id']}/{r['id']}: {end} expected {port}, found {r[end]} / {r[end+'_port']}")
                        site = expected_sites.get((r["id"],end))
                        if site is None:
                            continue
                        idx, position, xy = site
                        if end+"_idx" in r and r[end+"_idx"] != idx:
                            errors.append(f"{view['id']}/{r['id']}: {end} attachment index differs from {idx}")
                        for field, pair in (("_position",position),("_xy",xy)):
                            if end+field not in r:
                                continue
                            native = r[end+field]
                            try:
                                near = len(native)==2 and all(math.isclose(float(v),w,abs_tol=.002,rel_tol=.00001) for v,w in zip(native,pair))
                            except (ValueError,TypeError):
                                near = False
                            if not near:
                                errors.append(f"{view['id']}/{r['id']}: {end} attachment position differs")
    return errors


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("artifact",type=Path)
    cli.add_argument("--model",type=Path,help="compare native node IDs, texts and connector endpoints")
    cli.add_argument("--view",help="model view for a single-page export")
    args = cli.parse_args()
    pages = inspect(args.artifact)
    if args.model:
        model = json.loads(args.model.read_text(encoding="utf-8-sig"))
        if not isinstance(model,dict) or "views" not in model:
            cli.error("--model expects a laid-out system graph with views; use logic_detail.py for a pin schematic")
        from check_model import check_model
        errors = check_model(model) or compare(pages,model,args.view)
        print(json.dumps({"pages":len(pages),"differences":errors},ensure_ascii=False,indent=2))
        return bool(errors)
    print(json.dumps(pages,ensure_ascii=False,indent=2))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, AttributeError, ET.ParseError, BadZipFile, zlib.error) as error:
        sys.exit(f"inspect: {error}")
