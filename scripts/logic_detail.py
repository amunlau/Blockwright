"""Generate a pin-connected, single-bit logic schematic in SVG, PPTX or VSDX."""

import argparse
from collections import Counter
from itertools import combinations
import json
import math
from pathlib import Path
import sys
import io
import xml.etree.ElementTree as ET

from export_diagram import INK, NAVY, sub, xml_bytes
from palette import family_fill


# All normal symbol boxes are 96 x 64 units; a junction box is 8 x 8.
# A pin tuple is (direction, local x, local y).
PINS = {
    "IN": {"Y": ("out", 96, 32)},
    "OUT": {"A": ("in", 0, 32)},
    "JUNCTION": {"I": ("in", 4, 4), "O": ("out", 4, 4)},
    "MUX2": {"A": ("in", 0, 16), "B": ("in", 0, 48), "S": ("in", 48, 64), "Y": ("out", 96, 32)},
    "DFF": {"D": ("in", 0, 16), "CLK": ("in", 0, 48), "Q": ("out", 96, 16)},
    "AND": {"A": ("in", 0, 16), "B": ("in", 0, 48), "Y": ("out", 96, 32)},
    "OR": {"A": ("in", 0, 16), "B": ("in", 0, 48), "Y": ("out", 96, 32)},
    "XOR": {"A": ("in", 0, 16), "B": ("in", 0, 48), "Y": ("out", 96, 32)},
    "NOT": {"A": ("in", 0, 32), "Y": ("out", 96, 32)},
}


def symbol_fill(part):
    kind=part["type"]
    if kind=="JUNCTION":
        return INK
    role={"IN":"interface","OUT":"interface","DFF":"storage","MUX2":"decision"}.get(kind,"compute")
    return family_fill(part.get("colorRole",role))


def pins_for(part):
    pins=PINS[part["type"]]
    if part["type"]!="DFF":
        return pins
    if part.get("edge","rising") not in ("rising","falling"):
        raise ValueError("DFF edge must be rising or falling")
    if type(part.get("invertedOutput",False)) is not bool:
        raise ValueError("DFF invertedOutput must be boolean")
    controls=part.get("async",{})
    if not isinstance(controls,dict) or any(k not in ("PRE","CLR") or type(v) is not int or
                                            v not in (0,1) for k,v in controls.items()):
        raise ValueError("DFF async maps PRE/CLR to explicit active levels 0 or 1")
    pins=dict(pins)
    if part.get("invertedOutput"):
        pins["QN"]=("out",96,48)
    for k in controls:
        pins[k]=("in",48,0 if k=="PRE" else 64)
    return pins


def arc(cx, cy, rx, ry, start=0, end=2*math.pi, steps=24):
    return [(cx+rx*math.cos(start+(end-start)*i/steps),
             cy+ry*math.sin(start+(end-start)*i/steps)) for i in range(steps+1)]


def quad(a, control, b):
    return [tuple((1-t)**2*a[k]+2*(1-t)*t*control[k]+t*t*b[k] for k in (0,1))
            for t in (i/12 for i in range(13))]


def symbol(part):
    """Return closed filled outlines, open strokes, and local labels."""
    kind = part["type"]
    strokes, labels = [], []
    if kind in ("IN", "OUT"):
        outline = [(0,19),(78,19),(96,32),(78,45),(0,45)]
        labels.append((44,32,part.get("label",part["id"]),13))
    elif kind=="JUNCTION":
        return [arc(4,4,3.3,3.3)], [], []
    elif kind=="MUX2":
        outline=[(16,3),(79,14),(79,50),(16,61)]
        strokes=[[(0,16),(16,16)],[(0,48),(16,48)],[(79,32),(96,32)],[(48,55.5),(48,64)]]
        labels=[(30,16,"A·0",12),(30,47,"B·1",12),(48,32,"MUX",13),(57,46,"S",12)]
    elif kind=="DFF":
        extended=part.get("async") or part.get("invertedOutput") or part.get("edge")=="falling"
        if not extended:
            return [[(12,3),(80,3),(80,61),(12,61)]], [
                [(0,16),(12,16)],[(0,48),(12,48)],[(80,16),(96,16)],[(12,41),(20,48),(12,55)]
            ], [(23,16,"D",12),(69,16,"Q",12),(37,47,"CLK",11)]
        top,bottom=9,55
        outline=[(12,top),(80,top),(80,bottom),(12,bottom)]
        bubbles=[]
        falling=part.get("edge")=="falling"
        strokes=[[(0,16),(12,16)],[(0,48),(4 if falling else 12,48)],[(80,16),(96,16)],
                 [(12,42),(19,48),(12,54)]]
        if falling: bubbles.append(arc(8,48,4,4))
        labels=[(22,18,"D",12),(71,18,"Q",12),(35,46,"CLK",11)]
        if part.get("invertedOutput"):
            bubbles.append(arc(84,48,4,4));strokes.append([(88,48),(96,48)])
            labels.append((69,46,"QN",11))
        for pin,active in part.get("async",{}).items():
            boundary=top if pin=="PRE" else bottom
            end=0 if pin=="PRE" else 64
            sign=-1 if pin=="PRE" else 1
            if active==0:bubbles.append(arc(48,boundary+sign*3,3,3))
            strokes.append([(48,end),(48,boundary+sign*6 if active==0 else boundary)])
            labels.append((48,19 if pin=="PRE" else 34,pin,11))
        return [outline,*bubbles],strokes,labels
    elif kind=="NOT":
        outline=[(18,6),(18,58),(71,32)]
        strokes=[[(0,32),(18,32)],[(81,32),(96,32)]]
        return [outline,arc(76,32,5,5)],strokes,[]
    elif kind=="AND":
        outline=[(14,5),(50,5)]+arc(50,32,28,27,-math.pi/2,math.pi/2)+[(14,59)]
        strokes=[[(0,16),(14,16)],[(0,48),(14,48)],[(78,32),(96,32)]]
    else:
        outline=(quad((12,6),(54,2),(81,32))+quad((81,32),(54,62),(12,58))[1:]
                 +quad((12,58),(34,32),(12,6))[1:])
        strokes=[[(0,16),(19,16)],[(0,48),(19,48)],[(81,32),(96,32)]]
        if kind=="XOR": strokes.append(quad((6,6),(28,32),(6,58)))
    return [outline],strokes,labels


def annotations(spec):
    """Read optional left-aligned notes, using the same page coordinates as the wiring."""
    items = spec.get("annotations", [])
    if not isinstance(items, list):
        raise ValueError("annotations must be a list")
    result = []
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Each annotation needs x, y, size and text")
        x, y, size = (item.get(k) for k in ("x", "y", "size"))
        text = item.get("text")
        if not isinstance(text, str) or not text.strip() or len(text.splitlines()) != 1:
            raise ValueError("Each annotation needs one nonempty line of text")
        if not all(type(v) in (float, int) and math.isfinite(v) for v in (x, y, size)) or size <= 0:
            raise ValueError("Annotation coordinates and size must be finite; size must be positive")
        width = sum(1 if ord(c) > 255 else .67 for c in text) * size + 10
        if x < 0 or y < size * .78 or x + width > spec["width"] or y + size * .78 > spec["height"]:
            raise ValueError(f"Annotation extends outside the canvas: {text}")
        result.append((x, y, size, text, width))
    return result


def prepare(spec):
    width,height = spec["width"],spec["height"]
    if not isinstance(spec.get("title"),str) or not spec["title"].strip():
        raise ValueError("Give the schematic a title")
    if not isinstance(spec["parts"],list) or not spec["parts"] or not isinstance(spec["wires"],list) or not spec["wires"]:
        raise ValueError("A local circuit needs symbols and connected wires")
    finite=lambda n: type(n) in (float,int) and math.isfinite(n)
    if not all(finite(n) and n>0 for n in (width,height)):
        raise ValueError("Canvas must have positive finite dimensions")
    if "pptxUnitsPerInch" in spec:
        pptx_units_per_inch(spec)
    annotations(spec)
    parts, pins, rects = {},{},{}
    for p in spec["parts"]:
        uid,kind=p["id"],p["type"]
        if not isinstance(uid,str) or not uid or "." in uid or uid in parts or kind not in PINS:
            raise ValueError(f"Invalid or duplicate symbol {uid!r}, type {kind!r}")
        x,y=p["x"],p["y"]
        w,h=(8,8) if kind=="JUNCTION" else (96,64)
        if not all(map(finite,(x,y))) or min(x,y)<0 or x+w>width or y+h>height:
            raise ValueError(f"Symbol {uid} lies outside the canvas")
        parts[uid]=p
        rects[uid]=(x,y,x+w,y+h)
        for name,(direction,px,py) in pins_for(p).items():
            pins[f"{uid}.{name}"]=(direction,(x+px,y+py))
    for (a,r),(b,s) in combinations(rects.items(),2):
        if max(r[0],s[0])<min(r[2],s[2]) and max(r[1],s[1])<min(r[3],s[3]):
            raise ValueError(f"Overlapping symbols: {a}, {b}")
    targets, outputs, lines = {},Counter(),[]
    segments=[]
    for wire in spec["wires"]:
        a,b=wire["source"],wire["target"]
        if a not in pins or b not in pins or pins[a][0]!="out" or pins[b][0]!="in":
            raise ValueError(f"Expected output → input: {a} → {b}")
        if b in targets:
            raise ValueError(f"Multiple drivers at {b}")
        targets[b]=a
        outputs[a]+=1
        interior=wire.get("points",[])
        if not isinstance(interior,list) or not all(isinstance(pt,list) and len(pt)==2
             and all(map(finite,pt)) and 0<=pt[0]<=width and 0<=pt[1]<=height for pt in interior):
            raise ValueError(f"Invalid or out-of-bounds waypoints: {a} → {b}")
        path=[pins[a][1],*map(tuple,interior),pins[b][1]]
        lines.append((a,b,path))
        for i,(p,q) in enumerate(zip(path,path[1:])):
            if (p[0]==q[0])==(p[1]==q[1]):
                raise ValueError(f"Orthogonal non-zero segments required: {a} → {b}")
            for uid,(x1,y1,x2,y2) in rects.items():
                if parts[uid]["type"]=="JUNCTION" and uid in (a.split(".")[0],b.split(".")[0]):
                    continue
                if p[0]==q[0]:
                    hits=x1<p[0]<x2 and max(y1,min(p[1],q[1]))<min(y2,max(p[1],q[1]))
                else:
                    hits=y1<p[1]<y2 and max(x1,min(p[0],q[0]))<min(x2,max(p[0],q[0]))
                if hits:
                    raise ValueError(f"Wire {a} → {b} crosses symbol {uid}")
            segments.append((len(lines)-1,i,p,q))
    for name,(direction,_) in pins.items():
        if (direction=="in" and name not in targets) or (direction=="out" and not outputs[name]):
            raise ValueError(f"Floating pin {name}")
        kind=parts[name.split(".")[0]]["type"]
        if direction=="out" and outputs[name]>1 and kind!="JUNCTION":
            raise ValueError(f"Add an explicit JUNCTION for fan-out at {name}")
        if kind=="JUNCTION" and direction=="out" and outputs[name]<2:
            raise ValueError(f"JUNCTION {name} needs at least two outgoing wires")
    crossings=set()
    junctions={(p["x"]+4,p["y"]+4):uid for uid,p in parts.items() if p["type"]=="JUNCTION"}
    for (u,i,p,q),(v,j,r,s) in combinations(segments,2):
        vertical=p[0]==q[0]
        if vertical==(r[0]==s[0]):
            axis=1 if vertical else 0
            if p[1-axis]!=r[1-axis]:
                continue
            lo=max(min(p[axis],q[axis]),min(r[axis],s[axis]))
            hi=min(max(p[axis],q[axis]),max(r[axis],s[axis]))
            if lo>hi:
                continue
            if lo<hi:
                raise ValueError(f"Overlapping wire runs: {lines[u][:2]} and {lines[v][:2]}")
            at=(p[0],lo) if vertical else (lo,p[1])
        else:
            at=(p[0],r[1]) if vertical else (r[0],p[1])
            if any(not(min(t[k],z[k])<=at[k]<=max(t[k],z[k]))
                   for t,z in ((p,q),(r,s)) for k in (0,1)):
                continue
        if u==v and abs(i-j)==1:
            continue
        if at in junctions:
            uid=junctions[at]
            if all(any(pin.split(".")[0]==uid for pin in lines[n][:2]) for n in (u,v)):
                continue
        if at in (p,q,r,s):
            raise ValueError(f"Ambiguous wire touch at {at}; use an explicit JUNCTION or reroute")
        crossings.add(at)
    # Detect combinational cycles independently of whether test vectors were supplied.
    inputs={uid:0 for uid,p in parts.items() if p["type"]=="IN"}
    state={uid:0 for uid,p in parts.items() if p["type"]=="DFF"}
    evaluate(parts,targets,inputs,state)
    for i,case in enumerate(spec.get("cases",[]),1):
        inp,old=case["inputs"],case.get("state",{})
        if set(inp)!=set(inputs) or set(old)!=set(state):
            raise ValueError(f"Case {i}: specify every input and DFF state")
        if any(type(v) is not int or v not in (0,1) for v in [*inp.values(),*old.values()]):
            raise ValueError(f"Case {i}: only 0/1 are supported")
        old,before=settle(parts,targets,inp,old)
        after_inputs=inp.copy()
        changes=[(case[k],v) for k,v in (("rising",1),("falling",0)) if k in case]
        if len(changes)>1:raise ValueError(f"Case {i}: specify at most one input transition")
        for pin,level in changes:
            if pin not in inp or inp[pin]==level:
                raise ValueError(f"Case {i}: transition inconsistent with initial input")
            after_inputs[pin]=level
        next_state,active=settle(parts,targets,after_inputs,old)
        for reg in old:
            clk=targets[reg+".CLK"]
            levels=(0,1) if parts[reg].get("edge","rising")=="rising" else (1,0)
            if (before[clk],active[clk])!=levels:
                continue
            if forced(parts[reg],targets,active) is None:
                if forced(parts[reg],targets,before) is not None:
                    raise ValueError(f"{reg}: async release coincides with the active clock edge")
                next_state[reg]=before[targets[reg+".D"]]
        _,values=settle(parts,targets,after_inputs,next_state)
        observed={n:values[targets[n+".A"]] for n,p in parts.items() if p["type"]=="OUT"}
        if observed!=case["expect"]:
            raise ValueError(f"Case {i}: expected {case['expect']}, computed {observed}")
    return parts,pins,lines,sorted(crossings)


def forced(part,targets,values):
    asserted=[key for key,polarity in part.get("async",{}).items()
              if values[targets[part["id"]+"."+key]]==polarity]
    if len(asserted)>1:
        raise ValueError(f"{part['id']}: simultaneous PRE and CLR requires device-specific behavior")
    return (int(asserted[0]=="PRE") if asserted else None)


def settle(parts,targets,inputs,state):
    current=state.copy()
    seen=set()
    while tuple(current.values()) not in seen:
        seen.add(tuple(current.values()))
        values=evaluate(parts,targets,inputs,current)
        updated=current.copy()
        for reg in current:
            override=forced(parts[reg],targets,values)
            if override is not None:
                updated[reg]=override
        if updated==current:return current,values
        current=updated
    raise ValueError("Asynchronous feedback failed to settle")


def evaluate(parts,targets,inputs,state):
    memo,active={},set()
    def value(key):
        if key in memo:
            return memo[key]
        if key in active:
            raise ValueError(f"Combinational cycle at {key}")
        active.add(key)
        uid=key.split(".")[0]
        kind=parts[uid]["type"]
        args={pin:value(targets[uid+"."+pin]) for pin,(d,_,_) in pins_for(parts[uid]).items()
              if d=="in" and kind!="DFF"}
        if kind=="IN": result=inputs[uid]
        elif kind=="DFF": result=1-state[uid] if key.endswith(".QN") else state[uid]
        elif kind=="JUNCTION": result=args["I"]
        elif kind=="MUX2": result=args["B"] if args["S"] else args["A"]
        elif kind=="AND": result=args["A"] & args["B"]
        elif kind=="OR": result=args["A"] | args["B"]
        elif kind=="XOR": result=args["A"] ^ args["B"]
        else: result=1-args["A"]
        active.remove(key)
        memo[key]=result
        return result
    for uid,p in parts.items():
        for pin,(direction,_,_) in pins_for(p).items():
            if direction=="out":
                value(uid+"."+pin)
    return memo


def svg(spec, data):
    parts,pins,wires,crossings=data
    root=ET.Element("svg",xmlns="http://www.w3.org/2000/svg",
                    viewBox=f"0 0 {spec['width']} {spec['height']}",
                    width=str(spec["width"]),height=str(spec["height"]))
    sub(root,"title").text=spec["title"]
    for a,b,points in wires:
        sub(root,"polyline",points=" ".join(f"{x},{y}" for x,y in points),
            fill="none",stroke=NAVY,**{"stroke-width":2,"data-source":a,"data-target":b})
    for x,y in crossings:
        for color,weight in (("white",7),(NAVY,2)):
            sub(root,"line",x1=x-4,y1=y,x2=x+4,y2=y,stroke=color,**{"stroke-width":weight})
    for uid,part in parts.items():
        x,y=part["x"],part["y"]
        group=sub(root,"g",transform=f"translate({x} {y})",**{"data-node":uid,"data-type":part["type"]})
        sub(group,"title").text=part.get("label",uid)
        outlines,strokes,labels=symbol(part)
        for tag,paths in (("polygon",outlines),("polyline",strokes)):
            for coords in paths:
                fill=symbol_fill(part)
                sub(group,tag,points=" ".join(f"{a:.3f},{b:.3f}" for a,b in coords),
                    fill=fill if tag=="polygon" else "none",stroke=NAVY,**{"stroke-width":1.6})
        for lx,ly,label,size in labels:
            sub(group,"text",x=lx,y=ly+size*.34, fill=INK,**{"font-family":"Arial, sans-serif",
                "font-size":size,"text-anchor":"middle"}).text=label
        for name,(d,px,py) in pins_for(part).items():
            sub(group,"circle",cx=px,cy=py,r=0,**{"data-pin":uid+"."+name,"data-direction":d})
    for index, (x, y, size, text, _) in enumerate(annotations(spec)):
        sub(root, "text", x=x, y=y+size*.34, fill=INK,
            **{"font-family":"Microsoft YaHei, Arial, sans-serif", "font-size":size,
               "data-annotation":index}).text = text
    return xml_bytes(root)


def pptx_units_per_inch(spec):
    """Use the requested physical scale, or the legacy 13-inch longest edge."""
    width, height = spec["width"], spec["height"]
    units = spec.get("pptxUnitsPerInch", max(width, height) / 13)
    if type(units) not in (float, int) or not math.isfinite(units) or units <= 0:
        raise ValueError("pptxUnitsPerInch must be a positive finite number")
    if not all(1 <= value / units <= 56 for value in (width, height)):
        raise ValueError("PowerPoint page dimensions must each be between 1 and 56 inches")
    return units


def pptx(spec,data,output):
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_CONNECTOR,MSO_SHAPE
    from pptx.enum.text import PP_ALIGN,MSO_ANCHOR
    from pptx.oxml.xmlchemy import OxmlElement
    from pptx.util import Inches,Pt

    parts,pins,wires,crossings=data
    deck=Presentation()
    factor=Inches(1)/pptx_units_per_inch(spec)
    deck.slide_width=round(factor*spec["width"])
    deck.slide_height=round(factor*spec["height"])
    deck.core_properties.title=spec["title"]
    slide=deck.slides.add_slide(deck.slide_layouts[6])
    slide.name=spec["title"]
    slide.notes_slide.notes_text_frame.text=spec.get("reading") or (
        f"{spec['title']}。从外部输入沿命名引脚读到输出，实心接点表示分支。"
        "时钟三角表示边沿采样，时钟圆点表示下降沿；异步控制圆点表示低电平有效。"
        f"图中电气关系来自所给模型，本次核对了 {len(spec.get('cases',[]))} 组理想单比特向量。")
    def rgb(s):
        return RGBColor.from_string(s.lstrip("#"))
    def dml(tag,**attrs):
        element=OxmlElement("a:"+tag)
        for k,v in attrs.items():
            element.set(k,str(v))
        return element
    def draw_line(p,q,color,width):
        coords=[round(v*factor) for v in (*p,*q)]
        shape=slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT,*coords)
        shape.shadow.inherit=False
        shape.line.color.rgb=rgb(color)
        shape.line.width=round(width*factor)
        return shape
    sites={}
    pending_labels=[]
    for uid,p in parts.items():
        kind=p["type"]
        w,h=(8,8) if kind=="JUNCTION" else (96,64)
        s=slide.shapes.add_shape(MSO_SHAPE.RECTANGLE,
              *(round(v*factor) for v in (p["x"],p["y"],w,h)))
        s.name="symbol:"+uid
        s.shadow.inherit=False
        s.fill.solid();s.fill.fore_color.rgb=rgb(symbol_fill(p))
        s.line.color.rgb=rgb(NAVY);s.line.width=round(1.6*factor)
        geom=dml("custGeom")
        geom.append(dml("avLst"))
        guides=dml("gdLst");geom.append(guides);geom.append(dml("ahLst"))
        cxns=dml("cxnLst");geom.append(cxns)
        # Bind to named electrical pins, independent of visual line endpoints.
        for i,(name,(direction,x,y)) in enumerate(pins_for(p).items()):
            gx,gy=f"pinX{i}",f"pinY{i}"
            guides.append(dml("gd",name=gx,fmla=f"*/ w {x} {w}"))
            guides.append(dml("gd",name=gy,fmla=f"*/ h {y} {h}"))
            angle="3cd4" if y==0 else "cd4" if y==h else ("cd2" if direction=="in" else "0")
            port=dml("cxn",ang=angle);port.append(dml("pos",x=gx,y=gy));cxns.append(port)
            sites[uid+"."+name]=(s,i)
        geom.append(dml("rect",l="l",t="t",r="r",b="b"))
        pathlist=dml("pathLst")
        outlines,strokes,labels=symbol(p)
        for closed,items in ((True,outlines),(False,strokes)):
            for coords in items:
                line=dml("path",w=1000*w,h=1000*h,fill="norm" if closed else "none")
                for i,(x,y) in enumerate(coords):
                    cmd=dml("moveTo" if i==0 else "lnTo")
                    cmd.append(dml("pt",x=round(1000*x),y=round(1000*y)))
                    line.append(cmd)
                if closed: line.append(dml("close"))
                pathlist.append(line)
        geom.append(pathlist)
        s._element.spPr.replace(s._element.spPr.prstGeom,geom)
        for x,y,label,size in labels:
            pending_labels.append((uid,p["x"]+x,p["y"]+y,label,size))
    for a,b,points in wires:
        anchors=[sites[a]]
        for i,(x,y) in enumerate(points[1:-1],1):
            bend=slide.shapes.add_shape(MSO_SHAPE.RECTANGLE,round(x*factor),round(y*factor),1,1)
            bend.name=f"bend:{a}>{b}:{i}"
            bend.shadow.inherit=False;bend.fill.background();bend.line.fill.background()
            anchors.append((bend,0))
        anchors.append(sites[b])
        for i,(p,q) in enumerate(zip(points,points[1:])):
            s=draw_line(p,q,NAVY,2);s.name=f"wire:{a}>{b}:{i+1}"
            s._element.nvCxnSpPr.cNvPr.set("descr",json.dumps({"source":a,"target":b,"segment":i+1}))
            s._connect_begin_to(*anchors[i]);s._connect_end_to(*anchors[i+1])
    for x,y in crossings:
        for color,weight in (("#FFFFFF",7),(NAVY,2)):
            # Decoration only, distinguish crossings from physical junctions.
            width=8 if color==NAVY else 7
            bridge=slide.shapes.add_shape(MSO_SHAPE.RECTANGLE,
                *(round(v*factor) for v in (x-width/2,y-weight/2,width,weight)))
            bridge.name="crossing";bridge.shadow.inherit=False
            bridge.fill.solid();bridge.fill.fore_color.rgb=rgb(color);bridge.line.fill.background()
    for uid,x,y,text,size in pending_labels:
        w=max(size*1.8,len(text)*size*.98);h=size*1.4
        s=slide.shapes.add_textbox(*(round(v*factor) for v in (x-w/2,y-h/2,w,h)))
        s.name="pin-label:"+uid+":"+text
        tf=s.text_frame;tf.word_wrap=False
        tf.margin_left=tf.margin_right=tf.margin_top=tf.margin_bottom=0
        tf.vertical_anchor=MSO_ANCHOR.MIDDLE;tf.text=text
        para=tf.paragraphs[0];para.alignment=PP_ALIGN.CENTER
        para.font.name="Arial";para.font.size=Pt(size*factor/12700);para.font.color.rgb=rgb(INK)
    for index, (x, y, size, text, width) in enumerate(annotations(spec)):
        note = slide.shapes.add_textbox(
            *(round(v*factor) for v in (x, y-.78*size, width, size*1.56)))
        note.name = f"annotation:{index}"
        frame = note.text_frame
        frame.word_wrap = False
        frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
        frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        frame.text = text
        paragraph = frame.paragraphs[0]
        paragraph.alignment = PP_ALIGN.LEFT
        paragraph.font.name = "Microsoft YaHei"
        paragraph.font.size = Pt(size*factor/12700)
        paragraph.font.color.rgb = rgb(INK)
    deck.save(output)


def vsdx(spec,data,output):
    """Preserve named pin glue on a single two-dimensional Visio shape per part."""
    from zipfile import ZipFile
    from figure_visio import add_geometry, add_text, place
    from visio_export import PX, cell, line_record, root, shape_record, user_fields, write_vsdx

    parts,_,wires,crossings=data
    page=root("PageContents")
    shapes,connects=sub(page,"Shapes"),sub(page,"Connects")
    ids={uid:i for i,uid in enumerate(parts,1)}
    sites={uid:list(pins_for(p)) for uid,p in parts.items()}
    labels=[]
    for uid,p in parts.items():
        s=shape_record(shapes,ids[uid],"symbol")
        size=(8,8) if p["type"]=="JUNCTION" else (96,64)
        w,h=size
        place(s,p["x"],p["y"],w,h,spec["height"])
        user_fields(s,{"Id":uid,"Kind":p["type"]})
        cell(s,"FillPattern",1);cell(s,"FillForegnd",symbol_fill(p))
        cell(s,"LinePattern",1);cell(s,"LineColor",NAVY);cell(s,"LineWeight",1.6/PX)
        def position(row,x,y):
            cell(row,"X",x/PX,f"Width*{x/w:.14g}")
            cell(row,"Y",(h-y)/PX,f"Height*{(h-y)/h:.14g}")
        section=sub(s,"Section",N="Connection")
        for i,(_,px,py) in enumerate(pins_for(p).values()):
            row=sub(section,"Row",T="Connection",IX=i)
            position(row,px,py)
            for key in ("DirX","DirY","Type"):
                cell(row,key,0)
        outlines,strokes,texts=symbol(p)
        for i,path in enumerate([*outlines,*strokes]):
            geom=sub(s,"Section",N="Geometry",IX=i)
            closed=i<len(outlines)
            cell(geom,"NoFill",int(not closed))
            if closed:path=[*path,path[0]]
            for j,(px,py) in enumerate(path):
                row=sub(geom,"Row",T="LineTo" if j else "MoveTo",IX=j+1)
                position(row,px,py)
        labels.extend((uid,lx,ly,label,size) for lx,ly,label,size in texts)
    for a,b,path in wires:
        src,sp=a.split(".")
        dst,dp=b.split(".")
        edge={"id":f"{a}>{b}","source":a,"target":b}
        record=(edge,src,dst,(sp,dp),path,None)
        line_record(shapes,connects,len(shapes)+1,ids,record,spec["height"]/PX,sites)
        line=shapes[-1]
        for name,value in (("EndArrow","0"),("LineColor",NAVY)):
            line.find(f"Cell[@N='{name}']").set("V",value)
    for x,y in crossings:
        for color,weight in (("#FFFFFF",7),(NAVY,2)):
            s=shape_record(shapes,len(shapes)+1,"crossing")
            add_geometry(s,"line",([(x-4,y),(x+4,y)],color,weight),spec["height"])
    for uid,lx,ly,label,size in labels:
        p=parts[uid]
        s=shape_record(shapes,len(shapes)+1,"label")
        user_fields(s,{"Id":f"{uid}:{label}"})
        add_text(s,(p["x"]+lx,p["y"]+ly,label,size,INK,"center"),spec["height"])
        ref=f"Sheet.{ids[uid]}!"
        for axis,dim,offset in (("X","Width",lx/96-.5),("Y","Height",.5-ly/64)):
            s.find(f"Cell[@N='Pin{axis}']").set("F",f"{ref}Pin{axis}+{ref}{dim}*({offset:.14g})")
    for index, (x, y, size, text, _) in enumerate(annotations(spec)):
        note = shape_record(shapes,len(shapes)+1,"annotation")
        user_fields(note,{"Id":f"annotation:{index}"})
        add_text(note,(x,y,text,size,INK,"left"),spec["height"])
    view={"id":"logic","title":"Logic","width":spec["width"],"height":spec["height"],"boxes":[],"links":[]}
    shell=io.BytesIO()
    write_vsdx({"nodes":[],"edges":[],"title":spec["title"]},[view],shell)
    with ZipFile(shell) as template, ZipFile(output,"w") as package:
        for part in template.infolist():
            content=xml_bytes(page) if part.filename=="visio/pages/page1.xml" else template.read(part)
            package.writestr(part,content)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model",type=Path)
    parser.add_argument("output",type=Path,nargs="?",help="new .svg, .vsdx or .pptx; omit for check-only")
    args=parser.parse_args()
    spec=json.loads(args.model.read_text(encoding="utf-8-sig"))
    data=prepare(spec)
    if args.output:
        suffix=args.output.suffix.lower()
        if suffix not in (".svg",".pptx",".vsdx"):
            raise ValueError("Choose .svg, .vsdx or .pptx")
        if args.output.exists():
            raise FileExistsError(args.output)
        if suffix in (".pptx",".vsdx"):
            buf=io.BytesIO()
            (pptx if suffix==".pptx" else vsdx)(spec,data,buf)
            payload=buf.getvalue()
        else:
            payload=svg(spec,data)
        with args.output.open("xb") as f:
            try:
                f.write(payload)
            except BaseException:
                f.close();args.output.unlink(missing_ok=True)
                raise
    print(f"{len(data[0])} symbols, {len(data[2])} wires, {len(data[3])} insulated crossings, "
          f"{len(spec.get('cases',[]))} checked vectors")


if __name__=="__main__":
    try:
        main()
    except (ValueError,KeyError,TypeError,OSError,ImportError) as exc:
        sys.exit(f"logic_detail: {exc}")
