"""Generate an input-buffered switch with a spatial selection array and an ACK tree."""

import argparse
import json
import sys
from pathlib import Path

from check_model import check_model


def settings(config):
    if not isinstance(config, dict):
        raise ValueError("configuration must be an object")
    limits = {"rows": (2, 8), "columns": (2, 8), "payload_bits": (1, 512)}
    expected = set(limits) | {"detail_row", "detail_column"}
    if set(config) - {"node_fills"} != expected:
        raise ValueError("configuration requires " + ", ".join(sorted(expected)) + "; node_fills is optional")
    if not isinstance(config.get("node_fills", {}), dict):
        raise ValueError("node_fills must map node IDs to #RRGGBB fills")
    for name, (lo, hi) in limits.items():
        if type(config[name]) is not int or not lo <= config[name] <= hi:
            raise ValueError(f"{name} must be an integer from {lo} to {hi}")
    for name, size in (("detail_row", "rows"), ("detail_column", "columns")):
        if type(config[name]) is not int or not 0 <= config[name] < config[size]:
            raise ValueError(f"{name} must be an index in {size}")
    return config


def tile(r, c):
    return f"tile_{r}_{c}"


def box(view, name, x, y, w, h):
    view["boxes"].append(dict(node=name, x=x, y=y, w=w, h=h))


def link(view, name, x, y, sides=("right", "left"), **options):
    view["links"].append(dict(edge=name, fromSide=sides[0], toSide=sides[1],
                              labelX=x, labelY=y, **options))


def step(text, *edges):
    return {"text": text, "edges": list(edges)}


class Switch:
    def __init__(self, config):
        config = settings(config)
        self.rows, self.cols = config["rows"], config["columns"]
        self.row, self.col = config["detail_row"], config["detail_column"]
        payload = config["payload_bits"]
        self.row_width = 1 + (self.cols - 1).bit_length() + payload
        self.winner_width = 1 + (self.rows - 1).bit_length() + payload
        self.payload = payload
        self.nodes = {}
        self.model = {
            "title": f"{self.rows} 入 {self.cols} 出单播交换阵列",
            "description": "单时钟，输入保持队首，出口每周期可接收一个字。有效目的地址落在已配置的出口范围内。上方行固定优先；单周期组合选择与确认，无流水寄存器。布局用于说明逻辑连接。",
            "evidence": {"*": {"status": "design", "note": "本练习的独立设计约定；参数、优先级与数据通路均由本配置生成。"}},
            "nodes": [], "edges": [], "views": [],
        }

    def node(self, name, label, parent=None, role=None):
        record = {"id": name, "label": label, "ports": []}
        if parent:
            record["parent"] = parent
        if role:
            record["colorRole"] = role
        self.nodes[name] = record
        self.model["nodes"].append(record)

    def edge(self, name, source, target, label, protocol, width, kind="data"):
        for endpoint, direction in ((source, "out"), (target, "in")):
            obj, port = endpoint.split(".")
            value = dict(id=port, direction=direction, width=width, protocol=protocol)
            ports = self.nodes[obj]["ports"]
            existing = next((p for p in ports if p["id"] == port), None)
            if existing is None:
                ports.append(value)
            elif existing != value:
                raise ValueError(f"conflicting port definition for {endpoint}")
        self.model["edges"].append(dict(id=name, source=source, target=target,
                                        label=label, kind=kind))

    def view(self, name, title, width, height, steps, boundary):
        page = {"id": name, "title": title, "width": width, "height": height,
                "boxes": [], "links": [], "explanation": {
                    "question": title, "steps": steps, "boundary": boundary}}
        self.model["views"].append(page)
        return page

    def matrix(self):
        r, c = self.row, self.col
        self.node("fabric", "交换矩阵    队首沿行向右传递，胜者沿列向下传递")
        w, h = max(955, 400 + 162*(self.cols-1)), max(580, 350 + 96*(self.rows-1))
        view = self.view("matrix", "多个输入如何在同一周期选择不同出口？", w, h, [
            step(f"I{r} 的队首带目标列编号，从第 0 列送至第 {c} 列；其它列也看见同一个队首。", *(f"row_{r}_{j}" for j in range(c+1))),
            step(f"第 {c} 列从空胜者开始，自上而下保留首个有效且命中的输入。", *(f"north_{i}_{c}" for i in range(self.rows))),
            step(f"O{c} 接收最终胜者及其源编号；返回确认见最后一页。", f"out_{c}")],
            "R 携带 valid、目标列和载荷，W 携带 valid、胜者行号和载荷；行列均为同一时钟域内的组合通路。")
        x0, y0, dx, dy, bw, bh = 256, 164, 162, 96, 82, 46
        bottom = y0+(self.rows-1)*dy+bh
        last_x = x0+(self.cols-1)*dx
        box(view, "fabric", 184, 23, last_x+bw+37-184, bottom+21-23)
        for j in range(self.cols):
            x = x0+j*dx
            self.node(f"column_{j}", f"出口 O{j} 的选择链    上方有效优先", "fabric")
            self.node(f"seed{j}", f"空胜者 {j}", f"column_{j}", role="status")
            self.node(f"o{j}", f"O{j}\n接收胜者", role="interface")
            box(view, f"seed{j}", x, 79, bw, 34)
            box(view, f"o{j}", x-6, bottom+76, bw+12, 50)
        for i in range(self.rows):
            self.node(f"i{i}", f"I{i}\n输入队列", role="storage")
            y = y0+i*dy
            box(view, f"i{i}", 30, y-2, 96, bh+4)
            for j in range(self.cols):
                x = x0+j*dx
                cell = tile(i,j)
                self.node(cell, f"T[{i},{j}]", f"column_{j}", role="compute")
                box(view, cell, x, y, bw, bh)
                west = f"i{i}.head" if j==0 else tile(i,j-1)+".east"
                north = f"seed{j}.empty" if i==0 else tile(i-1,j)+".south"
                self.edge(f"row_{i}_{j}", west, cell+".west", f"R{i}", "offer", self.row_width)
                self.edge(f"north_{i}_{j}", north, cell+".north", f"W{j}", "winner", self.winner_width)
                label_x = 213 if j==0 else (2*x-dx+bw)/2
                link(view, f"row_{i}_{j}", label_x, y+bh/2-13)
                upper_y = 113 if i==0 else y-dy+bh
                link(view, f"north_{i}_{j}", x+bw/2+23,(upper_y+y)/2, ("bottom","top"))
        for j in range(self.cols):
            self.edge(f"out_{j}", tile(self.rows-1,j)+".south",f"o{j}.word",
                      f"W{j}","winner",self.winner_width)
            link(view,f"out_{j}",x0+j*dx+bw/2+23,bottom+54,("bottom","top"))

    def column(self):
        c = self.col
        tail = 146+(self.rows-1)*89+44
        height = tail+140
        view = self.view("column", f"多个输入争用 O{c} 时，谁能通过？", 856, height, [
            step(f"每行把队首送至 T[r,{c}]，该单元比较目的地址与常数 {c}。", *(f"row_{i}_{c}" for i in range(self.rows))),
            step("上方已选出有效记录时，本行只向下传递它。只有上方无胜者时，本行的有效命中才能接管。", *(f"north_{i}_{c}" for i in range(self.rows))),
            step(f"若 I0、I1 同周期都请求 O{c}，下方单元保留 I0。I1 继续保持队首；固定优先级允许饥饿。", f"out_{c}")],
            "本页只展开一个出口；其它出口有各自的列选择链。R 为 valid、dst 与载荷，W 为 valid、源编号与载荷。")
        box(view,f"column_{c}",391,16,440,tail+20-16)
        box(view,f"seed{c}",512,67,122,37)
        for i in range(self.rows):
            y = 146+i*89
            left = tile(i,c-1) if c else f"i{i}"
            box(view,left,85,y,123,44)
            box(view,tile(i,c),512,y,122,44)
            link(view,f"row_{i}_{c}",304,y+8)
            link(view,f"north_{i}_{c}",604,y-19,("bottom","top"))
        box(view,f"o{c}",512,tail+64,122,50)
        link(view,f"out_{c}",604,tail+34,("bottom","top"))

    def detail(self):
        r, c = self.row, self.col
        cell = tile(r,c)
        names = {n: f"{cell}_{n}" for n in ("west","east","match","candidate","north","pick","south")}
        view = self.view("tile", f"T[{r},{c}] 怎样比较目标列并保留高优先级输入？", 944, 510, [
            step(f"行接口给出 valid、dst 和载荷；比较器检查 valid 且 dst={c}。", "local_decode"),
            step(f"命中位与载荷组成候选记录，其源编号硬连为 {r}。", "local_hit","local_data"),
            step("列选择器优先采用有效的上方记录，否则采用本格候选。两者均无效时，输出也无效。", "local_prior","local_candidate","local_winner")],
            "端口 W、N、S 对应矩阵页本格的 west、north、south。E 在最后一列省略；其它列向右原样传递队首。")
        box(view,cell,22,20,900,465)
        entries = [
            ("west","W 行输入\nvalid / dst / data",60,192,153,60),
            ("match",f"目的比较\nvalid 且 dst = {c}",317,99,156,62),
            ("candidate",f"组装本行候选\n源编号 = {r}",318,286,155,68),
            ("north","N 上方胜者",550,99,161,62),
            ("pick","列选择器\n上方有效优先",550,286,161,68),
            ("south","S 下方胜者",785,286,110,68)]
        if c < self.cols-1:
            entries.append(("east","E 行输出\n原样传递",60,386,153,57))
        roles = {"west":"interface", "east":"interface", "north":"interface", "south":"interface",
                 "match":"decision", "candidate":"data", "pick":"control"}
        for key,title,x,y,w,h in entries:
            self.node(names[key],title,cell,role=roles[key])
            box(view,names[key],x,y,w,h)
        # Local boundary proxies map directed internal pins to stable external pins.
        mappings = {"west":names["west"]+".offer", "north":names["north"]+".prior",
                    "south":names["south"]+".word"}
        if c < self.cols-1:
            mappings["east"] = names["east"]+".word"
        self.nodes[cell]["interface_map"] = mappings
        def wire(key, src, dst, label, protocol, width, x, y, sides=("right","left"), **options):
            a, pa = src.split(".")
            b, pb = dst.split(".")
            self.edge(key,names[a]+"."+pa,names[b]+"."+pb,label,protocol,width)
            link(view,key,x,y,sides,**options)
        wire("local_decode","west.offer","match.offer","R","offer",self.row_width,258,115,
             points=[[258,222],[258,130]])
        wire("local_data","west.data","candidate.payload","data","payload",self.payload,263,306,
             fromPos=.82, points=[[285,241.2],[285,320]])
        wire("local_hit","match.hit","candidate.hit","命中","bit",1,428,224,("bottom","top"))
        wire("local_candidate","candidate.word","pick.local","候选","winner",self.winner_width,510,304)
        wire("local_prior","north.prior","pick.prior","上方胜者","winner",self.winner_width,671,223,("bottom","top"))
        wire("local_winner","pick.word","south.word","W","winner",self.winner_width,748,306)
        if c < self.cols-1:
            wire("local_east","west.offer","east.word","R","offer",self.row_width,157,321,("bottom","top"))

    def returns(self):
        # Each egress decodes its winning source into an independent row mask.
        # Adjacent leaves reduce pairwise; an odd leaf advances without copying.
        w = max(956, 180*self.cols+108, 155*self.rows+80)
        height = 454 + 82*((self.cols-1).bit_length()-1)
        self.node("returns","确认归并树")
        view = self.view("ack-tree", "出口接收后，哪些输入可以弹出队首？", w, height, [],
                         "每个输入每周期仅提出一个目的地址，每个出口每周期接收一个胜者；因此同一输入不会被两个出口同时确认。")
        pitch = (w-96)/self.cols
        current = []
        for j in range(self.cols):
            x = 48+pitch*(j+.5)
            box(view,f"o{j}",x-52,27,104,46)
            current.append((f"o{j}.mask",x))
        leaf_ids, mid_ids = [], []
        target_y, level = 157, 0
        self.node("acksplit","按行取位\nack[r] → pop[r]","returns", role="control")
        box(view,"returns",19,96,w-38,height-232)
        while len(current)>1:
            following = []
            for j in range(0,len(current),2):
                if j+1==len(current):
                    following.append(current[j])
                    continue
                a,b = current[j:j+2]
                x = (a[1]+b[1])/2
                key = f"or_{level}_{j//2}"
                self.node(key,"按位 OR","returns", role="compute")
                box(view,key,x-53,target_y,106,38)
                for side,(src,sx),fraction in (("l",a,.2),("r",b,.8)):
                    edge = f"ack_{key}_{side}"
                    source_node = src.split(".")[0]
                    leaf = source_node[1:].isdigit()
                    label = f"M{source_node[1:]}" if leaf else "掩码"
                    self.edge(edge,src,key+"."+side,label,"ack-mask",self.rows,"control")
                    start = next(b for b in view["boxes"] if b["node"]==source_node)
                    start_y = start["y"]+start["h"]
                    bend = target_y-18
                    target_x = x-53+106*fraction
                    link(view,edge,sx+20,(start_y+bend)/2,("bottom","top"),
                         toPos=fraction,points=[[sx,bend],[target_x,bend]])
                    (leaf_ids if leaf else mid_ids).append(edge)
                following.append((key+".mask",x))
            current = following
            level+=1
            target_y+=82
        root, x = current[0]
        box(view,"acksplit",x-88,target_y,176,56)
        self.edge("ack_root",root,"acksplit.all","ack","ack-mask",self.rows,"control")
        link(view,"ack_root",x+28,target_y-22,("bottom","top"))
        for i in range(self.rows):
            cx = 43+(w-86)*(i+.5)/self.rows
            box(view,f"i{i}",cx-47,height-66,94,48)
            edge = f"pop_{i}"
            self.edge(edge,f"acksplit.r{i}",f"i{i}.pop",f"bit {i}","bit",1,"feedback")
            frac=(i+.5)/self.rows
            sx = x-88+176*frac
            # Order the bends so the outward fan-out forms nested branches.
            lane = height-96 - 10*abs(i-(self.rows-1)/2)
            points = [] if abs(cx-sx)<.001 else [[sx,lane],[cx,lane]]
            link(view,edge,cx+32,height-84,("bottom","top"),fromPos=frac,points=points)
        view["explanation"]["steps"] = [
            step("O[j] 收到有效胜者时，仅令掩码 Mj 的源编号位为 1。无有效胜者时整条掩码为 0。",*leaf_ids),
            step("各级对两条掩码逐位取或，未配对的支路直接进入上一级。根掩码保留所有成功输入。",*mid_ids,"ack_root"),
            step("第 r 位为 1 时 I[r] 在时钟沿出队；为 0 时保留数据、有效位和目的地址，再参与下一周期。",*(f"pop_{i}" for i in range(self.rows)))]


def generate(config):
    fabric = Switch(config)
    fabric.matrix()
    fabric.column()
    fabric.detail()
    fabric.returns()
    for name, fill in config.get("node_fills", {}).items():
        if name not in fabric.nodes:
            raise ValueError(f"node_fills: no generated node named {name!r}")
        fabric.nodes[name]["fill"] = fill
    errors = check_model(fabric.model)
    if errors:
        raise ValueError("\n".join(errors))
    return fabric.model


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config",type=Path)
    parser.add_argument("output",type=Path)
    args = parser.parse_args()
    try:
        model = generate(json.loads(args.config.read_text(encoding="utf-8-sig")))
        with args.output.open("x",encoding="utf-8") as out:
            json.dump(model,out,ensure_ascii=False,indent=2)
            out.write("\n")
    except (OSError, ValueError) as error:
        parser.exit(1, f"topology: {error}\n")
    print(args.output)


if __name__=="__main__":
    sys.exit(main())
