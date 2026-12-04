# 高密度架构与逻辑图的工程复读法

这份指南把规范、真实工程、开发者博客和专业绘图工具中的做法转为读图试验。硬件行为以所画设计和对应版次规范为准。论坛提供反例；排版算法只改变几何。以下资料核于 2026 年 12 月 4 日。

## 从一笔事务校准六种系统视图

**顶层和系统架构。** 在页题中给出范围和观察者。同一条线在模块边界写明送出什么、由谁接收；同一 SoC 的下一层详图沿用端口名。先隐藏图注，让另一位读者指出一项操作的起点、共享目标和返回结果，再按原模型检查。C4 的关系注释可借用于硬件；外部双向物理总线仍按实际端点表示。OpenTitan 的芯片级设计同时列出电源、时钟与复位域，域重合与否应分别取证。[C4 图例与关系命名](https://c4model.com/diagrams/notation) · [OpenTitan Earl Grey 顶层设计](https://opentitan.org/book/hw/top_earlgrey/doc/design/index.html)

**总线互连。** 在 AXI4 存储映射图，把 AW、W、B、AR、R 的源、宿和握手分别登记，AW 与 W 允许相对先后变化。写请求若画成单个粗箭头，图面应给出正向通道和反向响应；解释协议时，把有独立接受条件的通道拆开。用单拍写做两次读图试验，先接受 W 再接受 AW，然后对调。两次均应能定位地址与数据如何配对、何时允许产生 B。具体互连可以先等待译码再开放 WREADY。AXI4-Lite、完整 AXI4 和 AXI4-Stream 各自按所用协议画。[Arm IHI 0022H，A1.2 与 A3](https://developer.arm.com/-/media/Arm%20Developer%20Community/PDF/IHI0022H_amba_axi_protocol_spec.pdf) · [Arm 论坛中两条通道先后颠倒的实例](https://community.arm.com/forums/f/architectures-and-processors-forum/49758/axi4---data-before-address---why/173338)

**时钟域、复位与平台。** 每个 CDC 在目标端指明传递对象和同步结构。Gray 指针、稳定数据加握手和异步 FIFO 各需自己的证据。对应实现的 CDC 报告按跨越结构归类，不能用两份报告中的端点数量相等来替代逐项映射。对于复位，用“源→父复位→叶端→接收域”追一次，检查哪些软复位只影响局部模块。处理器平台另走一遍“写配置→硬件搬运→状态或中断”，如 AXI CDMA 简单模式下写传输长度触发任务；其他 DMA 依其控制寄存器或描述符机制绘制。[AMD UG906 的 CDC 检查类别](https://docs.amd.com/r/2025.1-English/ug906-vivado-design-analysis/Understanding-the-Clock-Domain-Crossings-Report-Rules) · [AMD 对两类报告的解释](https://docs.amd.com/r/2025.1-English/ug906-vivado-design-analysis/Terminology) · [OpenTitan 复位树](https://opentitan.org/book/hw/top_earlgrey/ip_autogen/rstmgr/doc/theory_of_operation.html) · [AMD AXI CDMA 编程序列](https://docs.amd.com/r/en-US/pg034-axi-cdma/Programming-Sequence)

## 把逻辑还原到值、条件和有效沿

**模块逻辑和数据通路。** 从与本次构建一致的展开设计或综合网表选一条具体信号，记录每次拼接、切片、扩展、选择与寄存。端口等宽也可能错接。沿输入的最高位和最低位各给一个会产生不同结果的向量，对照图中的运算及其结果。Yosys `show -width` 能标注连线位宽；遇到优化合并或资源共享，注明观察的是哪一阶段，追到源端口再解释。[Yosys 原生原理视图命令](https://yosyshq.readthedocs.io/projects/yosys/en/v0.51/cmd/show.html)

**状态机。** 从状态枚举取名字，从组合译码取守卫、默认动作、优先级，从状态寄存器取有效沿与复位。给同一状态输入“事件有效但下游阻塞”和“最后一拍确实接受”两种刺激，逐边读出下一态与输出。对其他 RTL 写法按其等价功能分辨，保留源设计的时序语义。[lowRISC 的 FSM 设计惯例](https://github.com/lowRISC/style-guides/blob/master/VerilogCodingStyle.md#finite-state-machines)

**流水、模块握手和阶段占用。** 用相邻的 A、B 两笔事务同时检验运算与回压，在中段制造停顿。输出有效且未被接收时，跟踪本接口契约要求保持的 valid、数据和旁带。在恢复沿核对是否同拍送出旧项并接收新项，再比较输入项、输出项和在途项。若将 ready 返回路径寄存，标出额外在途项由哪一级容纳。目标级数、综合实现的 II、单笔延迟以及在回压条件下实收的吞吐率分别引用对应资料。[LaForest 的接口组合规则](https://fpgacpu.ca/fpga/handshake.html) · [ZipCPU 的停顿缓冲实例](https://zipcpu.com/blog/2019/05/22/skidbuffer.html) · [AMD HLS 调度视图](https://docs.amd.com/r/2024.1-English/ug1399-vitis-hls/Schedule-Viewer)

[两种写通道到达顺序的波形模型](../examples/axi-write-order.json)可用 `python scripts/signal_figure.py examples/axi-write-order.json axi-write.pptx` 生成。时序面板的 `handshakes` 按本通道的时钟检查停顿前后是否仍是同一项、接受沿是否符合声明。跨通道因果关系另按规范比对 AW/W 接受与 B 发出时刻；可编辑说明标在对应面板上。[波形校验字段](signals.md)

## 在固定图幅内收紧排版

1. **先保端口，再分层。** 将不能交换的位置（封装脚、编号通道、父子接口）固定，其余端口按对端顺序排列。相邻层交叉时优先调整层内顺序，再让正向、反馈分走各自通道。嵌套块共用父边界，折点留在连接所属的坐标系中。ELK Layered 的分层、减少交叉、节点放置、最后路由可分开借鉴；Blockwright 原生模型可直接锁定所需端口和折点。[ELK Layered 的功能](https://eclipse.dev/elk/reference/algorithms/org-eclipse-elk-layered.html) · [ELK 开发者对各阶段的解释](https://eclipse.dev/elk/blog/posts/2025/25-08-21-layered.html)
2. **区分跨线、接点与绑定。** 各取一对几何交叉但无电连接的线、一个真正的扇出接点、一个难分辨的相邻端口，从原生文件回读再拖动一个模块。Graphviz 论坛的正交线标案例说明默认布线可能把标签留在错误的视觉位置；其官方文档也注明 `ortho` 的端口和标签限制。在 draw.io 手加折点后应复看移动模块的效果，必要时调整该线折点。[Graphviz 论坛的实图实验](https://forum.graphviz.org/t/better-edge-labels-on-ortho-edges/2425) · [Graphviz 路由属性](https://graphviz.org/docs/attrs/splines/) · [draw.io 折线、跳线与连接点](https://www.drawio.com/docs/manual/connectors/waypoints-connectors/)
3. **以两版同尺寸作取舍。** 记下主图原先能回答的工程问题和一条最难追的返回线。新增一项检查条件时先用空带或局部展开；能通过同名端口和清晰图例合并的重复标注再合并。执行[视图差异与线长对照](model.md)，随后在相同插入宽度复读。图面须保住原有信号、最小可读字、端点净距和可解释的条件；面积、总线长或框数单项改善都不足以通过验收。[密度标尺与原图](ppt-density.md)
