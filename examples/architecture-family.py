"""Generate six editable architecture views of one teaching design."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_model import check_model, model_warnings
from layout_view import position_labels, route


# Labels on one instance stay identical in every view.
BLOCKS = [
    ("src", "板外样本源\n可暂停", "interface", "sample_clk"),
    ("cap", "PL 采集口\n单拍握手", "data", "sample_clk"),
    ("fifo", "PL 异步 FIFO\n16 × 32 bit\n同步对端 Gray 指针", "storage", "sample_clk / axi_clk"),
    ("dma", "PL 写引擎\nWDATA 32 位\n单事务在途", "compute", "axi_clk"),
    ("reg", "PL 寄存器\n地址 / 长度", "control", "axi_clk"),
    ("cpu", "PS 处理器\n配置 / 完成", "control", "axi_clk 接口"),
    ("ic", "PS 存储互连\nVALID 随各通道载荷\nREADY 由接收端返回", "interface", "axi_clk"),
    ("ddr", "PS DDR 控制器\n地址映射 / PHY", "storage", "axi_clk 接口"),
    ("mem", "板外 DDR\n样本缓冲区", "storage", "DDR 器件接口"),
    ("sc", "样本时钟源\n40 MHz", "clock", "sample_clk"),
    ("ac", "系统时钟源\n100 MHz", "clock", "axi_clk"),
    ("por", "上电复位\nPOR", "control", "异步源"),
    ("reset", "采集复位控制\n请求保持", "control", "常开控制"),
    ("sr", "写域释放器\n异步置位\n随 sample_clk 释放", "clock", "sample_clk"),
    ("ar", "读域释放器\n异步置位\n随 axi_clk 释放", "clock", "axi_clk"),
]

# Each row is (id, source port, target port, visible label, kind, protocol, payload width).
# A group of independent AXI signals is an interface abstraction, with width omitted.
NETS = [
    ("sample", "src.sample", "cap.pin", "样本 / V", "data", "sample+valid", 32),
    ("pinready", "cap.pin_r", "src.ready", "R", "backpressure", "ready", 1),
    ("push", "cap.out", "fifo.wdata", "写载荷 / V", "data", "sample+valid", 32),
    ("space", "fifo.wready", "cap.ready", "写侧 R", "backpressure", "ready", 1),
    ("pop", "fifo.rdata", "dma.sdata", "读载荷 / V", "data", "sample+valid", 32),
    ("take", "dma.sready", "fifo.rready", "读侧 R", "backpressure", "ready", 1),
    ("configure", "cpu.mmio", "reg.req", "MMIO 写请求", "request", "MMIO write request", None),
    ("cfgreply", "reg.resp", "cpu.mmioresp", "MMIO 写响应", "reply", "MMIO write response", None),
    ("command", "reg.cmd", "dma.cmd", "参数 / 启动", "control", "register command", None),
    ("aw", "dma.aw", "ic.awin", "AW 地址", "request", "AXI4 AW payload", None),
    ("w", "dma.w", "ic.win", "W", "data", "AXI4 W payload", 32),
    ("b", "ic.bout", "dma.b", "B 响应", "feedback", "AXI4 B payload", None),
    ("maw", "ic.awout", "ddr.aw", "AW 地址", "request", "AXI4 AW payload", None),
    ("mw", "ic.wout", "ddr.w", "W", "data", "AXI4 W payload", 32),
    ("mb", "ddr.b", "ic.bin", "B 响应", "feedback", "AXI4 B payload", None),
    ("store", "ddr.dq", "mem.dq", "DDR 写入", "data", "DDR write operation", None),
    ("irq", "dma.irq", "cpu.irq", "完成 / 出错 IRQ", "event", "interrupt", 1),
    ("c_cap", "sc.clk", "cap.clk", "采集时钟", "clock", "clock", 1),
    ("c_wr", "sc.clk", "fifo.wclk", "写时钟", "clock", "clock", 1),
    ("c_rd", "ac.clk", "fifo.rclk", "读时钟", "clock", "clock", 1),
    ("c_dma", "ac.clk", "dma.clk", "总线时钟", "clock", "clock", 1),
    ("c_sr", "sc.clk", "sr.clk", "写域时钟", "clock", "clock", 1),
    ("c_ar", "ac.clk", "ar.clk", "读域时钟", "clock", "clock", 1),
    ("hard", "por.req", "reset.por", "上电请求", "reset", "reset request", 1),
    ("soft", "reg.reset_req", "reset.soft", "空闲时维护请求", "reset", "reset request", 1),
    ("rs", "reset.req", "sr.arst", "异步置位", "reset", "reset request", 1),
    ("ra", "reset.req", "ar.arst", "异步置位", "reset", "reset request", 1),
    ("wrst", "sr.rst", "fifo.wrst", "写口复位", "reset", "sync release", 1),
    ("rrst", "ar.rst", "fifo.rrst", "读口复位", "reset", "sync release", 1),
    ("caprst", "sr.rst", "cap.rst", "采集复位", "reset", "sync release", 1),
    ("dmarst", "ar.rst", "dma.rst", "写引擎复位", "reset", "sync release", 1),
]


GRID = {
    "top": [["src", "cap", "fifo"], ["cpu", "reg", "dma"], ["mem", "ddr", "ic"]],
    "system": [["src", "cap", "fifo"], ["cpu", "reg", "dma"]],
    "interconnect": [["dma", "ic"], ["mem", "ddr"]],
    "clock": [["sc", "cap", "fifo"], [None, "ac", "dma"]],
    "reset": [["por", "sc", "sr", "cap"], [None, "reset", None, "fifo"],
              ["reg", "ac", "ar", "dma"]],
    "platform": [["cpu", "reg", "dma"], [None, "ddr", "ic"]],
}


def place_page(page, nodes, edges):
    """Fold the main path into rows and reserve room for each interface label."""
    grid = GRID[page["id"]]
    cells = {node: (col, row) for row, items in enumerate(grid)
             for col, node in enumerate(items) if node is not None}
    boxes = {box["node"]: box for box in page["boxes"]}
    if boxes.keys() != cells.keys():
        raise ValueError(f"{page['id']}: displayed nodes differ from the layout")
    # Three independently acknowledged AXI write channels need separate tracks.
    width, height = (230, 124) if page["id"] == "interconnect" else (160, 70)
    for box in boxes.values():
        col, row = cells[box["node"]]
        box.update(x=44 + col * (width + 118), y=44 + row * (height + 94), w=width, h=height)
    page["width"] = max(box["x"] + box["w"] for box in boxes.values()) + 44
    page["height"] = max(box["y"] + box["h"] for box in boxes.values()) + 44
    links = {link["edge"]: link for link in page["links"]}
    for key, link in links.items():
        edge = edges[key]
        x1, y1 = cells[edge["source"].split(".")[0]]
        x2, y2 = cells[edge["target"].split(".")[0]]
        if y1 == y2 and abs(x2 - x1) > 1:
            sides = ("bottom", "bottom")
        elif x1 == x2:
            sides = ("bottom", "top") if y2 > y1 else ("top", "bottom")
        elif y1 == y2:
            sides = ("right", "left") if x2 > x1 else ("left", "right")
        else:
            sides = ("right" if x2 > x1 else "left", "top" if y2 > y1 else "bottom")
        link.update(fromSide=sides[0], toSide=sides[1])
    route(page, boxes, links, edges, set(), nodes, {})
    missing = position_labels(page, boxes, links, edges)
    if missing:
        raise ValueError(f"{page['id']}: no room for labels {missing}")


def build():
    nodes = {key: {"id": key, "label": label, "colorRole": role,
                   "domain": domain, "ports": []} for key, label, role, domain in BLOCKS}
    edges = {}
    for key, src, dst, label, kind, protocol, width in NETS:
        edges[key] = dict(id=key, source=src, target=dst, label=label, kind=kind)
        for endpoint, direction in ((src, "out"), (dst, "in")):
            node, pin = endpoint.split(".")
            port = dict(id=pin, direction=direction, protocol=protocol)
            if width is not None:
                port["width"] = width
            if port not in nodes[node]["ports"]:
                nodes[node]["ports"].append(port)

    model = {
        "title": "PS/PL 双时钟采集系统",
        "description": "教学方案。AXI 通道箭头表示载荷方向，VALID 同向，READY 反向，各通道独立握手。FIFO 两侧按本域有效沿握手。32 位为数据载荷宽度。DDR 写入表示控制器完成的存储操作。两个时钟独立。上电或维护复位时系统处于停流状态，重新开放流量前两侧均须就绪。",
        "evidence": {"*": {"status": "design", "note": "人为构造的教学方案；频率、接口及复位策略仅适用于此例。"}},
        "nodes": list(nodes.values()), "edges": list(edges.values()), "views": [],
    }

    # The reading steps select visible edges, avoiding silent loss of return paths.
    def view(key, title, question, steps, boundary):
        visible = list(dict.fromkeys(net for _, ids in steps for net in ids.split()))
        boxes = list(dict.fromkeys(edges[net][end].split(".")[0]
                     for net in visible for end in ("source", "target")))
        model["views"].append({
            "id": key, "title": title,
            "boxes": [{"node": node} for node in boxes],
            "links": [{"edge": net} for net in visible],
            "explanation": {"question": question,
                            "steps": [{"text": text, "edges": ids.split()} for text, ids in steps],
                            "boundary": boundary},
        })

    view("top", "顶层 · 板外 I/O 与 PS、PL 模块", "样本从哪一侧进入，最后存到哪里？", [
        ("板外源送来样本，PL 采集口写入双时钟 FIFO。", "sample push"),
        ("写引擎取样，经 PS 互连向 DDR 控制器发出写数据。控制器把载荷写入外存。", "pop w mw store"),
        ("PS 用寄存器给写引擎装载地址、长度并启动。", "configure command"),
    ], "边只选该层的代表载荷和命令；写地址、响应和流控在相应展开页。")
    view("system", "系统 · 一个样本与两侧反压", "下游停顿时，背压如何传到板外？", [
        ("每侧在本域有效沿 V 与 R 同为 1 时接受一个样本。", "sample pinready push space"),
        ("写引擎忙时收回读侧就绪，读口保持数据。FIFO 填满后写口拉低就绪，采集口限制上游。", "pop take"),
        ("PS 写入启动参数，完成或错误由中断报告。", "configure command irq"),
    ], "可暂停源保证在 V=1、R=0 时稳定保持数据与 V。独立时钟下满空标志的可见时间不同。")
    view("interconnect", "互连 · AXI4 写地址、数据与响应", "一次内存写的三条通道分别经过谁？", [
        ("写引擎是发起方，经互连分别送出 AW 地址与 W 数据。两通道可独立推进。", "aw w maw mw"),
        ("目标接收所需地址和最终数据拍后返回 B 响应，反向经过互连交还写引擎。", "mb b"),
        ("DDR 控制器将地址映射为实际存储访问；B 不用于判定芯片引脚上的精确写入时刻。", "store"),
    ], "每条通道箭头表示载荷方向，VALID 同向、READY 反向；本例写引擎仅允许一笔写事务在途。")
    view("clock", "时钟域 · 独立时钟与异步 FIFO", "数据何处跨域，哪一侧能使用哪一个标志？", [
        ("40 MHz 样本时钟驱动采集口和 FIFO 写侧。写侧就绪在样本域使用。", "c_cap c_wr push space"),
        ("100 MHz 系统时钟驱动 FIFO 读侧和写引擎。读侧就绪在系统域使用。", "c_rd c_dma pop take"),
    ], "本例用双口存储传送载荷，两侧各自同步对端 Gray 指针，在本域生成满或空标志；外部握手按各自的时钟采样。")
    view("reset", "复位 · 两个域分别释放", "哪一个复位请求影响哪些端口？", [
        ("上电或软件维护触发采集子系统复位；软件须先停流并等待引擎无在途写入。", "hard soft"),
        ("请求向两个域的释放器断言，解除后各自随本域时钟同步释放。", "rs ra c_sr c_ar"),
        ("每域只驱动本域消费端及 FIFO 对应侧，重启前先确认两侧就绪。", "wrst rrst caprst dmarst"),
    ], "维护复位前须排空 FIFO 并完成在途写事务。寄存器控制口与常开控制路径保持可用。")
    view("platform", "平台 · PS 配置、PL 写入与完成", "软件怎样发起写入并得知完成？", [
        ("PS 先写基址和长度，再写启动；寄存器返回 MMIO 响应并令 PL 引擎工作。", "configure cfgreply command"),
        ("PL 通过存储互连提交数据，返回的写响应沿互连到达引擎。", "w mw mb b"),
        ("最后一笔成功响应后报告完成，错误响应改报错误；中断本身不证明 CPU 缓存可见。", "irq"),
    ], "示例假定样本缓冲区按非缓存方式映射。图中 PS 接口所标时钟只对应可见的接口侧。")
    for diagram in model["views"]:
        place_page(diagram, nodes, edges)
    problems = check_model(model) + model_warnings(model)
    if problems:
        raise ValueError("\n".join(problems))
    return model


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new JSON file")
    args = parser.parse_args()
    encoded = json.dumps(build(), ensure_ascii=False, indent=2) + "\n"
    with args.output.open("x", encoding="utf-8") as stream:
        stream.write(encoded)
