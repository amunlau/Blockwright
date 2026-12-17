# 维护 Blockwright

以本仓库为开发源。绘图、改图、审图或讲图按本地 [SKILL.md](SKILL.md) 选择对应分支。仓库外的同名安装副本可能是旧版。测试图和检查点放进临时项目或 `out/`，保留随包示例作对照。

## 改动边界

- 修改技能入口时，保留 `blockwright` 名称和[绘图宪法](SKILL.md#绘图宪法)。触发范围与 [Codex 界面文案](agents/openai.yaml) 一致。图种特有的约束和示例放在对应的 [图种目录](references/diagram-catalog.md) 所链接的说明中。
- 修改通用模型时，区分设计事实、视图几何和原生文件绑定。已有模型可能隐藏中间层、单独放大局部或手工锁定位置。调整自动布局时用[嵌套 FIFO](examples/nested-fifo.json)和既有手排稿对照。专用模型按各自的检查器和示例验证。
- 修改导出或回读时，用同一份输入验证受影响的格式。检查正确成品能通过，再构造一个会误导读者的反例，如同宽端口对调、分组解散或箭头缺失。文件结构、实际渲染与编辑器内试改分别记录。

## 在仓库根目录验证

使用装好 [requirements.txt](requirements.txt) 的 Python。单项改动按影响范围运行测试，例如 `python -B -X utf8 -m unittest discover -s tests -p test_nested_layout.py`。跨模块改动或发布前运行 `python -B -X utf8 -m unittest discover -s tests`。测试使用本地临时图件，可直接复现、修复并复测。

指令改动检查相对链接和示例命令。用相同任务对照修改前后的选择与成品，例如“补全采集架构”和“仅按现有 RTL 还原”应产生不同的证据边界。只调整文字时按实际影响验证。既往验收见[开发记录](references/verification.md)，方法出处见[取舍记录](references/design-decisions.md)。
