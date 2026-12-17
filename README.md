# Blockwright

Blockwright 是面向 FPGA、SoC、板级电路和 AI 系统的可编辑工程绘图技能，覆盖五类二十种图。它能从需求、RTL、文档、简图或多页 Visio 提取设计关系，在同一组视图中解释模块连接、时钟与复位、数据通路、流水线和接口时序。默认交付紧凑的高信息密度 PowerPoint 彩图，Word 优先配 Visio，按需使用 draw.io 或 SVG，支持联网补证与断点续作。

**v1.1.0**　[二十种图的选择与验收](references/diagram-catalog.md) · [版本发布说明](RELEASES.md)

下图将双时钟 FIFO、读写控制区、指针同步器和触发器放在同一页。沿写指针跨入读域内的虚线框，经过两级寄存器，可以一直读到空判定。读写两侧共用一份存储阵列。

![异步 FIFO 的四层归属、两个同步器和跨域指针连线](examples/nested-fifo.svg)

[编辑 FIFO 的 PowerPoint 原生组合](examples/nested-fifo.pptx) · [查看端口、连线和分层模型](examples/nested-fifo.json) · [对照另一教学例的满边界读写波形](examples/fifo-boundary.svg)

### 可直接编辑的主稿

| 要解决的问题 | 可编辑示例 | 从哪一处读起 |
|---|---|---|
| 一个 FIFO 由哪些单元组成，两侧如何获知对端指针？ | [多层嵌套 FIFO · PowerPoint](examples/nested-fifo.pptx) · [源模型](examples/nested-fifo.json) | 从最外层 FIFO 进入读写控制和同步器，沿指针穿过两级寄存器，再追到本域判定。两侧共用一份 4 × 8 位寄存器阵列。 |
| 一笔采样怎样从 PL 进入内存，软件怎样得知完成？ | [PS/PL 采集系统 · 六页架构图](examples/architecture-family.pptx) · [模型生成器](examples/architecture-family.py) | 先看总图，再按同一组端口追踪互连、双时钟 FIFO、两域复位和完成中断。 |
| 加法器饱和时输出什么，下游暂停会不会覆盖结果？ | [饱和数据通路与两级流水 · 两页](examples/logic-functions-pipeline.pptx) · [模型和逐拍数据](examples/logic-functions-pipeline.json) | 第一页对照 255+0 和 255+1，第二页核对 E3 停顿与 E4 同拍送出、推进和接收。 |

## 作为 Agent 技能使用

将整个仓库目录放入所用 Agent 的技能目录，命名为 `blockwright`，让 `SKILL.md` 位于该目录第一层。Codex 个人安装可用 `~/.agents/skills/blockwright/`。若已有同名安装，先确认实际使用的路径。也可以让 Agent 直接读取工作区的[技能入口](SKILL.md)。维护本项目时，从含有 [AGENTS.md](AGENTS.md) 的 Git 根目录启动 Codex。

只有需求时，可以直接请它设计。

> 使用 `$blockwright`，为不能暂停的 200 MHz 采集源设计一条写入 DDR 的数据通路。画一页可编辑 PPT，标明方案假设，说明缓存耗尽时如何处理。

有现成模型时，可以限定展开范围。

> 使用 `$blockwright`，根据附带的采集链模型画出写侧和读侧的握手。保留数据位宽，展开跨域 FIFO 的指针同步，并交付可编辑的 PowerPoint。

系统框图支持原生 PowerPoint、Visio、draw.io 和 SVG；门级、时序、报文等专用图种及其支持的格式见[导出说明](references/export.md)。还原既有设计时，可将已证实的参数、设计选择和未知项分别记录。已有主稿可结合[检查点](references/resume.md)继续修订。

## 用脚本生成一张图

以下命令从仓库根目录运行。示例采用 Python 3.14。系统框图的模型检查和 SVG、VSDX、draw.io 导出只需标准库。

```sh
mkdir out
python scripts/check_model.py examples/switch-array.json --strict-layout
python scripts/export_diagram.py examples/switch-array.json out/matrix.svg --view matrix
python scripts/inspect_artifact.py out/matrix.svg --model examples/switch-array.json --view matrix
```

第二条命令将框体重叠和走线穿框提示视为检查失败。最后一条命令回读图中的节点、标签和连线，成功时 `pages` 为 1，`differences` 为空。再次生成时请选用新的输出文件名。

在已激活的 Python 虚拟环境中，安装下列依赖可生成 PowerPoint、检查 PDF 并运行完整测试：

```sh
python -m pip install -r requirements.txt
python scripts/export_diagram.py examples/switch-array.json out/switch-array.pptx
python -B -X utf8 -m unittest discover -s tests
```

生成文件无需安装 Office。要检查文字换行、打印字号和拖动后的连线，请使用相应的渲染器或编辑器打开最终文件。

## 按任务查阅

| 任务 | 入口 |
|---|---|
| 从顶层、系统、总线、时钟域、复位、平台中选择架构视角 | [系统与架构](references/system-architecture.md) |
| 拆出模块、数据通路、状态机或流水线 | [逻辑与功能](references/logic-function.md) · [工程师博客、论坛、协议与绘图资料的采用方法](references/architecture-logic-research.md) |
| 追踪板级脚号与多点网，或画地址、配置、验证及布局视图 | [板级引脚与网络](references/board-pin-net.md) · [完整图种目录](references/diagram-catalog.md) |
| 把模块与引脚整理成可核对的模型 | [节点、端口与视图](references/model.md) · [领域建模](references/domains.md) |
| 在固定图幅中排布密集通路和返回信号 | [布局与净距](references/layout.md) · [信息密度标尺](references/ppt-density.md) |
| 检查时钟沿、握手和报文字段 | [时序与字段](references/signals.md) |
| 将工程结构、观测点和性能曲线对照 | [组合面板](references/scientific-panels.md) · [数据与图像复现](references/plot-reproduction.md) |
| 查看成图及验证范围 | [示例文件](examples/) · [验收记录](references/verification.md) |

## 许可与引用

本项目采用自定义非商业许可。**禁止商用。复制或修改本项目的全部或部分内容，须在副本或修改版中保留对 Blockwright 的引用和许可文本。** 可使用下列引用，并在有来源链接时附上链接。

> Blockwright 项目贡献者：《Blockwright》，工程绘图软件与技能。

完整条款见 [LICENSE](LICENSE)，机器可读的引用信息见 [CITATION.cff](CITATION.cff)。
