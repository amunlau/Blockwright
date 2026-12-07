# Blockwright 版本记录

## v1.1.0

本版重点是 FPGA 结构图里的多层组成关系、内部连线和跨框端点。默认交付可编辑的 PowerPoint。一个适合整体移动的顶层可以包含子系统、功能单元和元件，展开深度由设计决定。[四层 FIFO 的可编辑主图](examples/nested-fifo.pptx) · [矢量预览](examples/nested-fifo.svg)

- **从组成关系生成布局。** 在模型中记录直接父块和信号两端，选定要展开的元件，逐层安排子块、标题及走线。共享实体只画一次，跨框连接落在真实端口上。[模型与嵌套布局](references/model.md)
- **重建后保留具名容器的线型。** 展开框可以指定实线或虚线，结合父子底色表达边界。四种通用格式分别写出并核对显式线型。色彩、闭合边界和图例沿用各项目的工程含义。[嵌套边界与走线](references/visio-style.md#嵌套边界与走线)
- **检查成品能否继续编辑。** PowerPoint 支持逐层进入原生组合，draw.io 采用原生父子单元。Visio 通用导出保留形状与粘附端点，SVG 用于矢量交付。各格式的检查范围见[导出与回读](references/export.md)和[开发验收记录](references/verification.md)。

## v1.0.0

2026 年 12 月 4 日 · FPGA 架构、数字逻辑与板级工程绘图

- **二十种工程图。** 支持 6 种系统与架构图、4 种逻辑与功能图、3 种板级图、2 种时序与接口图，以及 5 种工程说明图。每种都给出生成入口与可从图面回答的验收问题。[图种目录](references/diagram-catalog.md)
- **两份可编辑主稿。** PS/PL 采集系统用六页展开顶层、数据流、互连、时钟域、复位和平台。两级饱和加法器用两页对照运算位宽、旁带标签、停顿和恢复。[六页架构示例](examples/architecture-family.pptx) · [数据通路与流水线](examples/logic-functions-pipeline.pptx)
- **从模型核实图中的关系。** 新增板级引脚与多点网、带空档的字节地址窗口、按网格比例绘制的 FPGA 区域规划，以及 ready/valid 通道的接受沿、载荷与旁带保持检查。[板级说明](references/board-pin-net.md) · [AXI 写通道波形](examples/axi-write-order.json)
- **保住图面密度。** 复读 34 个参考项目的 104 份技能入口，结合 18 份外部一手资料，采用端口排序、分层布线、共轴事件对照和原生文件回读。高密度图继续按实际插入尺寸检查字号、端点、返回路径与解释条件。[本地来源及取舍](references/reference-audit.md) · [外部来源与读图试验](references/architecture-logic-research.md)
- **编辑和接续。** 默认使用 PowerPoint，Word 优先配 Visio。通用框图支持 draw.io；波形、引脚图和区域图支持可编辑的 PowerPoint、Visio 与 SVG。改变板级网络关系时可在源模型修订后重新生成。[导出说明](references/export.md) · [保存与恢复](references/resume.md)

三轮独立复核的反例、修正与实测数据见[开发验收记录](references/verification.md)。本版本沿用项目的[非商业许可](LICENSE)。
