"""Export an approved Blockwright model into an editable diagram or SVG."""

import argparse
import json
import math
import os
import shutil
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from palette import SWATCHES, node_fill

SIDES = {"top": (0.5, 0), "left": (0, 0.5), "bottom": (0.5, 1), "right": (1, 0.5)}
NAVY = SWATCHES["line"]
INK = SWATCHES["ink"]
BLUE = SWATCHES["line"]
PALE = SWATCHES["gray"]
EDGE_COLORS = {"control": "#516475", "feedback": "#6a527e", "clock": "#327163", "cdc":"#426e65",
               "power":"#884b55",
               "reset": "#7c5a47", "backpressure": "#6a527e"}

def text_on(fill):
    """Choose the more legible of the palette's ink and white on an sRGB fill."""
    def luminance(rgb):
        channels = [int(rgb[i:i+2],16)/255 for i in (1,3,5)]
        linear = [c/12.92 if c<=.04045 else ((c+.055)/1.055)**2.4 for c in channels]
        return sum(c*w for c,w in zip(linear,(.2126,.7152,.0722)))
    base, dark = luminance(fill), luminance(INK)
    dark_contrast = (max(base,dark)+.05)/(min(base,dark)+.05)
    white_contrast = 1.05/(base+.05)
    return INK if dark_contrast>=white_contrast else SWATCHES["white"]


def sub(container, tag, **attrs):
    return ET.SubElement(container, tag, {key: str(value) for key, value in attrs.items()})


def xml_bytes(root):
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def box_layers(view, nodes):
    """Visible ancestors paint first, including when an intermediate parent is hidden."""
    visible = {box["node"] for box in view["boxes"]}
    containers = set()
    depth = {}
    for box in view["boxes"]:
        key = box["node"]
        parent = nodes[key].get("parent")
        depth[key] = 0
        while parent:
            if parent in visible:
                containers.add(parent)
                depth[key] += 1
            parent = nodes[parent].get("parent")
    frames = [box for box in view["boxes"] if box["node"] in containers]
    frames.sort(key=lambda box: depth[box["node"]])
    leaves = [box for box in view["boxes"] if box["node"] not in containers]
    return frames, leaves


def sites_xy(site):
    side, fraction = site
    if side in ("left","right"):
        return SIDES[side][0], fraction
    return fraction, SIDES[side][1]


def outline_points(symbol):
    if symbol == "decision":
        return [(0.5,0), (1,0.5), (0.5,1), (0,0.5)]
    if symbol == "state":
        return [(.5+.5*math.cos(i*math.tau/64), .5+.5*math.sin(i*math.tau/64)) for i in range(64)]
    return [(0,0), (1,0), (1,1), (0,1)]


def node_sites(routed):
    result = {}
    for _,start,end,sites,_,_ in routed:
        for node,site in zip((start,end),sites):
            all_sites = result.setdefault(node, [(s,0.5) for s in SIDES])
            if site not in all_sites:
                all_sites.append(site)
    return result


def connection_path(start, end, sides, bends):
    """Return the centerline used by the exporters and layout inspection."""
    (x1, y1), (x2, y2) = start, end
    if bends:
        inner = list(map(tuple, bends))
    elif x1 == x2 or y1 == y2:
        inner = []
    else:
        from_horizontal, to_horizontal = (side in ("left", "right") for side in sides)
        if from_horizontal and to_horizontal:
            middle = (x1 + x2) / 2
            inner = [(middle, y1), (middle, y2)]
        elif not from_horizontal and not to_horizontal:
            middle = (y1 + y2) / 2
            inner = [(x1, middle), (x2, middle)]
        else:
            inner = [(x2, y1) if from_horizontal else (x1, y2)]
    points = [start, *inner, end]
    return [p for i, p in enumerate(points) if i == 0 or p != points[i - 1]]


def route(view, model):
    boxes = {box["node"]: box for box in view["boxes"]}
    edges = {edge["id"]: edge for edge in model["edges"]}
    for link in view["links"]:
        edge = edges[link["edge"]]
        start = edge["source"].rsplit(".", 1)[0]
        end = edge["target"].rsplit(".", 1)[0]
        sides = (link.get("fromSide", "right"), link.get("toSide", "left"))
        sites = tuple(zip(sides,(link.get("fromPos",0.5),link.get("toPos",0.5))))
        anchors = []
        for node, site in zip((start, end), sites):
            b = boxes[node]
            fx, fy = sites_xy(site)
            anchors.append((b["x"] + fx*b["w"], b["y"] + fy*b["h"]))
        points = connection_path(anchors[0], anchors[1], sides, link.get("points"))
        if len(points)<2:
            raise ValueError(f"{view['id']}/{edge['id']}: coincident endpoints need a visible route")
        a,b = max(zip(points, points[1:]), key=lambda pair: math.dist(*pair))
        lx, ly = (a[0]+b[0])/2, (a[1]+b[1])/2
        if a[0] == b[0]:
            lx += 12
        else:
            ly -= 10
        label = (link.get("labelX", lx), link.get("labelY", ly))
        yield edge, start, end, sites, points, label


def write_svg(model, views, path):
    view = views[0]
    w, h = view["width"], view["height"]
    root = ET.Element("svg", {"xmlns": "http://www.w3.org/2000/svg", "width": str(w),
                              "height": str(h), "viewBox": f"0 0 {w} {h}",
                              "data-view": view["id"], "role": "img"})
    sub(root, "title").text = view.get("title", model.get("title", view["id"]))
    nodes = {node["id"]: node for node in model["nodes"]}
    frames, leaves = box_layers(view, nodes)
    frame_lines = visible_frame_lines(view, nodes)
    def draw_box(box, container=False):
        node = nodes[box["node"]]
        group = sub(root, "g", **{"data-node": node["id"]})
        x,y,w,h = (box[k] for k in ("x","y","w","h"))
        symbol = node.get("symbol", "block") if not container else "block"
        fill = node_fill(node, container=container)
        paint = {"fill":fill, "stroke":NAVY, "stroke-width":1.5}
        if node["id"] in frame_lines:
            paint["stroke-dasharray"] = "6 3.5" if frame_lines[node["id"]] == "dashed" else "none"
        if symbol == "decision":
            sub(group, "polygon", points=" ".join(f"{x+fx*w:g},{y+fy*h:g}" for fx,fy in outline_points(symbol)), **paint)
        elif symbol == "state":
            sub(group, "ellipse", cx=x+w/2, cy=y+h/2, rx=w/2, ry=h/2, **paint)
        else:
            sub(group, "rect", x=x, y=y, width=w, height=h, **paint)
        if container:
            lines = node["label"].count("\n") + 1
            svg_text(group, x+8, y+6+16*.6*lines, node["label"], 16, align="start", color=text_on(fill))
        else:
            svg_text(group, x+w/2, y+h/2, node["label"], 16, color=text_on(fill))
    for box in frames:
        draw_box(box, container=True)
    labels = []
    for edge, _, _, _, points, pos in route(view, model):
        color = EDGE_COLORS.get(edge.get("kind"), BLUE)
        group = sub(root, "g", **{"data-edge": edge["id"], "data-source": edge["source"],
                                    "data-target": edge["target"]})
        both = edge.get("direction") == "both"
        arrow = "↔" if both else "→"
        sub(group, "title").text = f"{edge['source']} {arrow} {edge['target']}"
        sub(group, "polyline", points=" ".join(f"{x:g},{y:g}" for x,y in points),
            fill="none", stroke=color, **{"stroke-width": 2, "stroke-linejoin": "round"})
        # Walk from each arrow tip toward the first distinct point of the line.
        for ordered in ([points, points[::-1]] if both else [points[::-1]]):
            tip = ordered[0]
            neighbor = next((p for p in ordered[1:] if p != tip), None)
            if neighbor is None:
                continue
            length = math.dist(tip, neighbor)
            dx,dy=((a-b)/length for a,b in zip(tip,neighbor))
            corners=[tip,(tip[0]-8*dx+3.5*dy,tip[1]-8*dy-3.5*dx),
                     (tip[0]-8*dx-3.5*dy,tip[1]-8*dy+3.5*dx)]
            sub(group,"polygon",points=" ".join(f"{x:g},{y:g}" for x,y in corners),fill=color)
        if edge.get("label"):
            labels.append((edge["id"], *pos, edge["label"]))
    for box in leaves:
        draw_box(box)
    for eid,x,y,label in labels:
        layer = sub(root,"g", **{"data-edge-label": eid})
        svg_text(layer,x,y,label,13,True)
    path.write_bytes(xml_bytes(root))


def svg_text(root, x, y, label, size, halo=False, align="middle", color=INK):
    lines = str(label).split("\n")
    attrs = {"text-anchor":align,"dominant-baseline":"central","font-family":
             "Arial, Microsoft YaHei, sans-serif","font-size":size, "fill":color}
    if halo:
        w = max(sum(1 if ord(c)>255 else .58 for c in line) for line in lines)*size+6
        h = size*1.2*len(lines)
        sub(root,"rect",x=x-w/2,y=y-h/2,width=w,height=h,fill="white")
    element = sub(root, "text", **attrs)
    for i, line in enumerate(lines):
        sub(element, "tspan", x=x, y=y + (i-(len(lines)-1)/2)*size*1.2).text = line


def drawio_ancestors(boxes, nodes):
    """Chains of visible logical ancestors that actually enclose each box."""
    result = {}
    for key, box in boxes.items():
        chain = []
        parent = nodes[key].get("parent")
        while parent is not None:
            outer = boxes.get(parent)
            if (outer and outer["x"] <= box["x"] and outer["y"] <= box["y"]
                    and box["x"] + box["w"] <= outer["x"] + outer["w"]
                    and box["y"] + box["h"] <= outer["y"] + outer["h"]):
                chain.append(parent)
                box = outer
            parent = nodes[parent].get("parent")
        result[key] = chain
    return result


def visible_frame_lines(view, nodes):
    """Only style an instance expanded in place, including across hidden levels."""
    boxes = {box["node"]: box for box in view["boxes"]}
    annotated = {key: nodes[key]["frameLine"] for key in boxes if "frameLine" in nodes[key]}
    if not annotated:
        return {}
    ancestors = drawio_ancestors(boxes, nodes)
    return {key: annotated[key] for chain in ancestors.values() for key in chain if key in annotated}


def drawio_edge_parent(ancestors, start, end):
    # mxGraph files a self-loop beside its terminal. A connection to a
    # containing frame belongs inside that frame, including its waypoints.
    if start == end:
        return next(iter(ancestors[start]), None)
    end_chain = {end, *ancestors[end]}
    return next((key for key in [start, *ancestors[start]] if key in end_chain), None)


def write_drawio(model, views, path):
    root = ET.Element("mxfile", host="Blockwright")
    nodes = {node["id"]:node for node in model["nodes"]}
    for view in views:
        page = sub(root,"diagram", id=view["id"], name=view.get("title",view["id"]))
        graph = sub(page,"mxGraphModel", page="1",pageScale=1,pageWidth=view["width"],
                    pageHeight=view["height"],grid=0,arrows=1,bwLayout="grouped")
        cells = sub(graph,"root")
        sub(cells,"mxCell",id=0)
        sub(cells,"mxCell",id=1,parent=0)
        frames, leaves = box_layers(view,nodes)
        frame_ids = {box["node"] for box in frames}
        boxes = {box["node"]: box for box in view["boxes"]}
        # The model uses page coordinates. mxGraph stores children and edge
        # waypoints relative to their enclosing cell, even in nested groups.
        ancestors = drawio_ancestors(boxes, nodes)
        frame_lines = visible_frame_lines(view, nodes)
        for box in frames + leaves:
            node = nodes[box["node"]]
            parent = next(iter(ancestors[node["id"]]), None)
            ox, oy = (boxes[parent]["x"], boxes[parent]["y"]) if parent is not None else (0, 0)
            container = node["id"] in frame_ids
            fill = node_fill(node, container=container)
            alignment = "verticalAlign=top;align=left;spacingTop=6;spacingLeft=8;" if container else ""
            border = {"solid": "dashed=0;", "dashed": "dashed=1;dashPattern=4 2;"}.get(frame_lines.get(node["id"]), "")
            symbol = "block" if container else node.get("symbol", "block")
            mx_shape = {"block":"rectangle", "decision":"rhombus", "state":"ellipse"}[symbol]
            s = sub(cells,"mxCell",id="n:"+node["id"],bwNode=node["id"],value=node["label"],
                    vertex=1,parent="n:"+parent if parent is not None else "1",
                    style=f"shape={mx_shape};rounded=0;whiteSpace=wrap;html=0;fillColor={fill};"
                    f"strokeColor={NAVY};fontColor={text_on(fill)};fontSize=16;{alignment}{border}")
            sub(s,"mxGeometry",x=box["x"]-ox,y=box["y"]-oy,width=box["w"],height=box["h"],
                **{"as":"geometry"})
        for edge,start,end,sites,points,label_pos in route(view,model):
            owner = drawio_edge_parent(ancestors, start, end)
            ox, oy = (boxes[owner]["x"], boxes[owner]["y"]) if owner is not None else (0, 0)
            (sx,sy),(tx,ty) = map(sites_xy,sites)
            color = EDGE_COLORS.get(edge.get("kind"),BLUE)
            style = (f"edgeStyle=none;rounded=0;endArrow=block;strokeWidth=2;strokeColor={color};"
                     f"exitX={sx};exitY={sy};entryX={tx};entryY={ty};exitPerimeter=0;entryPerimeter=0;")
            if edge.get("direction") == "both":
                style += "startArrow=block;"
            cell = sub(cells,"mxCell",id="e:"+edge["id"],bwEdge=edge["id"],bwSource=edge["source"],
                       bwTarget=edge["target"],source="n:"+start,target="n:"+end,edge=1,
                       parent="n:"+owner if owner is not None else "1",
                       value=edge.get("label",""),style=style+"fontSize=13;labelBackgroundColor=#ffffff;")
            geom = sub(cell,"mxGeometry",relative=1,**{"as":"geometry"})
            if len(points)>2:
                arr = sub(geom,"Array",**{"as":"points"})
                for x,y in points[1:-1]:
                    sub(arr,"mxPoint",x=x-ox,y=y-oy)
            # A relative edge label at x=0 sits halfway along the polyline.
            mx,my = route_midpoint(points)
            sub(geom,"mxPoint",x=label_pos[0]-mx,y=label_pos[1]-my,**{"as":"offset"})
    path.write_bytes(xml_bytes(root))


def route_midpoint(points):
    lengths = [math.dist(a,b) for a,b in zip(points,points[1:])]
    remaining = sum(lengths)/2
    for a,b,length in zip(points,points[1:],lengths):
        if remaining <= length and length:
            return tuple(start+(end-start)*remaining/length for start,end in zip(a,b))
        remaining -= length
    return points[-1]


def pptx_membership(view, nodes, routed):
    """Direct native owner for each generated shape, including connector segments."""
    boxes = {box["node"]: box for box in view["boxes"]}
    chains = drawio_ancestors(boxes, nodes)
    frames = {parent for chain in chains.values() for parent in chain}
    owners = {}
    for key, chain in chains.items():
        parent = "group:" + chain[0] if chain else None
        if key in frames:
            # The painted frame is also a genuine connector target inside its group.
            owners["group:" + key] = parent
            parent = "group:" + key
        owners["n:" + key] = parent
    for edge, start, end, _, points, _ in routed:
        owner = start if start == end and start in frames else drawio_edge_parent(chains, start, end)
        parent = "group:" + owner if owner is not None else None
        key = edge["id"]
        owners["e:" + key] = parent
        if edge.get("label"):
            owners["label:" + key] = parent
        for i in range(1, len(points) - 1):
            owners[f"bend:{key}:{i}"] = parent
            owners[f"segment:{key}:{i + 1}"] = parent
    return owners


def group_pptx_shapes(slide, frames, shapes, owners):
    """Group existing shapes in their paint order without changing shape IDs."""
    groups = {}
    for box in frames:
        key = box["node"]
        name = "group:" + key
        group = slide.shapes.add_group_shape()
        group.name = name
        shapes[key]._element.addprevious(group._element)
        groups[name] = group
    children = {name: [] for name in groups}
    for shape in slide.shapes:
        parent = owners[shape.name]
        if parent is not None:
            children[parent].append(shape._element)
    # Finish each inner group while it is still attached to the slide. Equal
    # off/chOff and ext/chExt give an identity transform at every level.
    for name, group in reversed(groups.items()):
        for element in children[name]:
            group._element.insert_element_before(element, "p:extLst")
        group._element.recalculate_extents()


def write_pptx(model,views,path):
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.dml import MSO_LINE_DASH_STYLE
    from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
    from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
    from pptx.oxml.xmlchemy import OxmlElement
    from pptx.util import Inches,Pt

    def drawml(local_name, **attrs):
        tag = OxmlElement("a:"+local_name)
        for k,v in attrs.items():
            tag.set(k,str(v))
        return tag

    def style_text(shape, label, size, color=INK):
        tf = shape.text_frame
        tf.margin_top=tf.margin_bottom=tf.margin_left=tf.margin_right=0
        tf.word_wrap=True
        tf.vertical_anchor=MSO_ANCHOR.MIDDLE
        tf.text=label
        for p in tf.paragraphs:
            p.alignment=PP_ALIGN.CENTER
            p.font.size=Pt(size)
            p.font.name="Arial"
            p.font.color.rgb=RGBColor.from_string(color[1:])

    deck = Presentation()
    deck.slide_width=Inches(13.333)
    # PowerPoint has one slide size per deck. Fit every view to the first
    # aspect ratio, letterboxing different page sizes.
    ratio=views[0]["height"]/views[0]["width"]
    deck.slide_height=Inches(max(1,min(56,13.333*ratio)))
    deck.core_properties.title=model.get("title","Blockwright")
    nodes = {n["id"]:n for n in model["nodes"]}
    for view in views:
        slide=deck.slides.add_slide(deck.slide_layouts[6])
        slide.name=view.get("title",view["id"])
        if view.get("explanation"):
            from explain_view import view_notes
            slide.notes_slide.notes_text_frame.text = view_notes(model, view)
        routed=list(route(view,model))
        sites_by_node=node_sites(routed)
        scale=min(deck.slide_width/view["width"],deck.slide_height/view["height"])
        ox=(deck.slide_width-scale*view["width"])/2
        oy=(deck.slide_height-scale*view["height"])/2
        def coord(x,y):
            return round(ox+x*scale), round(oy+y*scale)
        shapes={}
        frames, leaves = box_layers(view,nodes)
        frame_ids = {box["node"] for box in frames}
        frame_lines = visible_frame_lines(view, nodes)
        for box in frames + leaves:
            node=nodes[box["node"]]
            container = node["id"] in frame_ids
            shape=slide.shapes.add_shape(MSO_SHAPE.RECTANGLE,*coord(box["x"],box["y"]),
                                         round(box["w"]*scale),round(box["h"]*scale))
            shape.name="n:"+node["id"]
            shape.fill.solid()
            shape.shadow.inherit=False
            fill = node_fill(node, container=container)
            shape.fill.fore_color.rgb=RGBColor.from_string(fill[1:])
            shape.line.color.rgb=RGBColor.from_string(NAVY[1:])
            shape.line.width=round(1.5*scale)
            if node["id"] in frame_lines:
                shape.line.dash_style = (MSO_LINE_DASH_STYLE.DASH if frame_lines[node["id"]] == "dashed"
                                         else MSO_LINE_DASH_STYLE.SOLID)
            site_list=sites_by_node.get(node["id"],[])
            symbol = "block" if container else node.get("symbol", "block")
            if len(site_list)>4 or symbol != "block":
                geom=drawml("custGeom")
                for name in ("avLst","gdLst","ahLst"):
                    geom.append(drawml(name))
                cxns=drawml("cxnLst")
                for site in site_list:
                    fx,fy=sites_xy(site)
                    # Coordinates use shape space. Guides retain fractional
                    # positions when a native rectangle is resized.
                    guide=geom[1]
                    gx,gy=f"px{len(cxns)}",f"py{len(cxns)}"
                    guide.append(drawml("gd",name=gx,fmla=f"*/ w {round(fx*100000)} 100000"))
                    guide.append(drawml("gd",name=gy,fmla=f"*/ h {round(fy*100000)} 100000"))
                    angle={"top":"3cd4","left":"cd2","bottom":"cd4","right":"0"}[site[0]]
                    anchor=drawml("cxn",ang=angle)
                    anchor.append(drawml("pos",x=gx,y=gy))
                    cxns.append(anchor)
                geom.append(cxns); geom.append(drawml("rect",l="l",t="t",r="r",b="b"))
                paths=drawml("pathLst")
                outline=drawml("path",w=100000,h=100000)
                for i,(x,y) in enumerate(outline_points(symbol)):
                    segment=drawml("moveTo" if i==0 else "lnTo")
                    segment.append(drawml("pt",x=round(x*100000),y=round(y*100000)));outline.append(segment)
                outline.append(drawml("close"));paths.append(outline);geom.append(paths)
                shape._element.spPr.replace(shape._element.spPr.prstGeom,geom)
            style_text(shape,node["label"],16*scale/12700, text_on(fill))
            if container:
                text = shape.text_frame
                text.vertical_anchor = MSO_ANCHOR.TOP
                text.margin_top = round(6*scale)
                text.margin_left = round(8*scale)
                for paragraph in text.paragraphs:
                    paragraph.alignment = PP_ALIGN.LEFT
            shapes[node["id"]]=shape
        for edge,start,end,sites,points,(lx,ly) in routed:
            coords=[coord(*point) for point in points]
            endpoints=[(shapes[start],sites_by_node[start].index(sites[0]))]
            for i,(px,py) in enumerate(coords[1:-1],1):
                # One EMU wide (about a millionth of an inch), unpainted.
                # It is a genuine glue target for both neighboring line segments.
                bend=slide.shapes.add_shape(MSO_SHAPE.RECTANGLE,px,py,1,1)
                bend.name=f"bend:{edge['id']}:{i}"
                bend.shadow.inherit=False
                bend.fill.background();bend.line.fill.background()
                endpoints.append((bend,0))
            endpoints.append((shapes[end],sites_by_node[end].index(sites[1])))
            for i,(a,b) in enumerate(zip(coords,coords[1:])):
                cxn=slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT,*a,*b)
                cxn.name="e:"+edge["id"] if i==0 else f"segment:{edge['id']}:{i+1}"
                cxn._element.nvCxnSpPr.cNvPr.set("descr",json.dumps(
                    {"edge":edge["id"],"source":edge["source"],"target":edge["target"],
                     "segment":i+1,"segments":len(coords)-1},ensure_ascii=False))
                cxn._connect_begin_to(*endpoints[i])
                cxn._connect_end_to(*endpoints[i+1])
                cxn.line.width=round(2*scale)
                cxn.shadow.inherit=False
                cxn.line.color.rgb=RGBColor.from_string(EDGE_COLORS.get(edge.get("kind"),BLUE)[1:])
                head_size = "lg" if scale >= 8000 else "med"
                if i==0 and edge.get("direction") == "both":
                    cxn._element.spPr.ln.append(drawml("headEnd",type="triangle",w=head_size,len=head_size))
                if i==len(coords)-2:
                    cxn._element.spPr.ln.append(drawml("tailEnd",type="triangle",w=head_size,len=head_size))
            if edge.get("label"):
                text=edge["label"]
                units=max(sum(1 if ord(c)>255 else .58 for c in l) for l in text.split("\n"))
                w=max(24,units*13+12); h=17*len(text.split("\n"))
                label=slide.shapes.add_textbox(*coord(lx-w/2,ly-h/2),round(w*scale),round(h*scale))
                label.name="label:"+edge["id"]
                label.shadow.inherit=False
                label.fill.solid();label.fill.fore_color.rgb=RGBColor.from_string("FFFFFF")
                style_text(label,text,13*scale/12700)
        if view.get("nativeGroups") and frames:
            group_pptx_shapes(slide, frames, shapes, pptx_membership(view, nodes, routed))
    deck.save(path)


def main():
    from check_model import check_model
    from visio_export import write_vsdx
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--view",help="export only this view")
    args=parser.parse_args()
    output=args.output
    writers={".drawio":write_drawio,".svg":write_svg,".pptx":write_pptx,".vsdx":write_vsdx}
    fmt=output.suffix.lower()
    try:
        if fmt not in writers:
            raise ValueError("Supported outputs: "+", ".join(writers))
        if output.exists():
            raise FileExistsError(f"Choose a new revision path: {output}")
        model=json.loads(args.model.read_text(encoding="utf-8-sig"))
        errors=check_model(model)
        if errors:
            raise ValueError("\n".join(map(str,errors)))
        views=[v for v in model["views"] if args.view is None or v["id"]==args.view]
        if not views:
            raise ValueError("No matching view")
        if fmt==".svg" and len(views)!=1:
            raise ValueError("Choose one --view ID for SVG")
        # Produce the entire artifact before reserving its final name. Mode
        # 'xb' also prevents two concurrent processes replacing one another.
        fd,filename=tempfile.mkstemp(prefix=".blockwright-",suffix=fmt,dir=output.parent)
        os.close(fd)
        stage=Path(filename)
        try:
            writers[fmt](model,views,stage)
            if os.name=="nt":
                os.rename(stage,output)  # Windows refuses to replace an existing target.
            else:
                try:
                    os.link(stage,output)
                except FileExistsError:
                    raise
                except OSError:  # Filesystems without hard-link support.
                    with stage.open("rb") as src, output.open("xb") as dest:
                        try:
                            shutil.copyfileobj(src,dest)
                        except BaseException:
                            dest.close()
                            output.unlink(missing_ok=True)
                            raise
        finally:
            stage.unlink(missing_ok=True)
        print(output)
        return 0
    except (ValueError, OSError, ImportError, KeyError) as exc:
        print(f"Export failed: {exc}",file=sys.stderr)
        return 1


if __name__=="__main__":
    sys.exit(main())
