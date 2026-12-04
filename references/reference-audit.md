# 参考绘图技能复核与采用记录

本次以工作目录内的 34 个项目快照为准。第一批 10 个项目含 63 份 `SKILL.md`，随后检查其余 24 项的 41 份。计数包括嵌套子技能及相同内容的宿主副本。下表中的入口名称以各仓库内文件为准。各项方法已写入 Blockwright 的正文、参考页或工具，使用时无需安装上游插件。

本次针对系统与架构、逻辑与功能重新逐项阅读全文。34 个仓库分为三组，覆盖本地 104 个入口；各表记录文件、行号、方法与取舍。分别见[12 个仓库、64 个入口](audit-architecture.md)、[11 个仓库、23 个入口](audit-logic.md)和[11 个仓库、17 个入口](audit-tools.md)。配套工具和实际读图试验见[二十种工程图目录](diagram-catalog.md)。

## 第一批的重建、曲线和可编辑图

| 项目与入口 | 采用的具体做法 | 舍弃或限定 |
|---|---|---|
| academic-figure-generator · academic-figure-prompt、academic-figure-prompt-pastel | 重建前分区清点标签与分支；把局部尺寸、并行通路和父框坐标相互校准。 | 模板色、阴影、限定缩略图数量不作为默认。 |
| academic-figure-skill · 根入口 | 从科学问题选择观测点、数据形态和误差定义；先核数据，再核导出图层。 | 统一期刊尺寸、强制主面板和固定效应阈值不跨任务套用。 |
| paperbanana · generate-diagram、evaluate-diagram、generate-plot | 原文与图注定结构；对照源宿与条件评判成图；数据列回到运行记录和单位。 | 不依赖远端出图或单一模型的美观评分。 |
| codex-visio-paper-figure-skill · visio-image-rebuilder | 从底图分区、局部坐标换算到原生形状与胶合点；隐藏底图再查漏项。 | 主稿格式沿用用户选定的编辑器。 |
| vivid-illustration-skill · 根入口、vivid-architecture-diagram-skill、vivid-figure-skill | 拆分结构与数据依据，统一对象名和最终尺寸，复核可编辑对象。 | 取消强制工作台和双候选；不移植图形资产。 |
| paper-plot-skills · plot-from-data、plot-from-image | 用列与单位选图，图像复现区分线性、对数、断轴、类别轴与估读精度。 | 不填模拟数据，不默认平滑；输出由目标载体确定。 |
| AIA-Academic-Illustrator · academic-illustrator | 分开内容依据与风格参照；逐个匹配文字、父框与连接端点。 | 不要求生成整张位图后再拆。 |

对应正文：[同页科学面板](scientific-panels.md)、[量值与图像复现](plot-reproduction.md)、[工程底图重建](visio-style.md)、[落版尺寸检查](export.md)。

## 其余 24 个项目

| 项目及入口 | 采用、扩展或排除的内容 |
|---|---|
| hardware-block-diagrams · 根入口 | 事务的主从角色与每条信号的驱动方向分别核对。沿实际事务确定共享资源。 |
| hdldiagZero · hdldiagzero | 回到本次构建的顶层与层次端口核对通路。时钟、复位、FIFO 参与当前判断时保留。 |
| fpga-project-analyzer · fpga-project-analyzer、explain、review、debug | 由构建清单核对实例与地址，沿事务讲解，检查载荷与控制是否同拍停顿；跳过与绘图无关的构建修复流程。 |
| claude-drawio-plugin · drawio | HLS 阶段标 II、延迟及资源依据。以明确绑定的端口替代浮动线端。 |
| crg-design-gen · 根入口 | 从源、选择、分频到时钟叶和复位释放端追踪；分别标要求值与实现值。 |
| wavedrom-gen · wavedrom-gen | 尺寸线绑定事件；上升与下降沿分别校验。导出沿用现有工具。 |
| plotneuralnet · 根入口 | 残差加法、拼接维和投影明确标注；从逻辑层映射到硬件时另列缓冲与共享条件。 |
| KiSkill · kicad-project、schematic、review、component、pcb、layout、emsim、fab、improve（均以 kicad- 开头） | 从工程、原理图、评审和器件入口保留版本、脚号和多页身份；用布局和版本差分检查网表成员。仿真、布板、制造与流程改造按任务选用其已有结果。 |
| claude-KiCad-pcb-designer-skill · kicad-schematic-generator、kicad-pcb-autorouter-workflow | 脚号、焊盘与网表交叉核对。保留完整网络层次，舍弃自动布线环节。 |
| Seeed-schematic-analyzer · schematic-analyzer、ee-datasheet-master | 跨页别名、DNP 与工况定位；规格极限、实测及本版装配分别取证。 |
| schematic-to-diagram · 根入口 | 电源支路回查位号与负载脚，障碍检查看实际线路。 |
| Agent-Skill-Automated-circuit-diagram-synthesis · 根入口 | 零欧跨网保留两侧身份；旋转后核极性和差分测点。 |
| archify · 根入口 | 单处绕线先局部修；改模块顺序后重算受影响折点并逐边对比。 |
| architecture-diagrams · 根入口 | 边界、载荷与依赖次序按读图问题分别选择，不移植软件层数限制。 |
| architecture-diagrams-skill · architecture-diagrams | 用同名接口衔接 overview/detail/inside；避免改名或总线合并时丢掉方向。 |
| dashmotion · 根入口 | 将逐跳动画还原为可独立读懂的静态条件和关键事件。 |
| diagram-design · 根入口 | 保持同尺度，分别识别改接、增删与参数变化；舍弃固定对象预算。 |
| diagram-builder · 根入口 | 按实际字形核对外框、图例、箭头，优先调列宽与走线，保留精确引脚名。 |
| drawio-mcp · antigravity、claude-code、codex、copilot、cursor 的 drawio 入口 | 五份入口字节相同。将子块放入实际可见的父容器，内部折点转换为局部坐标，跨组线归共同上层；保留原生源文件。 |
| excalidraw-cli · 根入口 | 区分 DSL、DOT 的稳定 ID 与显示标签；子图、同名对象和有向边在转换后重新核对。 |
| excalidraw-diagram-generator · 根入口 | 导入或复制对象时连同文字容器、箭线双向引用重映射。源码示例中也有只给坐标的箭线，需逐端核实。 |
| mermaid-studio · 根入口 | 分开做语法和实际目标渲染检查，状态与时序用各自图法。舍弃节点数量配额与强制主题。 |
| tikz-diagrams · 根入口 | 数学交点、阈值与括号由相同坐标计算；用命名锚点局部修订；同尺寸检查最密标注。 |
| tikz-scientific-figures · 根入口 | 位图观测保留原像素及采集标尺，注释相对裁切区定位；对矢量手修版与可重编译源分开追踪。 |

对应正文：[证据与源图](input.md)、[领域建模](domains.md)、[时序](signals.md)、[拓扑](topologies.md)、[密排与修订](layout.md)、[跨页读图](reading-guide.md)、[视图差异](model.md)及[原生交付](export.md)。

## 第一批另三个合集的 50 份入口明细

### nature-skills

快照 `6a259d65ec230815560d67dec4f56154a4cfbd49`，25 个入口。

| 文件及行号 | SHA-256 前 12 位 | 取舍 | 依据与用途 |
|---|---|---|---|
| `nature-skills/skills/nature-academic-search/SKILL.md:3` | `3ed327e3e9c5` | 跳过 | 面向检索式和引文库，工程信号名与测量窗口应直接回到项目原始材料。 |
| `nature-skills/skills/nature-citation/SKILL.md:3` | `f0436639c2bc` | 采纳 | 将结论映射到可定位来源，落实为每个数值面板的版本、运行和观测点。 |
| `nature-skills/skills/nature-data/SKILL.md:3` | `4ef9c383411b` | 采纳 | 保留能定位测量数据和再生成数图的文件。仓储和开放共享声明超出工程图任务。 |
| `nature-skills/skills/nature-downloader/SKILL.md:39` | `d57f02ec3fc3` | 跳过 | 机构访问、全文与附件下载属于资料获取，本次只处理已给资料的图面表达。 |
| `nature-skills/skills/nature-experiment-log/SKILL.md:34` | `1f7fffcbc950` | 采纳 | 重新利用原始附件和实验编号的关联方法，把运行编号与采集记录或数据行关联。 |
| `nature-skills/skills/nature-figure/SKILL.md:74` | `5aefe708a253` | 采纳 | 一图界定一个可判定的问题，每个子图承担不同证据任务；最终读图时复核条件、坐标与图注。 |
| `nature-skills/skills/nature-image2ppt/SKILL.md:38` | `0b49331f7b97` | 跳过 | 截图分区重建有独立输入输出约定；Blockwright 已用独立对象和图元连接生成可编辑主稿。 |
| `nature-skills/skills/nature-literature-pipeline/SKILL.md:4` | `1dcaa692457e` | 跳过 | 检索、评分、推送与归档流程不能决定同页工程图的连接或证据布局。 |
| `nature-skills/skills/nature-paper-card/SKILL.md:56` | `a71e3dbc4465` | 采纳 | 所见材料支撑到哪里，结论就停在哪里。设计向量可验证预期顺序，不能替代板上持续吞吐测量。 |
| `nature-skills/skills/nature-paper-to-patent/SKILL.md:2` | `b65243157add` | 跳过 | 技术交底、权利要求和专利说明书有不同交付目标。 |
| `nature-skills/skills/nature-paper-trans/SKILL.md:3` | `bf59cfce453d` | 跳过 | 逐页转成中文图片型 PDF 会失去用户需要的原生可编辑框图链路。 |
| `nature-skills/skills/nature-paper-xray/SKILL.md:25` | `c889b3751672` | 采纳 | 寻找可能改变结论的观察条件，转成 E5 与 E6 两个工况的对照。 |
| `nature-skills/skills/nature-paper2ppt/SKILL.md:3` | `a8d0fd14ca08` | 采纳 | 同页主图带回源数据和研究问题；不带入整场演讲的固定页序。 |
| `nature-skills/skills/nature-paper2word/SKILL.md:155` | `3141c6b67ea8` | 跳过 | 面向整份论文的编译、交叉引用和章节版式，图件在最终栏宽回读已由工程图流程承接。 |
| `nature-skills/skills/nature-polishing/SKILL.md:2` | `9391b2a24873` | 跳过 | 整段润色与稿件论证结构超出子图布局；证据边界已由 paper-card 和 nature-figure 覆盖。 |
| `nature-skills/skills/nature-proposal-writer/SKILL.md:21` | `9be8ae52f909` | 跳过 | 申请书契约与论证层级不能验证具体工程图的接口或运行。 |
| `nature-skills/skills/nature-reader/SKILL.md:15` | `999a5c1b1165` | 采纳 | 同一观测点沿用源端口名或事件号，使局部详图与完整轨迹互查。 |
| `nature-skills/skills/nature-ref-verifier/SKILL.md:5` | `6a975074d7a1` | 跳过 | DOI、题名和作者等书目核验不能直接验证本文示例的读写时序。 |
| `nature-skills/skills/nature-response/SKILL.md:54` | `a8283db56e73` | 跳过 | 逐点答复审稿人的工作流无须并入。未知运行不补造的约束已有模型与证据表。 |
| `nature-skills/skills/nature-reviewer/SKILL.md:27` | `8ca28cc8e8bd` | 采纳 | 将读者的实质质疑定位到数据列、时间戳或向量，验收时复算一个可见值。 |
| `nature-skills/skills/nature-rockmech/SKILL.md:7` | `e7b4a0a07f65` | 跳过 | 岩土试验、应力路径和领域专用符号并非目标工程领域，通用实验边界另有来源。 |
| `nature-skills/skills/nature-shared/SKILL.md:3` | `3d914e73f023` | 跳过 | 共享路由与期刊专用规则供其自身调用。此处按用户模板选择最终尺寸、语言和面板标号。 |
| `nature-skills/skills/nature-social-science/SKILL.md:3` | `62c1b5624734` | 跳过 | 研究选题、社会科学构念与论文可行性审计无须加入工程绘图。 |
| `nature-skills/skills/nature-statistics/SKILL.md:13` | `89d2a101fc45` | 采纳 | 区分单次运行、运行内的事务和独立重复；图注列出数量与误差带含义。 |
| `nature-skills/skills/nature-writing/SKILL.md:44` | `ce7c4d20329b` | 采纳 | 图注写明能验证的问题及工况，避免把单个设计例写成普遍性能结论。 |

### figures4papers

快照 `daa2833f03878454cb9b6ad3f9ecb68acad36ade`，1 个入口。

| 文件及行号 | SHA-256 前 12 位 | 取舍 | 依据与用途 |
|---|---|---|---|
| `figures4papers/scientific-figure-making/SKILL.md:5` | `952300b4d0bd` | 采纳 | 可比绘图区共轴、线尾直标或公共图例、黑白可读；首选保留数据图的编辑源，避免照搬例图的截断柱轴。 |

### codex-claude-academic-skills

快照 `7ed6377f0efb6a38951b48ef03b19d996e454b1f`，24 个入口。

| 文件及行号 | SHA-256 前 12 位 | 取舍 | 依据与用途 |
|---|---|---|---|
| `codex-claude-academic-skills/office-academic-skill/SKILL.md:88` | `81408a5882f1` | 采纳 | 在真实投影、版心或栏宽中检查坐标、来源、形变及重叠。 |
| `codex-claude-academic-skills/research-writing-skill/SKILL.md:35` | `ce5f25f99ebb` | 采纳 | 性能结论带比较条件、量纲和适用范围。 |
| `codex-claude-academic-skills/scientific-toolkit-skill/references/scientific-skills/astropy/SKILL.md:3` | `7c6080420bb0` | 跳过 | 天体坐标、FITS 和星表系统对工程数据面板无专属增益。 |
| `codex-claude-academic-skills/scientific-toolkit-skill/references/scientific-skills/citation-management/SKILL.md:3` | `9813e12cdf02` | 跳过 | 构建与校验学术书目，已有按文件与版本记录来源的工程流程。 |
| `codex-claude-academic-skills/scientific-toolkit-skill/references/scientific-skills/exploratory-data-analysis/SKILL.md:13` | `8084fae57c4c` | 采纳 | 从表的字段与质量入手，读取数据列、单位及缺失采样，不能用零代替缺测。 |
| `codex-claude-academic-skills/scientific-toolkit-skill/references/scientific-skills/literature-review/SKILL.md:3` | `85b353da774b` | 跳过 | 系统综述或荟萃分析和单次工程记录的核对方法不同。 |
| `codex-claude-academic-skills/scientific-toolkit-skill/references/scientific-skills/matlab/SKILL.md:308` | `afb48dc3def5` | 跳过 | 可保留作者已有的出图脚本。无需为通用图要求指定数值计算工具或语法。 |
| `codex-claude-academic-skills/scientific-toolkit-skill/references/scientific-skills/matplotlib/SKILL.md:3` | `20aaffc4ca73` | 采纳 | 按各自绘图区布局并共享适当的坐标轴；保存可修改数据图源与矢量输出。 |
| `codex-claude-academic-skills/scientific-toolkit-skill/references/scientific-skills/networkx/SKILL.md:33` | `9c2b0d94e4a0` | 跳过 | 图类型和网络算法不提供电气端口、采样点或时序语义；沿用 Blockwright 对象模型。 |
| `codex-claude-academic-skills/scientific-toolkit-skill/references/scientific-skills/paper-lookup/SKILL.md:16` | `cebc391c9aac` | 跳过 | 检索元数据与多数据库 API 并非已有实测数据的绘制步骤。 |
| `codex-claude-academic-skills/scientific-toolkit-skill/references/scientific-skills/pdf/SKILL.md:3` | `e898e6302565` | 跳过 | 拆分、合并、表单等操作超出图件导出。按目标软件回读已由现有交付流程覆盖。 |
| `codex-claude-academic-skills/scientific-toolkit-skill/references/scientific-skills/pymatgen/SKILL.md:3` | `4f3a96dc5a5d` | 跳过 | 晶体与能带计算和工程框图的可视化证据范围无关。 |
| `codex-claude-academic-skills/scientific-toolkit-skill/references/scientific-skills/pymoo/SKILL.md:3` | `a6aa4ebd285e` | 跳过 | 优化算法、基准与遗传算子不属于本次的工程多面板布局规则。 |
| `codex-claude-academic-skills/scientific-toolkit-skill/references/scientific-skills/qutip/SKILL.md:3` | `a5f93b9b587b` | 跳过 | 量子光学和开放系统求解不用于核查所给工程例。 |
| `codex-claude-academic-skills/scientific-toolkit-skill/references/scientific-skills/scientific-visualization/SKILL.md:3` | `05258e061f75` | 采纳 | 以最终尺寸、黑白可辨识性、面板对齐和区间含义验收。版式条件取自本次目标而非写死刊物参数。 |
| `codex-claude-academic-skills/scientific-toolkit-skill/references/scientific-skills/scikit-learn/SKILL.md:3` | `87985a80806e` | 跳过 | 模型训练、特征处理与评估不应成为绘图前提。 |
| `codex-claude-academic-skills/scientific-toolkit-skill/references/scientific-skills/seaborn/SKILL.md:242` | `50998dc128c1` | 采纳 | 同工况分面保持系列身份、分组和尺度一致，工程图以端口名与线型实现。 |
| `codex-claude-academic-skills/scientific-toolkit-skill/references/scientific-skills/simpy/SKILL.md:3` | `149c85e6c02d` | 跳过 | 本次已有设计向量。重新搭建离散事件模拟会改变问题并引入额外运行依赖。 |
| `codex-claude-academic-skills/scientific-toolkit-skill/references/scientific-skills/statistical-analysis/SKILL.md:3` | `225a05f10712` | 采纳 | 图中出现误差区间或汇总数时标明独立样本数量与统计定义；确定性电路向量不额外叠加推断检验。 |
| `codex-claude-academic-skills/scientific-toolkit-skill/references/scientific-skills/statsmodels/SKILL.md:13` | `ffbb636397cf` | 跳过 | 回归与时间序列拟合并非比较工况的必须环节。 |
| `codex-claude-academic-skills/scientific-toolkit-skill/references/scientific-skills/sympy/SKILL.md:3` | `03907fddaf11` | 跳过 | 所用吞吐率与利用率能从原始计数直接复算，无需符号代数系统。 |
| `codex-claude-academic-skills/scientific-toolkit-skill/references/scientific-skills/timesfm-forecasting/SKILL.md:2` | `179145a6824b` | 跳过 | 预测任务需要训练或基础模型并会生成记录外的数值，不属于工程数据绘制。 |
| `codex-claude-academic-skills/scientific-toolkit-skill/references/scientific-skills/xlsx/SKILL.md:22` | `dd316db7785a` | 跳过 | 已有工作簿可以作为数值来源，通用财务模型与公式重算流程不加入该技能。 |
| `codex-claude-academic-skills/scientific-toolkit-skill/SKILL.md:45` | `f3806f059a10` | 采纳 | 让源数据、变量和单位可回查；输出后再核坐标、线宽、刻度与分辨率。 |

## 已抽查的配套文件

下列路径均为各自仓库内原件，摘取方法，未执行上游脚本。

- `nature-skills/skills/nature-figure/references/figure-contract.md`。用研究问题分派面板，比较对象共用刻度。
- `nature-skills/skills/nature-figure/references/multipanel-evidence-architecture.md`。遮住一幅子图，核对是否失去独立的证明步骤。
- `nature-skills/skills/nature-figure/references/qa-contract.md`。在实际图幅内检查图例、间距、字与线。文中的刊物数值与后端门槛不作跨领域要求。
- `nature-skills/skills/nature-figure/references/figure-legend-conventions.md`。依据实际实验情况注明统计量与区间定义。
- `figures4papers/scientific-figure-making/references/common-patterns.md`。公共图例、黑白纹理和直接标识。舍弃其对柱图动态截短纵轴的通用建议。
- `figures4papers/scientific-figure-making/references/design-theory.md`。线型、字体和组间编码跨面板保留；同一色板不应强制移植。
- `figures4papers/figure_VIGIL/plot_ablation.py`。检查宽度分配、基准线虚实、图例及保存调用，移植排布思路。
- `figures4papers/figure_ophthal_review/plot_trend.py`。核对趋势图图例与导出设置，保留脚本式出图可复查思路。
- `codex-claude-academic-skills/scientific-toolkit-skill/references/scientific-skills/scientific-visualization/references/publication_guidelines.md`。按终稿物理宽度核查位图分辨率，颜色以线型补充。

新增正文位于 `Blockwright/references/scientific-panels.md`。工程例的深度、数据与 E5、E6 行为来自现有 `Blockwright/examples/fifo-boundary.json`。
