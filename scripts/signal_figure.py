"""Render declared digital waveforms and bit fields to SVG or editable PowerPoint."""

import argparse
from fractions import Fraction
import io
import json
import math
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

from palette import SWATCHES, family_fill


INK, WIRE, PAPER = (SWATCHES[k] for k in ("ink", "line", "white"))
MUTED, GRID, TEAL = "#4e565a", "#d5d6d7", "#3d6955"
WIDTH, LEFT, RIGHT = 1152, 172, 1108
ROW = 36


def accent(role):
    """An inked version of a pastel fill for thin lines, arrows and small text."""
    base, ink = family_fill(role), INK
    channels = [round(.40*int(base[i:i+2],16) + .60*int(ink[i:i+2],16)) for i in (1,3,5)]
    return "#" + "".join(f"{ch:02x}" for ch in channels)


def field_role(field):
    if "colorRole" in field:
        return field["colorRole"]
    name = (field.get("label","") + " " + field.get("id","")).lower()
    for terms, role in (
        (("标志","状态","校验","flag","status","crc","checksum"),"status"),
        (("长度","计数","数量","length","count"),"control"),
        (("选择","类型","type","opcode"),"decision"),
        (("版本","版号","version","同步","sync","标识","identifier"," id","尾标记","eof","sof"),"interface"),
        (("序号","序列","seq"),"storage"),
        (("保留","reserved","padding"),"neutral"),
    ):
        if any(word in name for word in terms):
            return role
    return "data"


def wave_role(sig):
    if "colorRole" in sig:
        return sig["colorRole"]
    if sig["kind"] == "clock":
        return "clock"
    if sig["kind"] == "bus":
        return "data"
    name = (sig["id"]+" "+sig.get("label","")).lower()
    return "status" if any(s in name for s in ("valid","empty","full","ready","busy","状态","有效")) else "control"


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def integer(value):
    return type(value) is int


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def label(value):
    return isinstance(value, str) and bool(value.strip())


def clock_edges(clock, edge, duration):
    """Interior transitions, using the decimal units of the input trace."""
    need(edge in ("rising", "falling"), "Clock edge must be rising or falling")
    period = Fraction(str(clock["period"]))
    t = Fraction(str(clock["firstRise"]))
    if edge == "falling":
        t = (t + period / 2) % period
    stop = Fraction(str(duration))
    while t < stop:
        if t > 0:
            yield float(t)
        t += period


def near_time(when, candidates):
    """Accept one floating-point rounding step, preferring an exact boundary."""
    closest = min(candidates, key=lambda t: abs(t - when), default=None)
    if closest is not None and abs(closest - when) <= max(math.ulp(closest), math.ulp(when)):
        return closest
    return None


def sample_time(clock, rule, duration):
    edge = rule.get("edge", "rising")
    t = near_time(rule["t"], clock_edges(clock, edge, duration))
    need(t is not None, f"{rule['t']} is not a {edge} {clock['id']} edge")
    return t


def at(signal, when, before):
    # Producers may encode the same decimal transition as 0.3 or 0.1 + 0.2.
    boundary = near_time(when, (row[0] for row in signal["intervals"][1:]))
    if boundary is not None:
        when = boundary
    for left, right, value in signal["intervals"]:
        if (left < when <= right) if before else (left <= when < right):
            return value
    raise ValueError(f"No value at {when} for {signal['id']}")


def check_signals(spec, duration):
    signals = {}
    for sig in spec.get("signals", []):
        key, kind = sig["id"], sig["kind"]
        need(label(key) and key not in signals, f"Invalid or duplicate signal {key}")
        need(kind in ("clock","digital","bus"), f"{key}: unknown waveform {kind}")
        signals[key] = sig
        if kind == "clock":
            period, first = sig["period"], sig["firstRise"]
            need(number(period) and number(first) and period > 0 and 0 <= first < period,
                 f"{key}: invalid clock period or first rising edge")
            need(duration/period <= 200,
                 f"{key}: show a shorter observation window at the original clock period; mark its extent on the overview")
            continue
        if kind == "bus":
            need(integer(sig.get("bits")) and sig["bits"] > 0, f"{key}: invalid bus width")
        previous = 0
        for start, end, val in sig["intervals"]:
            need(number(start) and number(end) and 0 <= start < end <= duration and start == previous,
                 f"{key}: interval gap, overlap, or reversed range at {start}")
            if kind == "digital":
                need(val in ("0","1","X","Z"),f"{key}: unrecognized digital level {val}")
            elif val not in ("X","Z"):
                need(isinstance(val,str) and val.startswith(("0x","0b")), f"{key}: use 0x/0b bus words, X or Z")
                need(0 <= int(val,0) < (1<<sig["bits"]), f"{key}: {val} exceeds {sig['bits']} bits")
            previous = end
        need(previous == duration,f"{key}: intervals must cover the full time axis")
    return signals


def check_handshake(rule, signals, duration):
    """Check a declared synchronous ready/valid trace at its sampling edges."""
    clock, valid, ready = (rule[k] for k in ("clock", "valid", "ready"))
    need(clock in signals and signals[clock]["kind"] == "clock", "Handshake requires a sampling clock")
    need(valid != ready and all(k in signals and signals[k]["kind"] == "digital" for k in (valid, ready)),
         "Handshake needs distinct one-bit valid and ready signals")
    fields = rule["payload"]
    need(isinstance(fields, list) and fields and len(set(fields)) == len(fields)
         and all(k in signals and k not in (valid, ready) and signals[k]["kind"] != "clock" for k in fields),
         "Declare the data and sidebands held with valid")
    reset = rule.get("syncReset")
    if reset is not None:
        need(isinstance(reset, dict) and reset.get("signal") in signals
             and signals[reset["signal"]]["kind"] == "digital" and reset.get("active") in ("0", "1")
             and reset["signal"] not in [valid, ready, *fields], "Invalid handshake syncReset")
    edges = list(clock_edges(signals[clock], rule.get("edge", "rising"), duration))
    need(edges, "No handshake sampling edge in the visible interval")
    pending, accepted = None, []
    for t in edges:
        if reset:
            level = at(signals[reset["signal"]], t, True)
            need(level in ("0", "1"), f"Unknown handshake reset at {t}")
            if level == reset["active"]:
                pending = None
                continue
        v, r = (at(signals[k], t, True) for k in (valid, ready))
        need(v in ("0", "1") and (v == "0" or r in ("0", "1")), f"Unknown handshake at {t}")
        values = [at(signals[k], t, True) for k in fields]
        # Binary and hexadecimal spellings of the same bus value compare equally.
        values = [int(x, 0) if x.startswith(("0b", "0x")) else x for x in values]
        if pending is not None:
            need(v == "1" and pending == values, f"{valid}: stalled valid or payload changed at {t}")
        if v == "1" and r == "1":
            accepted.append(t)
        pending = values if v == "1" and r == "0" else None
    expected = rule.get("acceptedAt")
    if expected is not None:
        need(isinstance(expected, list) and all(number(t) for t in expected)
             and [near_time(t, edges) for t in expected] == accepted,
             f"{valid}: accepted edges are {accepted}, different from acceptedAt")


def validate_model(spec):
    need(label(spec.get("title")) and label(spec.get("assumptions")) and label(spec.get("reading")),
         "Specify title, design assumptions and reading notes")
    panels = spec.get("panels")
    need(isinstance(panels,list) and panels,"At least one panel is required")
    has_time = any(p.get("kind")=="timing" for p in panels)
    duration=spec.get("duration",0)
    if has_time:
        need(number(duration) and duration>0, "Positive timing duration required")
    sigs=check_signals(spec,duration)
    check_ranges=[]
    for p in panels:
        need(label(p.get("title")), "Panel needs a title")
        kind=p["kind"]
        if kind=="fields":
            msb,lsb=p["msb"],p["lsb"]
            need(integer(msb) and integer(lsb) and msb>=lsb>=0, "Bad panel bit range")
            next_bit=msb
            for f in p["fields"]:
                hi,lo=f["msb"],f["lsb"]
                need(label(f.get("label")) and integer(hi) and integer(lo) and
                     hi==next_bit and hi>=lo>=lsb, f"Field gap, overlap or invalid bounds at {f}")
                next_bit=lo-1
            need(next_bit==lsb-1,"Incomplete field coverage")
            check_ranges.append((msb,lsb))
            continue
        need(kind=="timing",f"Unknown panel type {kind!r}")
        rows=p.get("rows")
        need(isinstance(rows,list) and rows and len(set(rows))==len(rows) and all(k in sigs for k in rows),
             "Panel refers to duplicate or unknown signals")
        for handshake in p.get("handshakes", []):
            check_handshake(handshake, sigs, duration)
        for mark in p.get("marks",[]):
            need(number(mark["t"]) and 0<=mark["t"]<=duration and label(mark["label"]),
                 f"Invalid marker {mark}")
        for rule in p.get("samples",[]):
            clk=sigs.get(rule["clock"])
            need(clk and clk["kind"]=="clock","Sampling clock is missing")
            t=rule["t"]
            need(number(t) and 0<t<duration,"Sample must be strictly inside the visible trace")
            t = sample_time(clk, rule, duration)
            need(isinstance(rule.get("condition"),dict) and rule["condition"],"Specify a sample condition")
            need(type(rule.get("accepted")) is bool, "Sample needs boolean accepted")
            status=True
            for k,expected in rule["condition"].items():
                need(k in sigs and sigs[k]["kind"]=="digital" and expected in ("0","1"),
                     "Sample predicates use named 1-bit signals and known levels")
                measured=at(sigs[k],t,True)
                need(measured in ("0","1"),f"Indeterminate sampling condition on {k} at {t}")
                status = status and measured==expected
            need(status==rule["accepted"],f"Sample at {t} disagrees with pre-edge condition")
            for side in ("before","after"):
                for k,expected in rule.get(side,{}).items():
                    need(k in sigs and sigs[k]["kind"]!="clock" and at(sigs[k],t,side=="before")==expected,
                         f"{k} {side} edge {t} differs from the declared sample")
        if "reset" in p:
            rst=p["reset"]
            ck=sigs.get(rst["clock"])
            need(ck and ck["kind"]=="clock" and rst["signal"] in sigs and
                 sigs[rst["signal"]]["kind"]=="digital" and rst["active"] in ("0","1")
                 and isinstance(rst.get("after"),dict) and rst["after"],"Invalid synchronous reset rule")
            tested=0
            for t in clock_edges(ck, rst.get("edge", "rising"), duration):
                if at(sigs[rst["signal"]],t,True)==rst["active"]:
                    tested+=1
                    for k,val in rst["after"].items():
                        need(k in sigs and sigs[k]["kind"]!="clock" and at(sigs[k],t,False)==val,
                             f"Reset at {t} does not produce {k}={val}")
            need(tested>0,"No active reset sampled in the declared trace")
    if "fieldSpan" in spec:
        msb,lsb=spec["fieldSpan"]
        need(integer(msb) and integer(lsb) and msb>=lsb>=0,"Invalid complete field span")
        cursor=msb
        for hi,lo in check_ranges:
            need(hi==cursor, "Field panels overlap or leave a gap")
            cursor=lo-1
        need(cursor==lsb-1,"Field panels do not cover fieldSpan")
    return sigs


def wrap(text,max_units):
    lines=[""]
    width=0.
    for char in text:
        weight=1 if ord(char)>255 else .56
        if char=="\n" or width+weight>max_units:
            lines.append("");width=0
            if char=="\n": continue
        lines[-1]+=char
        width+=weight
    return lines


def make_scene(spec,sigs):
    objects=[]
    def text(key,x,y,value,size=14,color=INK,align="left"):
        objects.append(("text",key,(x,y,str(value),size,color,align)))
    def line(key,coords,color=WIRE,thick=2):
        objects.append(("line",key,(coords,color,thick)))
    def rect(key,x,y,w,h,fill,stroke=GRID):
        objects.append(("rect",key,(x,y,w,h,fill,stroke)))
    def poly(key,coords,fill,stroke=WIRE):
        objects.append(("polygon",key,(coords,fill,stroke)))
    text("figure-title",32,33,spec["title"],24)
    y=60
    for row in wrap(spec["assumptions"],80):
        text("assumptions",32,y,row,14,MUTED);y+=19
    y+=16
    for pi,p in enumerate(spec["panels"],1):
        tag=f"p{pi}"
        text(tag+":title",32,y,p["title"],18);y+=24
        if p.get("note"):
            for row in wrap(p["note"],85):
                text(tag+":note",32,y,row,13,MUTED);y+=18
        if p["kind"]=="fields":
            y+=10
            origin=36
            unit=(RIGHT-origin)/(p["msb"]-p["lsb"]+1)
            for f in p["fields"]:
                count=f["msb"]-f["lsb"]+1
                x=origin+unit*(p["msb"]-f["msb"])
                w=unit*count
                need(w>=35,f"Field {f['label']}: split the panel or use a shorter row")
                text(tag+":bit-start",x+2,y,str(f["msb"]),12,MUTED)
                rect(tag+":field:"+f["label"],x,y+10,w,60,family_fill(field_role(f)),WIRE)
                max_units=max(2,(w-6)/14)
                titles=wrap(f["label"],max_units)
                need(len(titles)<=2,f"Field {f['label']}: give this field more space by grouping fewer bits per row")
                for n,title in enumerate(titles):
                    text(tag+":field-name",x+w/2,y+30+(n-(len(titles)-1)/2)*14,title,14,INK,"center")
                text(tag+":width",x+w/2,y+55,f"{count} bit",12,MUTED,"center")
            text(tag+":lsb",RIGHT-1,y,str(p["lsb"]),12,MUTED,"right")
            y+=94
            continue
        dur=spec["duration"]
        tx=lambda t: LEFT+(RIGHT-LEFT)*t/dur
        y+=10
        top=y+11
        for mark in p.get("marks",[]):
            x=tx(mark["t"])
            text(tag+":mark",x,y,mark["label"],12,MUTED,"center")
            line(tag+":guide",[(x,top),(x,top+ROW*len(p["rows"]))],GRID,.8)
        for ri,key in enumerate(p["rows"]):
            sig=sigs[key];yrow=top+ROW*(ri+.5)
            role=wave_role(sig)
            rect(tag+":family:"+key,32,yrow-7,6,14,family_fill(role),WIRE)
            text(tag+":row:"+key,46,yrow,sig.get("label",key),14)
            base=tag+":"+key
            def v(level):
                return yrow+(-8 if level=="1" else 8 if level=="0" else 0)
            if sig["kind"]=="clock":
                period = Fraction(str(sig["period"]))
                phase = -Fraction(str(sig["firstRise"])) % period
                level = "1" if phase < period / 2 else "0"
                rises = [(t, "1") for t in clock_edges(sig, "rising", dur)]
                falls = [(t, "0") for t in clock_edges(sig, "falling", dur)]
                intervals = []
                start = 0
                for end, next_level in sorted(rises + falls):
                    intervals.append((start, end, level))
                    start, level = end, next_level
                intervals.append((start, dur, level))
            else:
                intervals=sig["intervals"]
            last=None
            for a,b,val in intervals:
                x1,x2=tx(a),tx(b)
                if sig["kind"]=="bus" or val=="X":
                    tilt=min(6,(x2-x1)/4)
                    pts=[(x1,yrow),(x1+tilt,yrow-9),(x2-tilt,yrow-9),(x2,yrow),
                         (x2-tilt,yrow+9),(x1+tilt,yrow+9)]
                    poly(base+":band",pts,family_fill(role) if val not in ("X","Z") else SWATCHES["gray"])
                    need(x2-x1>=len(val)*6.5+6,f"Interval too short to label {key}={val}; widen the time slice")
                    text(base+":value",(x1+x2)/2,yrow,val,12,INK,"center")
                elif val=="Z":
                    x=x1
                    while x<x2:
                        line(base+":z",[(x,yrow),(min(x+6,x2),yrow)],MUTED,1.5);x+=10
                    text(base+":value",(x1+x2)/2,yrow-8,"Z",10,MUTED,"center")
                else:
                    yy=v(val)
                    if last is not None and last in ("0","1") and last!=val:
                        line(base+":transition",[(x1,v(last)),(x1,yy)],accent(role))
                    line(base+":level",[(x1,yy),(x2,yy)],accent(role))
                last=val
        y=top+ROW*len(p["rows"])+8
        if p.get("samples"):
            for sample in p["samples"]:
                t = sample_time(sigs[sample["clock"]], sample, dur)
                x=tx(t); accepted=sample["accepted"]
                poly(tag+":sample",[(x,y-3),(x-4,y+4),(x+4,y+4)],TEAL if accepted else PAPER,
                     TEAL if accepted else MUTED)
            text(tag+":sample-legend",36,y,"采样判定",12,MUTED)
            y+=19
            text(tag+":sample-key",LEFT,y,"实心 = 本沿接受    空心 = 本沿未接受",12,MUTED)
        y+=32
    return objects,y


def svg_bytes(spec,objects,height,*,width=WIDTH):
    root=ET.Element("svg",xmlns="http://www.w3.org/2000/svg",width=str(width),height=str(height),
                    viewBox=f"0 0 {width} {height}")
    ET.SubElement(root,"title").text=spec["title"]
    ET.SubElement(root,"desc").text=spec.get("reading",spec["assumptions"])
    def add(tag,**attrs):
        return ET.SubElement(root,tag,{k:str(v) for k,v in attrs.items()})
    add("rect",x=0,y=0,width=width,height=height,fill=PAPER)
    for kind,key,data in objects:
        ident={"data-object":key}
        if kind=="text":
            x,y,value,size,color,align=data
            add("text",x=x,y=y+size*.35,fill=color,**{"text-anchor":{"left":"start","center":"middle","right":"end"}[align],
                "font-family":"Arial, Microsoft YaHei, sans-serif","font-size":size,**ident}).text=value
        elif kind=="rect":
            x,y,w,h,fill,stroke=data
            add("rect",x=x,y=y,width=w,height=h,fill=fill,stroke=stroke,**ident)
        else:
            coords,first,last=data
            points=" ".join(f"{x:.4f},{y:.4f}" for x,y in coords)
            if kind=="polygon":
                add("polygon",points=points,fill=first,stroke=last,**ident)
            else:
                add("polyline",points=points,fill="none",stroke=first,**{"stroke-width":last,**ident})
    return ET.tostring(root,encoding="utf-8",xml_declaration=True)


def pptx_bytes(spec,objects,height,*,width=WIDTH):
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_CONNECTOR,MSO_SHAPE
    from pptx.enum.text import MSO_ANCHOR,PP_ALIGN
    from pptx.util import Inches,Pt

    deck=Presentation()
    scale=min(Inches(13.33)/width, Inches(54)/height)
    deck.slide_width=round(scale*width)
    deck.slide_height=round(scale*height)
    deck.core_properties.title=spec["title"]
    slide=deck.slides.add_slide(deck.slide_layouts[6])
    slide.name=spec["title"]
    slide.notes_slide.notes_text_frame.text=spec["reading"]+"\n"+spec["assumptions"]
    def color(s): return RGBColor.from_string(s[1:])
    def emu(value): return round(value*scale)
    for i,(kind,key,data) in enumerate(objects):
        if kind=="text":
            x,y,value,size,ink,align=data
            w=max(35,sum(1 if ord(ch)>255 else .67 for ch in value)*size+8);h=size*1.5
            x-=w/2 if align=="center" else w if align=="right" else 0
            shape=slide.shapes.add_textbox(emu(x),emu(y-h/2),emu(w),emu(h))
            tf=shape.text_frame;tf.word_wrap=False;tf.vertical_anchor=MSO_ANCHOR.MIDDLE
            tf.margin_left=tf.margin_right=tf.margin_bottom=tf.margin_top=0
            tf.text=value
            para=tf.paragraphs[0]
            para.alignment={"left":PP_ALIGN.LEFT,"right":PP_ALIGN.RIGHT,"center":PP_ALIGN.CENTER}[align]
            para.font.name="Arial";para.font.size=Pt(size*scale/12700);para.font.color.rgb=color(ink)
        elif kind=="line":
            coords,ink,thick=data
            for j,(a,b) in enumerate(zip(coords,coords[1:])):
                shape=slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT,*map(emu,(*a,*b)))
                shape.name=f"{key}:{i}:{j}";shape.line.color.rgb=color(ink);shape.line.width=emu(thick)
                shape.shadow.inherit=False
            continue
        else:
            if kind=="rect":
                x,y,w,h,fill,stroke=data
                shape=slide.shapes.add_shape(MSO_SHAPE.RECTANGLE,*map(emu,(x,y,w,h)))
            else:
                coords,fill,stroke=data
                builder=slide.shapes.build_freeform(*map(emu,coords[0]))
                builder.add_line_segments([tuple(map(emu,pt)) for pt in coords[1:]],close=True)
                shape=builder.convert_to_shape()
            shape.fill.solid();shape.fill.fore_color.rgb=color(fill)
            shape.line.color.rgb=color(stroke);shape.line.width=emu(1)
        shape.name=f"{key}:{i}"
        shape.shadow.inherit=False
    buffer=io.BytesIO()
    deck.save(buffer)
    return buffer.getvalue()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model",type=Path)
    parser.add_argument("output",nargs="?",type=Path,help="new .pptx, .vsdx or .svg; omit to check")
    args=parser.parse_args()
    spec=json.loads(args.model.read_text(encoding="utf-8-sig"))
    sigs=validate_model(spec)
    objects,height=make_scene(spec,sigs)
    if args.output:
        suffix=args.output.suffix.lower()
        from figure_visio import vsdx_bytes
        writers = {".svg":svg_bytes, ".pptx":pptx_bytes, ".vsdx":vsdx_bytes}
        need(suffix in writers,"Use .svg, .vsdx or .pptx")
        if args.output.exists(): raise FileExistsError(args.output)
        payload=writers[suffix](spec,objects,height)
        with args.output.open("xb") as f:
            try:
                f.write(payload)
            except BaseException:
                f.close();args.output.unlink(missing_ok=True)
                raise
    print(f"{len(spec['panels'])} panels, {len(sigs)} signal definitions, {len(objects)} drawing objects")


if __name__=="__main__":
    try:
        main()
    except (ValueError,TypeError,KeyError,ImportError,OSError) as err:
        sys.exit(f"signal_figure: {err}")
