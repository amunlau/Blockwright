# 数字时序与协议字段图

**单时钟满边界。** [结构、槽位与时序同页的示例](../examples/fifo-boundary.pptx)采用首字直通，满时允许同拍读写，读到旧队首。把[输入激励](../examples/fifo-boundary.json)复制到绘图项目，修改副本后在项目目录运行 `python "<技能目录>/scripts/fifo_boundary.py" fifo-boundary.json fifo-v2.pptx`，逐沿对比预期出队序列。此工具限 2–8 槽、每字 1–8 位、3–16 个沿，首沿复位，焦点沿须为满状态同拍读写。

**异步 FIFO。** 用[嵌套结构](../examples/nested-fifo.json)追载荷和两个方向的指针同步。按各域时钟在 `signal_figure.py` 中分别核对接受沿、同步级和本域标志。对端一次读出何时解除写侧阻塞，要从同步延迟和本域判定推出。其他深度、宽度或读写策略也按实际设计建模，保留原始参数。

下面的 `signal_figure.py` 是通用的波形与位域导出器。基础读时序例用于学习区间及采样语法。完整设计按[主图复杂度标尺](complexity.md)选需要出现的内部量和边界工况。

```bash
python scripts/signal_figure.py examples/fifo-read-timing.json
python scripts/signal_figure.py examples/fifo-read-timing.json timing-v2.pptx
python scripts/signal_figure.py examples/frame-fields.json header-v2.svg
python scripts/signal_figure.py examples/fifo-read-timing.json timing-v2.vsdx
python -B -m unittest discover -s tests -p test_signal_figure.py
```

省略输出运行校验。SVG 与 Visio 使用 Python 标准库，PPTX 另需 python-pptx。输出使用新文件名。每个模型生成一页，可组合多个时间轴或字段面板。PowerPoint 和 Visio 主稿保留独立的图元和可编辑文字。时序线按时间刻度定位。修改周期、状态值、字段位数或采样时刻时，应改 JSON 重新导出，使各个面板一起更新。

SVG、PowerPoint 和 Visio 采用同一套论文彩色样式。时钟、控制、状态和数据各有行首色标，浅绿数据区和灰色 X/Z 区仍用文字区分。位域和包字段按用途填色，括号同时保留起止竖线、连续箭头与覆盖名称。给信号、字段、包校验范围或消息填写可选的 `colorRole` 可覆盖默认角色，例如 `clock`、`control`、`data`、`storage`、`interface`、`decision`、`status`、`compute`、`neutral`。事务占用图用区段的 `category` 给跨泳道的同一类事务配同一颜色，区段文字始终保留。

**时序。** `duration` 是时间范围。`clock` 信号由 `period` 和 `firstRise` 生成等占空比时钟。`digital` 和 `bus` 的 `intervals` 是从 0 到 duration 的无缝区间列表 `[start,end,value]`。数字电平取 `0/1/X/Z`，总线指定 `bits`、十六或二进制字值、X 或 Z。X 表示未知或该区间不保证有效，Z 表示高阻。字段的 `label` 是显示名称，逻辑和备注仍引用稳定信号 id。

每个 `timing` 面板列出显示的 `rows` 和可选 `marks`。`samples` 条目指定采样时刻、沿前的条件、是否接受，可用 `before` 和 `after` 分别声明特定信号在沿前和沿后的值。若信号在 t 改变，沿前取结束于 t 的区间，沿后取开始于 t 的区间。若条件信号为 X/Z 或条件与实际电平冲突，导出报错。`reset` 声明同步复位的采样时钟、有效电平和沿后预期值，区间中必须实际出现有效复位沿。复位有效区间末端恰与采样沿重合时，本沿仍采到有效电平。两类条目都可设 `"edge":"falling"` 检查下降沿，省略时沿用 `rising`。例如周期为 1、`firstRise` 为 0.75 的时钟，在 0.25 有一个下降沿。双边沿采样时分别列出每次事件，并在图面注明接收时钟和所用边沿。本后端核对给定轨迹的内部一致性，不推导 FIFO 深度、CDC 延迟、读写冲突、亚稳态或模拟波形。

画器件手册中的建立、保持或脉宽时，把尺寸线两端落到具名事件上。例如接收沿前最后一次数据变化到接收沿，这是该条轨迹的建立时间；接收沿到下一次变化是保持时间。在尺寸旁区分手册规定的最小值与捕获得到的间隔。定性示意只标事件和符号，波形压缩或省略的区间也标在图面。在串行总线的读写转向处，分别写出哪一端撤销输出使能、哪一端接管，以及哪条边沿采第一位。原协议允许空转或高阻时才给出相应区间；观察不到总线状态时保留未知。上述尺寸可以用已有标记、面板说明或原生编辑器标注。

**字段。** `fields` 面板由高位到低位列出字段名和含两端的 `msb/lsb`。块宽与位数成正比，面板中不得有空位或重叠。需要保留的位写成显式字段。顶层 `fieldSpan` 可要求多行完整覆盖同一位域。字节序与串行发送次序由作者在假设中说明。

**来源与说明。** `assumptions` 显示在图面，`reading` 写入 PowerPoint 讲者备注和 SVG 描述。随包 FIFO 例给出相同刺激下的寄存输出和 FWFT 两种教学契约；帧格式是自定义的 64 位帧头。换为实测输入时，注明测试平台、复位方式、时钟单位和波形出处，再明确哪些标记是解释性补注。

## 同步 ready/valid 接口的跨周期复核

在一个 `timing` 面板中可加 `"handshakes": [{"clock":"clk","valid":"wvalid","ready":"wready","payload":["data","strb"],"acceptedAt":[1.5,6.5]}]`。每条规则按指定时钟沿前的电平采样；默认上升沿，也可设 `edge: "falling"`。上个沿有效且受阻时，下个沿仍应保持 valid 和被列出的数据、旁带，直到接受或指定的同步复位。可选 `syncReset: {"signal":"rst","active":"1"}` 表示该沿取消在途保持义务并忽略握手。若需核实复位后 valid 的值，再填写面板的 `reset.after`。

可选的 `acceptedAt` 是该通道在整个展示区间内应接受的全部内部采样沿；缺列或多列一拍都会报错。示例见[AXI4-Lite 写的三条通道](../examples/axi-write-order.json)。波形边界处缺少完整采样上下文，检查仅覆盖区间内部的时钟沿；采样点之间的毛刺、未知载荷的真实电平以及不同通道间的顺序另行核实。

## 多行变长包与校验覆盖范围

```bash
python scripts/packet_figure.py examples/variable-frame.json
python scripts/packet_figure.py examples/variable-frame.json variable-frame-v2.svg
python scripts/packet_figure.py examples/variable-frame.json variable-frame-v2.pptx
python scripts/packet_figure.py examples/variable-frame.json variable-frame-v2.vsdx
python -B -m unittest discover -s tests -p test_packet_figure.py
```

按线上字节传输次序填写 `fields`，再用 `rows` 把相同顺序分行。每个字段只出现一次。图中的格宽体现顺序，格内的公式给出实际字节数。各行标注从帧头算起的字节偏移，起始偏移为 0。顶层 `bitOrder` 用 `msb-first` 或 `lsb-first` 声明一个字节内的串行位序，`byteOrder` 用 `big-endian` 或 `little-endian` 声明多字节整数的字节序。

| 字段属性 | 长度如何确定 |
| --- | --- |
| `bytes` | 每项占用的固定字节数。 |
| `bytesFrom: {"field":"L","min":0,"max":64}` | 每项占用 L 个字节。 |
| `repeat: {"field":"N","min":0,"max":15}` | 连续发送 N 项，该字段总长等于每项长度乘以 N。 |
| `optional: {"field":"FLAGS","bit":0,"equals":1,"symbol":"T"}` | 若 FLAGS 的 bit 0 为 1，则 T=1 并发送该段，否则 T=0 且该段占零字节。bit 0 指无符号整数的最低有效位。 |

控制长度、次数或可选性的字段必须位于被控字段之前，且为始终发送、固定宽度的无符号整数。可选、重复和长度控制可叠加。一个包使用一套位序和整数端序，字段均按完整字节计长。有子字节位域时另附上节的位域图。该模型适用于依固定字段顺序拼接的包；递归 TLV、转义填充和按内容对齐需用实际协议给出的规则另外建模。

`coverage` 的 `first` 和 `last` 指向首末字段，含两端。行端的箭头表示本段范围与相邻行连续，短竖线标记真实起止。计算范围从第一个字段前的字节边界延伸到最后一个字段后的字节边界，只计本帧实际出现的字节。空段的前后边界重合。可用 `storesIn` 标注结果存放处；若它也位于覆盖范围内，显式指定 `storageTreatment: "zero"`（该字段按全零参与）或 `"as-is"`（按其实际字节参与）。校验算法名称与参数由作者给出。

在 `instances` 中提供 `values`、预期 `totalBytes` 和各覆盖范围的 `ranges`。范围用从零开始、左闭右开的字节偏移 `[start,stop)`。示例的空记录帧长 11 B，SUM16 覆盖偏移 2 至 7；当 T=1、N=2、L=5 时，帧长 24 B，SUM16 覆盖偏移 2 至 20。实例校验长度和覆盖边界，校验和值本身需另给真实字节并按协议计算。[示例模型](../examples/variable-frame.json) · [完整图面](../examples/variable-frame.svg)
