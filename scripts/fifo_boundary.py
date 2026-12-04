"""Draw a single-clock ready/valid FIFO and a cycle-checked full-boundary trace."""
import argparse
import json
from pathlib import Path
import sys

from palette import SWATCHES, family_fill
from signal_figure import GRID, INK, MUTED, PAPER, WIRE, accent, need, pptx_bytes, svg_bytes


def pins(count, depth, reset, ready):
    valid = not reset and count > 0
    return {"m_valid": valid, "s_ready": not reset and (count < depth or (ready and valid)),
            "full": count == depth}


def simulate(spec):
    depth, bits = spec["depth"], spec["bits"]
    need(type(depth) is int and 2 <= depth <= 8 and type(bits) is int and 1 <= bits <= 8,
         "This snapshot layout supports 2 to 8 slots and up to 8 bits per word")
    cycles = spec["cycles"]
    need(3 <= len(cycles) <= 16 and cycles[0].get("reset") is True,
         "Give 3 to 16 edges starting in reset")
    slots = [None] * depth
    write_ptr = read_ptr = count = 0
    pending, result, reads = None, [], []
    for idx, cycle in enumerate(cycles):
        data, ready, reset = cycle["write"], cycle["read_ready"], cycle.get("reset", False)
        need(type(ready) is bool and type(reset) is bool, f"E{idx}: handshake levels must be Boolean")
        need(data is None or type(data) is int and 0 <= data < (1 << bits), f"E{idx}: invalid word")
        need(reset or pending is None or data == pending, f"E{idx}: input changed while stalled")
        before = pins(count, depth, reset, ready)
        head = slots[read_ptr] if before["m_valid"] else None
        push = data is not None and before["s_ready"]
        pop = ready and before["m_valid"]
        row = {"pins_before": before, "head_before": head, "push": push, "pop": pop,
               "slots_before": slots.copy(), "wp_before": write_ptr, "rp_before": read_ptr}
        if reset:
            write_ptr = read_ptr = count = 0
        else:
            if pop:
                reads.append(head)
                read_ptr = (read_ptr + 1) % depth
            if push:
                slots[write_ptr] = data
                write_ptr = (write_ptr + 1) % depth
            count += int(push) - int(pop)
        pending = data if not reset and data is not None and not push else None
        after = pins(count, depth, reset, ready)
        row.update(pins_after=after, head_after=slots[read_ptr] if after["m_valid"] else None,
                   slots_after=slots.copy(), wp=write_ptr, rp=read_ptr, count=count)
        result.append(row)
    need(reads == spec["expected_reads"], "Readback differs from the expected word sequence")
    focus = spec["focus_edge"]
    need(type(focus) is int and 0 <= focus < len(cycles), "Focus edge outside trace")
    f = result[focus]
    need(f["push"] and f["pop"] and f["pins_before"]["full"] and f["wp_before"] == f["rp_before"],
         "Focus must be a simultaneous read and write at the full boundary")
    return result


def scene(spec):
    trace = simulate(spec)
    objects = []
    fill = family_fill
    def text(key, x, y, msg, size=14, align="left", color=INK):
        objects.append(("text", key, (x, y, msg, size, color, align)))
    def line(key, points, color=WIRE, thick=1.6):
        objects.append(("line", key, (points, color, thick)))
    def rect(key, x, y, w, h, bg, outline=GRID):
        objects.append(("rect", key, (x, y, w, h, bg, outline)))
    def poly(key, pts, bg, outline=WIRE):
        objects.append(("polygon", key, (pts, bg, outline)))
    def arrow(key, points):
        line(key, points)
        x,y = points[-1]
        px,py = points[-2]
        dx,dy = (x > px)-(x < px), (y > py)-(y < py)
        poly(key+"-end", [(x,y),(x-7*dx+3*dy,y-7*dy-3*dx),
                         (x-7*dx-3*dy,y-7*dy+3*dx)], WIRE)
    def block(key, x, y, w, h, role, title, foot):
        rect(key,x,y,w,h,fill(role),WIRE)
        text(key+"-title",x+w/2,y+14,title,15,"center")
        text(key+"-foot",x+w/2,y+h-12,foot,12,"center")
    def word(value):
        return "X" if value is None else f"{value:0{(spec['bits']+3)//4}X}"

    text("title",28,24,spec["title"],24)
    text("scope",29,52,spec["assumptions"],14,color=MUTED)
    text("panel-a",28,87,"(a)  数据通路与两端握手",18)
    text("panel-b",748,87,"(b)  满时同址读写的槽位快照",18)
    line("top-divider",[(731,78),(731,320)],GRID,1)

    block("source",28,124,150,46,"interface","上游写口","s_valid · s_data")
    block("memory",287,124,157,46,"storage","寄存器阵列 M",f"{spec['depth']} 槽 × {spec['bits']} 位")
    block("sink",553,124,151,46,"interface","下游读口","m_ready · m_data")
    arrow("write-bus",[(178,142),(287,142)])
    text("write-bus-label",232,127,"s_data",13,"center")
    arrow("read-bus",[(444,142),(553,142)])
    text("read-bus-label",497,127,"M[rptr]",13,"center")
    block("writer",28,224,166,48,"control","写接收与写指针","push = s_valid & s_ready")
    block("count",279,224,175,48,"decision","占用计数器","level′ = level + push − pop")
    block("reader",538,224,166,48,"control","读接收与读指针","pop = m_valid & m_ready")
    arrow("s-valid",[(59,170),(59,224)])
    arrow("s-ready",[(145,224),(145,170)])
    text("s-valid-label",32,194,"valid",12)
    text("s-ready-label",154,194,"ready",12)
    arrow("m-valid",[(576,224),(576,170)])
    arrow("m-ready",[(667,170),(667,224)])
    text("m-valid-label",582,195,"valid",12)
    text("m-ready-label",674,195,"ready",12)
    arrow("write-address",[(188,224),(188,198),(316,198),(316,170)])
    text("write-address-label",243,186,"wptr · we=push",12,"center")
    arrow("read-address",[(545,224),(545,198),(419,198),(419,170)])
    text("read-address-label",485,186,"rptr",12,"center")
    arrow("push",[(194,235),(279,235)])
    arrow("pop",[(538,235),(454,235)])
    arrow("full-feedback",[(279,260),(194,260)])
    arrow("nonempty-feedback",[(454,260),(538,260)])
    text("push-label",235,223,"push",12,"center")
    text("pop-label",496,223,"pop",12,"center")
    text("full-label",235,250,"full",12,"center")
    text("nonempty-label",496,250,"level > 0",12,"center")
    arrow("read-lookahead",[(550,272),(550,292),(185,292),(185,272)])
    text("lookahead-label",367,282,"pop  同拍释放槽位",12,"center")
    text("write-rule",29,312,"s_ready = !rst & (!full | pop)",14)
    text("full-rule",368,312,f"full = (level = {spec['depth']})",14,"center")
    text("read-rule",704,312,"m_valid = !rst & (level > 0)",14,"right")

    focus = spec["focus_edge"]
    f = trace[focus]
    text("focus-title",749,119,f"E{focus}   wptr = rptr = {f['wp_before']}，沿前已满",15)
    slot_left, slot_w = 828, 292/spec["depth"]
    for i in range(spec["depth"]):
        cx = slot_left + (i+.5)*slot_w
        text("slot-name",cx,151,f"M[{i}]",13,"center")
        for j, slots in enumerate((f["slots_before"], f["slots_after"])):
            top=163+j*37
            rect("slot",cx-slot_w/2,top,slot_w,31,
                 fill("decision" if i == f["wp_before"] else "storage"),WIRE)
            text("slot-word",cx,top+15,word(slots[i]),16,"center")
    text("before",753,178,"沿前",14)
    text("after",753,215,"沿后",14)
    text("focus-read",749,251,f"沿前接收旧队首 {word(f['head_before'])}，同时写入 {word(spec['cycles'][focus]['write'])}。",14)
    text("focus-next",749,277,f"沿后两指针移到 {f['rp']}，新队首为 {word(f['head_after'])}。",14)

    top = 382
    left, right = 165, 1120
    count = len(trace)
    step = (right-left)/count
    def x(t): return left + step*t
    text("panel-c",28,351,"(c)  从空队列写入、满时停顿到排空",18)
    text("axis-convention",1120,351,"E 为上升沿。握手取沿前值，底部两行记录沿后状态。",13,"right",MUTED)
    rows = ["clk", "rst", "s_valid", "s_ready", "s_data", "m_ready", "m_valid", "m_data", "full", "accept", "count", "ptr"]
    y_by = {k:top+25+i*27 for i,k in enumerate(rows)}
    bottom = y_by["ptr"]+14
    for i in range(count):
        edge_x = x(i+.5)
        line("edge-guide",[(edge_x,top+8),(edge_x,bottom)],GRID,.9)
        text("edge-name",edge_x,top-2,f"E{i}",14,"center",INK if i==focus else MUTED)
    colors = {"clk":"clock", "rst":"control", "s_valid":"control", "s_ready":"interface", "s_data":"data",
              "m_ready":"interface","m_valid":"control","m_data":"data","full":"status",
              "accept":"decision","count":"storage","ptr":"storage"}
    labels = ["clk", "rst", "s_valid", "s_ready", "s_data", "m_ready", "m_valid", "m_data（队首）",
              "full（满标志）", "本沿接收", "沿后 level", "沿后 wptr / rptr"]
    for key,title in zip(rows,labels):
        y=y_by[key]
        rect(key+"-key",29,y-7,6,14,fill(colors[key]),WIRE)
        text(key+"-row",46,y,title,14)
    drivers = []
    for c, r in zip(spec["cycles"],trace):
        for side in ("before","after"):
            drivers.append({"clk":side=="after","rst":c.get("reset",False),"s_valid":c["write"] is not None,"s_data":c["write"],
                            "m_ready":c["read_ready"],"m_data":r["head_"+side],**r["pins_"+side]})
    for key in rows[:-3]:
        values=[s[key] for s in drivers]
        groups=[]
        for i, value in enumerate(values):
            if i==0 or values[i-1]!=value: groups.append([i/2,(i+1)/2,value])
            else: groups[-1][1]=(i+1)/2
        y=y_by[key]
        previous=None
        for a,b,v in groups:
            x1,x2=x(a),x(b)
            if key in ("s_data","m_data"):
                bg=SWATCHES["gray"] if v is None else fill(colors[key])
                poly(key+"-band",[(x1,y),(x1+4,y-9),(x2-4,y-9),(x2,y),(x2-4,y+9),(x1+4,y+9)],bg)
                text(key+"-word",(x1+x2)/2,y,word(v),13,"center")
            else:
                level=y-6 if v else y+6
                points=[(x1,level),(x2,level)]
                if previous is not None: points.insert(0,(x1,previous))
                line(key+"-trace",points,accent(colors[key]),1.9)
                previous=level
    for i,(c,r) in enumerate(zip(spec["cycles"],trace)):
        cx=x(i+.5)
        take = ("写＋读" if r["push"] and r["pop"] else "写" if r["push"] else "读" if r["pop"]
                else "复位" if c.get("reset") else "—")
        if r["pop"] or r["push"]:
            rect("accepted",cx-step*.37,y_by["accept"]-10,step*.74,20,fill("decision" if r["pop"] and r["push"] else "data"),GRID)
        text("take",cx,y_by["accept"],take,13,"center")
        text("count-at-edge",cx,y_by["count"],str(r["count"]),14,"center")
        text("ptr-at-edge",cx,y_by["ptr"],f"{r['wp']} / {r['rp']}",13,"center")
    text("clock-origin",29,bottom+22,"E0 复位并屏蔽握手。X 表示数据无效。push 推进 wptr，pop 推进 rptr，指针按槽数回绕。",14,color=MUTED)
    return objects,bottom+44


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model",type=Path)
    parser.add_argument("output",type=Path,nargs="?")
    args=parser.parse_args()
    spec=json.loads(args.model.read_text(encoding="utf-8-sig"))
    objects,height=scene(spec)
    if args.output:
        from figure_visio import vsdx_bytes
        writers={".svg":svg_bytes,".pptx":pptx_bytes,".vsdx":vsdx_bytes}
        need(args.output.suffix.lower() in writers,"Use PPTX, VSDX or SVG")
        payload=writers[args.output.suffix.lower()](spec,objects,height)
        output=args.output.open("xb")
        try:
            with output:
                output.write(payload)
        except OSError:
            args.output.unlink(missing_ok=True)
            raise
    print(f"{len(spec['cycles'])} checked edges, {len(spec['expected_reads'])} transfers read")


if __name__=="__main__":
    try:
        main()
    except (ValueError,OSError,KeyError,TypeError,ImportError) as error:
        sys.exit(f"fifo_boundary: {error}")
