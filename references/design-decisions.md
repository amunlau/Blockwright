# 绘图方法的来源与取舍

2026 年 12 月 4 日对 34 个参考项目的逐项复核、各入口的采用依据及对应实现见[参考绘图技能复核与采用记录](reference-audit.md)。下表保留初版开发时的源码定位。

本页用于维护 Blockwright。下面的位置以开发时“参考skills”快照为基准。目录名后的行号均指该目录的 `SKILL.md`；嵌套入口在表中另列。运行 Blockwright 只需本技能包。参考作品的模板、配方、字体和图形资产没有随包分发。

## 芯片与工程结构

| 当时核读的位置 | Blockwright 采用的做法及原因 |
|---|---|
| `hardware-block-diagrams` 第 18–28、41–48 行 | 把模块实例、共享关系和实际端口连接分开。改变布局后重查跨区长线。其 draw.io 首选和固定联网审批取决于原作者的使用场景；此处由任务的编辑软件、资料范围及宿主权限决定。 |
| `hdldiagZero/skills/hdldiagzero` 第 25–47 行 | 模型检查和生成后的几何检查各自执行。总览可以隐藏例行信号；画复位、FIFO 或背压时应显式恢复相关控制路径。 |
| `fpga-project-analyzer/skills/fpga-project-analyzer` 第 12–30、50–61 行；同级 `explain`、`review`、`debug` 入口全文 | 由 top 到实例和寄存器下钻，按说明、审查、故障定位选择视图。结构扫描未求值的 generate 保留配置条件，实际实例数从展开结果核对。 |
| `architecture-diagrams-skill/architecture-diagrams` 第 50–81 行及同仓 `tests/test_drawio_roundtrip.py` | 关键局部按有名字的引脚接线；从概览展开到内部图。编辑旧文件要对比原有分组、几何和连接。 |
| `claude-drawio-plugin/skills/drawio` 第 387–497、498–590、619–650 行与 WLAN DATAFLOW 样例 | 把 HLS 阶段、FIFO 容量和样本传输量画成不同信息。绑定起止对象，独立核对实际源宿。保留机器可读结构，交付选择按本项目的 Office 优先级。 |
| `crg-design-gen` 第 60–110、169–187 行 | 从时钟需求、选择器、分频和复位表生成逻辑树。候选 PLL 配置注明设计身份，实际布线结果需对应工程证据。 |
| `wavedrom-gen/skills/wavedrom-gen` 第 20–63 行 | 由波形描述生成可复现时序图。描述协议时核对有效沿与传输条件；“仿真结果”要求能回到信号记录。 |

## 原理图与板卡

| 当时核读的位置 | Blockwright 采用的做法及原因 |
|---|---|
| `KiSkill/skills/` 中 `kicad-project` 第 14–46 行、`kicad-schematic` 第 137–184 行、`kicad-review` 第 13–35、68–83 行 | 保存修改前状态和对象标识；用当前工程追踪连线，用渲染图查几何。仅交付原理说明图时不强制建完整 EDA 工程。 |
| 同组 `kicad-component` 第 13–44 行、`kicad-pcb` 第 20–48 行、`kicad-layout` 第 31–49 行、`kicad-emsim` 第 20–36 行、`kicad-fab` 第 20–32 行、`kicad-improve` 第 15–32 行 | 可追溯器件库和装配版本有助于确认位号与封装。布线、仿真和制造各有自己的检查对象；成图时只引用任务所需证据，复现的错误可转为回归用例。 |
| `claude-KiCad-pcb-designer-skill/skills/kicad-schematic-generator` 第 94–139 行、同级 `kicad-pcb-autorouter-workflow` 第 31–61 行 | 核实封装球位、管脚名称及网络三个身份；用设计专用连接断言补充 ERC。对已有板卡提炼结构图不触发布板或加工。 |
| `Seeed-schematic-analyzer/skills/schematic-analyzer` 第 145–172、225–232 行，`ee-datasheet-master` 第 27–88、137–167 行 | 追踪层次网、跨页标识、DNP 与配置。查不到负载或器件不能证明未连接；缺失部分按还原或方案设计分别处理。 |
| `schematic-to-diagram` 第 27–78、97–126、156–191 行 | 板级图按网名、位号和脚号追踪电源及信号。Visio 包可改与版面可读分别检查；Word 使用 Visio 源图及插图。 |
| `Agent-Skill-Automated-circuit-diagram-synthesis` 第 10–40、41–64 行 | 确认电路拓扑后再选符号和坐标。对元件级论文示意可使用专用矢量工具；涉及数值结论时保留同一电路和工况的依据。 |

## 通用逻辑、论文与编辑器

| 当时核读的位置 | Blockwright 采用的做法及原因 |
|---|---|
| `archify` 第 31–55、91–112 行 | 保留候选及其语义，修改绕线后比较改动范围；可用上一版继续。 |
| `architecture-diagrams` 第 36–68、85–108 行 | 按上下文、子系统和局部职责拆分软件图。软件服务的分层规则按题使用。 |
| `dashmotion` 第 24–50、100–130 行 | 分步演示可沿数据路径推进。数量相同仍可能接错线，文件回读应逐边比较绑定。 |
| `diagram-builder` 第 94–103、117–146、190–219 行 | 核查标注、图幅和箭头；字符数只能提示拥挤，实际溢出要在目标尺寸验证。 |
| `diagram-design` 第 65–95、239–263、337–368 行 | 先认关系再选构图。从既有图读分组与端点时，人工修改的几何须另行保留。 |
| `drawio-mcp/plugins/codex/drawio/skills/drawio` 第 12–93、102–115 行；antigravity、claude-code、copilot、cursor 入口同文 | 分别考虑全图布局与只改线路。保留原生连接对象；宿主封装差异不应产生五套绘图规则。 |
| `excalidraw-cli` 第 21–40、235–286 行 | 编辑源与渲染格式分别交付。转换跨层结构后复核分组。 |
| `excalidraw-diagram-generator` 第 40–93、167–208 行及 `scripts/add-arrow.py` | 坐标线与绑定线分开核查；移动模块是验证真实编辑性的直接方法。 |
| `mermaid-studio` 第 14–69、281–314 行 | 语法检查和实际渲染分别记录。单图节点配额是原技能的样式选择，此处按关系密度与目标尺寸展开。 |
| `plotneuralnet` 第 47–61、147–192 行 | 模型层图给出张量形状、分支、拼接与残差；层图和硬件映射图分别解释。 |
| `tikz-diagrams` 第 52–102、121–149 行 | 命名锚点、在局部修复之后重查渲染；复杂批图用同尺度缩略图检查一致性。 |
| `tikz-scientific-figures` 第 42–68、82–101 行 | 论文图按实际栏宽检查。一旦采用人工修订的 SVG 作为主稿，重新生成时保留其修改。 |
| `vivid-illustration-skill` 第 17–31 行、其 `channels/vivid-architecture-diagram-skill` 第 21–49 行、`channels/vivid-figure-skill` 第 12–37 行 | 技术图共享事实，统计图采真实数据。迁移“实际看图、核对可编辑对象”的经验。双候选和特定资产属于原项目流程，此处按绘图难度决定是否比较构图。 |

## 解释设计与已有实现

研究汇报技能的“来源、主张与引用核对”和“图内信息与备注对应”用于区分设计选项、工程事实与推算值。Unbot 的“五项必查”和恢复流程用于检查标签及图注的指称、图题与箭头的含义、改图之后的验收状态。以源端停不停得下来为例，能反压与必须丢样是两个不同的系统行为；配色变化无法解决这个差异。Blockwright 将这类选择写到设计依据，并据此决定是否需要返回控制通道。
