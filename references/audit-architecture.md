# 本地复查 · 系统与架构

本表记录本次分组复查的 12 个参考仓库、64 个入口。路径相对各自仓库根目录，行号对应该次本地快照。入口相同的宿主分发仍逐一列出。实际画法见 [系统与架构](system-architecture.md)。

## academic-figure-generator

| 入口文件 | 本地行 | 对架构图的取舍 |
| --- | --- | --- |
| `academic-figure-prompt/SKILL.md` | 22–31、92–124、260–285 | 从图要回答的问题选作用域，再把父模块展开成可追踪的端口、操作和回程。 |
| `academic-figure-prompt-pastel/SKILL.md` | 43–56、113、269 | 借浅填充与紧凑对齐。时钟域和模块归属仍允许有意义的嵌套。 |

## AIA-Academic-Illustrator

| 入口文件 | 本地行 | 对架构图的取舍 |
| --- | --- | --- |
| `skills/academic-illustrator/SKILL.md` | 41–61 | 先列原文标签、机制与边，再生成可编辑图，按清单反查图中关系。 |

## architecture-diagrams-skill

| 入口文件 | 本地行 | 对架构图的取舍 |
| --- | --- | --- |
| `architecture-diagrams/SKILL.md` | 50–93、139–148 | 沿代码实例归属、边界端口、总线主干组织拓扑。命名与流向服从源设计。 |

## codex-claude-academic-skills

| 入口文件 | 本地行 | 对架构图的取舍 |
| --- | --- | --- |
| `office-academic-skill/SKILL.md` | 19、51、88–115 | 把最终 Office 文件打开或渲染复核，保留可编辑对象。 |
| `research-writing-skill/SKILL.md` | 21、64 | 把关键信号、因果与来源写在同一条记录内。 |
| `scientific-toolkit-skill/references/scientific-skills/astropy/SKILL.md` | 37 | 借单位检查。天文时间、坐标系不进入 FPGA 主流程。 |
| `scientific-toolkit-skill/references/scientific-skills/citation-management/SKILL.md` | 302 | 核对具体版本与原始文献，避免用引文代替设计依据。 |
| `scientific-toolkit-skill/references/scientific-skills/exploratory-data-analysis/SKILL.md` | 80–110 | 提取字段、范围、缺值的思路可用于端口清单。统计绘图不用作默认架构图。 |
| `scientific-toolkit-skill/references/scientific-skills/literature-review/SKILL.md` | 199 | 抽取文档中的明确机制与限制，并保存页码或小节。 |
| `scientific-toolkit-skill/references/scientific-skills/matlab/SKILL.md` | 235 | 可用给定模型或仿真核对一个事务；不预设 MATLAB 依赖。 |
| `scientific-toolkit-skill/references/scientific-skills/matplotlib/SKILL.md` | 206、257 | 以最终版面实测字高、线宽和标签位置。 |
| `scientific-toolkit-skill/references/scientific-skills/networkx/SKILL.md` | 29–57、90 | 有向图的可达性可检查路径与返回。多路通道保留独立边。 |
| `scientific-toolkit-skill/references/scientific-skills/paper-lookup/SKILL.md` | 12 | 对照题名与来源定位所引文档。无器件参数的论文不能补成实现参数。 |
| `scientific-toolkit-skill/references/scientific-skills/pdf/SKILL.md` | 79 | 按页抽取文本与图，遇到扫描或断列再核对页面。 |
| `scientific-toolkit-skill/references/scientific-skills/pymatgen/SKILL.md` | 626 | 保留物理量单位的习惯。材料晶体分析不适用于本次架构流程。 |
| `scientific-toolkit-skill/references/scientific-skills/pymoo/SKILL.md` | 103 | 比较交叉数、读字、保留连接等多个目标，执行顺序按工程事实优先。 |
| `scientific-toolkit-skill/references/scientific-skills/qutip/SKILL.md` | 24、83 | 量子算符、演化及量子线路未纳入 RTL/板级图语法。 |
| `scientific-toolkit-skill/references/scientific-skills/scientific-visualization/SKILL.md` | 39–56 | 共享尺度、色系与字级，用终稿物理尺寸审图。 |
| `scientific-toolkit-skill/references/scientific-skills/scikit-learn/SKILL.md` | 71 | 可视化 AI 推理时保留变换次序、输入输出维度，训练流程根据项目取用。 |
| `scientific-toolkit-skill/references/scientific-skills/seaborn/SKILL.md` | 214 | 用源×宿矩阵表达多对多可达关系，保留图例；不强加统计色阶。 |
| `scientific-toolkit-skill/references/scientific-skills/simpy/SKILL.md` | 141–167 | 用队列、仲裁和服务时间解释共享资源争用，数值由模型或测量给出。 |
| `scientific-toolkit-skill/references/scientific-skills/statistical-analysis/SKILL.md` | 116 | 注明推断的前提，时钟相关性等需独立证据。 |
| `scientific-toolkit-skill/references/scientific-skills/statsmodels/SKILL.md` | 366 | 回归与时间序列建模未纳入。时延/吞吐的数值按出处分别记录。 |
| `scientific-toolkit-skill/references/scientific-skills/sympy/SKILL.md` | 342 | 若有确定参数，可算精确位宽与容量并检查量纲。 |
| `scientific-toolkit-skill/references/scientific-skills/timesfm-forecasting/SKILL.md` | 50 | 预测模型安装和演示不适用于连线核查。无观测值不能宣称测得性能。 |
| `scientific-toolkit-skill/references/scientific-skills/xlsx/SKILL.md` | 227 | 有地址或预算表时复算公式，并核对十六进制边界、单位。 |
| `scientific-toolkit-skill/SKILL.md` | 29–49、76 | 按任务选择验证手段。画逻辑关系不默认引入科学计算栈。 |

## dashmotion

| 入口文件 | 本地行 | 对架构图的取舍 |
| --- | --- | --- |
| `SKILL.md` | 11–22、100–130 | 从源图抽取静态拓扑，再检查边、层和标签。动画、深底色按交付目标选择。 |

## drawio-mcp

| 入口文件 | 本地行 | 对架构图的取舍 |
| --- | --- | --- |
| `plugins/antigravity/skills/drawio/SKILL.md` | 54–94、327–349 | 宿主入口原文相同。保留固定连接锚、折点及父坐标规则；跨组连线按共同上层组织。 |
| `plugins/claude-code/skills/drawio/SKILL.md` | 54–94、327–349 | 宿主入口原文相同。保留固定连接锚、折点及父坐标规则；跨组连线按共同上层组织。 |
| `plugins/codex/drawio/skills/drawio/SKILL.md` | 54–94、327–349 | 宿主入口原文相同。保留固定连接锚、折点及父坐标规则；跨组连线按共同上层组织。 |
| `plugins/copilot/skills/drawio/SKILL.md` | 54–94、327–349 | 宿主入口原文相同。保留固定连接锚、折点及父坐标规则；跨组连线按共同上层组织。 |
| `plugins/cursor/skills/drawio/SKILL.md` | 54–94、327–349 | 宿主入口原文相同。保留固定连接锚、折点及父坐标规则；跨组连线按共同上层组织。 |

## figures4papers

| 入口文件 | 本地行 | 对架构图的取舍 |
| --- | --- | --- |
| `scientific-figure-making/SKILL.md` | 17–33 | 共享图例和子图标识有助于同一硬件的多视图对照。 |

## hdldiagZero

| 入口文件 | 本地行 | 对架构图的取舍 |
| --- | --- | --- |
| `skills/hdldiagzero/SKILL.md` | 25–53 | 先定位顶层、追踪实例与驱动，再核对端点。时钟、复位是问题焦点时必须保留。 |

## nature-skills

| 入口文件 | 本地行 | 对架构图的取舍 |
| --- | --- | --- |
| `skills/nature-academic-search/SKILL.md` | 26–53 | 先确定资料与问题的对应关系，检索结果回查原始技术文档。 |
| `skills/nature-citation/SKILL.md` | 21–37 | 保留来源定位，使关键事实能回到具体页或条款。 |
| `skills/nature-data/SKILL.md` | 21–40 | 保存数据口径与输入版本，可复算速率和容量。 |
| `skills/nature-downloader/SKILL.md` | 86–104、132 | 按资源类型记录来源及版本。文献下载服务不随技能引入。 |
| `skills/nature-experiment-log/SKILL.md` | 29–41、65 | 把所用输入、复核操作和结果写入断点。 |
| `skills/nature-figure/SKILL.md` | 49–69 | 按最后交付的版面核对图例、字级、线宽与导出。 |
| `skills/nature-image2ppt/SKILL.md` | 38–49、139–166 | 使用同一源图事实台账，重建后逐页比较；保留对象编辑性。 |
| `skills/nature-literature-pipeline/SKILL.md` | 60–81 | 同一份来源可供多个视图使用，逐图记录实际引用的小节。 |
| `skills/nature-paper-card/SKILL.md` | 24–59、73–89 | 先定来源边界再提取机制，方案假设单列。 |
| `skills/nature-paper-to-patent/SKILL.md` | 26–42、85 | 抽取对来源的忠实与交付校验。专利撰写流程不纳入。 |
| `skills/nature-paper-trans/SKILL.md` | 33–48、69 | 翻译后逐页比对术语和图号，保留端口标识的大小写。 |
| `skills/nature-paper-xray/SKILL.md` | 28–48 | 把核心机制、条件、限制和作者未证明的部分写清楚。 |
| `skills/nature-paper2ppt/SKILL.md` | 24–54 | 按论文类型确定要解释的机制，将其落实到有名称的图元。 |
| `skills/nature-paper2word/SKILL.md` | 120–133、155 | 按输出格式核对实际成品。Word 中的复杂工程图优先配可编辑 Visio。 |
| `skills/nature-polishing/SKILL.md` | 32–38 | 修正文案时保留信号名、单位、量化限定词。 |
| `skills/nature-proposal-writer/SKILL.md` | 19–41 | 集中维护设计决策、假设与输入文件，便于接续。 |
| `skills/nature-reader/SKILL.md` | 28–44 | 先识别文件类型，再选解析方式；多页图保留全部页面清单。 |
| `skills/nature-ref-verifier/SKILL.md` | 43–61 | 用字段级比对定位改动、矛盾和缺证，并记录位置。 |
| `skills/nature-response/SKILL.md` | 23–54 | 将审阅意见落实到具体节点、边或页，并记录修复结果。 |
| `skills/nature-reviewer/SKILL.md` | 53–66、128 | 按严重度报告能移动设计结论的问题，复查被修复连接。 |
| `skills/nature-rockmech/SKILL.md` | 36–91 | 岩石力学本构和试验参数不适用于 FPGA 架构图。 |
| `skills/nature-shared/SKILL.md` | 6–33 | 公共规则独立维护，入口只载入任务所需分支。 |
| `skills/nature-social-science/SKILL.md` | 42–60 | 社会科学构念/抽样流程不纳入。分类证据的想法用于分辨实现、推断和方案。 |
| `skills/nature-statistics/SKILL.md` | 33–51 | 性能数字须带假设、测量口径和来源。 |
| `skills/nature-writing/SKILL.md` | 34–40 | 同一事实在图、注释及讲解使用一致的术语和限定条件。 |

## plotneuralnet

| 入口文件 | 本地行 | 对架构图的取舍 |
| --- | --- | --- |
| `SKILL.md` | 47–62、172 | 借尺寸/维度标注与跨层旁路，同步保留方向。3D 示意不自动代表芯片物理区域。 |

## tikz-diagrams

| 入口文件 | 本地行 | 对架构图的取舍 |
| --- | --- | --- |
| `SKILL.md` | 64–98、121–138、241 | 按矢量原稿和最终渲染分别检查标签、裁切、线穿框和视觉顺序。 |

## wavedrom-gen

| 入口文件 | 本地行 | 对架构图的取舍 |
| --- | --- | --- |
| `skills/wavedrom-gen/SKILL.md` | 22–53 | 从观察到的时钟沿、有效窗口及信号别名绘制时序辅助图；不把请求发出当成接受。 |

## 从入口继续核对的材料

- `hdldiagZero` 的 `references/extraction.md`、`references/validation.md` 与 `references/schema.md` 用于区分层次端口、线网、显示属性和复核项目。
- `dashmotion` 的 `references/architecture-mode.md` 与 `scripts/check_fidelity.py` 用于核查静态节点、边和标签覆盖。
- `tikz-diagrams` 的 `scripts/check_tikz_visual.py` 用于对照实际成图审阅字号及文字位置的做法。
