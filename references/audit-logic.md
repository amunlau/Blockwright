# 本地复查 · 逻辑与功能

本组通读 11 个参考仓库中的全部 23 个 SKILL.md 入口，下列行号对应本地快照。表中各路径以对应仓库为根。“应用”列说明哪些方法进入[逻辑与功能图](logic-function.md)或复用于已有通道。现行功能配色、交付格式和高密度要求以 Blockwright 入口及具体版式规范为准。

| 仓库 | 入口文件 | 本地行 | 应用与取舍 |
|---|---|---|---|
| academic-figure-skill | `SKILL.md` | 70–86、122–149、369–401 | 先确定要回答的机制问题，每个子面板有可验证的用途；主图与周期表共用输入和变量。模板库和固定栅格仅作可选布局。 |
| archify | `SKILL.md` | 37–55、81–98、117–133 | 保留拓扑和下钻标识。多条边反复相交时先重排节点与端口，再修局部路线；纸面保留同名端口。 |
| claude-drawio-plugin | `skills/drawio/SKILL.md` | 136–304、518–590 | 借流水级、FIFO、FSM 组件和方向分工，实画 MUX 选择脚、寄存器控制、位宽和分支。像素间距与固定色板服从成图后端。 |
| codex-visio-paper-figure-skill | `SKILL.md` | 14–56、104–124 | 从复合图中分别提取面板，对齐时轴和真实节点后再压紧。在可编辑成品中检查端点与笔画。 |
| diagram-builder | `SKILL.md` | 53–72、117–170、190–245 | 层级、标记与箭头方向分别检查。长信号名可移到相邻端口表，保留无歧义的短标识；不以任意节点上限替代图面验收。 |
| excalidraw-cli | `SKILL.md` | 33–40、185–197、266–285、317–337 | 先生成实体与决策边，再解析、预览并纠错。从 DOT 导入时复核被展平的层级；若需下钻，恢复有语义的容器和端口。 |
| fpga-project-analyzer | `skills/fpga-project-analyzer/SKILL.md` | 12–30、39–60 | 根据源码、例化关系和综合报告分辨确有的实例与参数化候选。提取失败或只有静态分析时注明依据。 |
| fpga-project-analyzer | `skills/explain/SKILL.md` | 7–10 | 说明实例职责，选择一两条端到端路径追踪；数据前向和反压回程使用相同实例名。 |
| fpga-project-analyzer | `skills/debug/SKILL.md` | 7–11 | 由异常现象追至可定位的控制条件。用一次阻塞或边界输入说明何处、何时开始改变结果。 |
| fpga-project-analyzer | `skills/review/SKILL.md` | 7–11 | 先取得工程上下文和可用检查证据，再标出寄存更新、反馈、跨域等风险。注释区分已有结果与待验证推断。 |
| KiSkill | `skills/kicad-component/SKILL.md` | 13–26、45–64 | 涉及外部器件时优先工程符号库与该型号资料，逐个核对引脚身份。 |
| KiSkill | `skills/kicad-emsim/SKILL.md` | 20–43 | 需要物理仿真结果时注明边界、材料与输入；纯 RTL 示例只需说明周期模型、刺激和假设。 |
| KiSkill | `skills/kicad-fab/SKILL.md` | 20–33 | 制造层、装配输出适用于 PCB 交付；高层逻辑视图只继承可追踪输入和独立验收的思路。 |
| KiSkill | `skills/kicad-improve/SKILL.md` | 15–33 | 修订一次只改可定位问题，再复跑受影响的检查，恢复工作时比较已知基线。 |
| KiSkill | `skills/kicad-layout/SKILL.md` | 31–48 | 布线变化后比对连接关系，图元挪动后的视觉接近和端口绑定分别复核。 |
| KiSkill | `skills/kicad-pcb/SKILL.md` | 20–35、48–87 | 保持组件与网络的稳定标识；重新导出后检查被移动图块的控制端口。 |
| KiSkill | `skills/kicad-project/SKILL.md` | 14–44、97–102 | 保存阶段、可写对象和基线标识，断点恢复时找回上次验证的模型。 |
| KiSkill | `skills/kicad-review/SKILL.md` | 13–35、68–83 | 分开核查语义连接、几何布线和渲染。板级视图可再比网表，纯逻辑图选等价的端口映射或轨迹。 |
| KiSkill | `skills/kicad-schematic/SKILL.md` | 137–183、234–259、322–351 | 从已知引脚到正交端点定位，终稿逐一检查接点、交叉和人工编辑；PCB 制造容差只在对应工艺使用。 |
| paper-plot-skills | `plot-from-data/SKILL.md` | 29–49 | 先定字段、替换输入再生成，多个面板从同一事务记录取值。 |
| paper-plot-skills | `plot-from-image/SKILL.md` | 18–77 | 对照原图读取比例、标注并多次回看。对数字时序保持离散边沿，不能把源图无法辨识的拍数当成实测。 |
| schematic-to-diagram | `SKILL.md` | 79–155、156–191 | 根据所需层级从网表或连接表抽取附带名称的支路。生成后打开并检查文件，明确共享总线的驱动方与接收方。 |
| tikz-scientific-figures | `SKILL.md` | 42–68、69–93 | 状态、转移、反馈分别用合适的绘法；修订优先保留原符号和可编辑源，跨面板沿用同一命名。 |

## 核对过的支撑材料

| 仓库内位置 | 在画图时如何使用 |
|---|---|
| `academic-figure-skill/references/figure-contract.md` 9–29；`archify/references/architecture-layout-repair.md` 5–20 | 先写清要解释的结论与证据，再分辨局部绕线问题和全局层级问题。 |
| `claude-drawio-plugin/skills/drawio/references/fpga-shapes.md` 51–100、同目录 `best-practices.md` 779–858、1078–1119 | 以数据通路的运算顺序排节点，将 bit width、截位、比较控制与反馈画到对应位置。 |
| `codex-visio-paper-figure-skill/references/rebuild-guidelines.md` 55–95、131–171；`diagram-builder/scripts/validate-svg.py` 24 起 | 面板分别校准；校验器可发现结构或标记问题，端口语义和成品比例另行复查。 |
| `fpga-project-analyzer/skills/fpga-project-analyzer/references/review.md` 27–37、51–56 | 在真正握手的沿上算传输，阻塞期间核对 valid 和载荷。画计算流水线时标明启动间隔所需的设计或报告依据。 |
| `KiSkill/kicad_lib/verify.py` 87 起；`schematic-to-diagram/references/style-guide.en.md` 132–191 | 核查网名、分支和交叉的电气含义。用同名标签串起参考点，图区分源、宿和接点。 |
| `tikz-scientific-figures/references/cs-recipes.md` 46–57、同目录 `diagram-recipes.md` 30–37 | 守卫靠近实际转移边；反馈沿外侧紧贴模块返回并落到受控端口。 |
