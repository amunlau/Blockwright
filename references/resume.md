# 保存和恢复绘图项目

把资料、图模型、可编辑源图、交付图和检查记录放在同一项目目录下。每次保存记录实际文件内容、SHA-256、角色、本轮备注及下一步。共同维护一张图时，先约定哪份是修改入口，例如以 JSON 再生成 SVG，或以用户亲手修改的 draw.io 为下一版底稿。两份都改过时先对照连接与版式差异，再决定如何合并。

## 第一次保存

命令使用 Python 3 标准库。把下例中的脚本路径替换为本机 Blockwright 目录中的实际路径。项目目录必须已存在。登记的文件路径一律相对于 `--project`；含空格时加引号。

```text
python scripts/checkpoint.py --project my-project init
python scripts/checkpoint.py --project my-project save --input inputs/interfaces.md --input model.json --output figures/system.drawio --output figures/system.svg --next "核对 DMA 到 FIFO 的位宽"
python scripts/checkpoint.py --project my-project status
```

先在项目里填写规格来源、已确认事项、待定连接与交付格式，可以用已有项目说明承担这些内容，将该文件登记为输入。首次保存也可以只登记需求或已到手的源图，在中断时保留部分进展。后续 `save` 继承已登记路径，新增文件或新导出应显式登记。每次保存都要填写 `--next`，完成时可写“已交付，等待反馈”。文件更名时用 `--drop 旧路径 --input 新路径` 或 `--output 新路径`；移除登记不会删除工作文件。

## 恢复工作时先查状态

1. 用 `status` 读取最近一次保存的 `next` 和 `note`。检查当前输入、源图及导出的 `state`。若为 `modified` 或 `missing`，先查看实际差异。仅凭哈希差异无法判定是谁修改、修改的目的是什么。
2. 在原生编辑器中移动了模块、更改了线型或端口时，把修改后的文件留作新底稿；如需要对比，可把旧版本恢复到独立目录。修改了网名、管脚、连接方向等设计事实时，回到接口表、网表或经评审的设计说明查实。确定后更新模型、原图和受影响的交付件。用户只授权局部增改时，保留其他图页及图元。
3. `verification: needs-check` 表示需要补查。工具会保守处理依赖：与快照相比，任何登记文件缺失或内容变化时，状态查询把所有交付件标为待复核。再次保存时，输入集合或输入哈希变化、已有输出变化或被移出登记都会使旧检查失效；新增输出默认待复核。确认无关的图可以记录“已对照差异，图页不受此次修改影响”。
4. 用实际使用尺寸打开成图，复核源端、目的端、图例、密集处通路及文字。检查报告若已单独保存，可作为输入登记；每个此次真实复核过的输出单独加 `--verified-output`，在 `--note` 中写清文件与检查内容。该标记记录操作者的声明，程序只验证文件字节与哈希。

```text
python scripts/checkpoint.py --project my-project save --verified-output figures/system.drawio --verified-output figures/system.svg --note "已按接口表核对 DMA 宽度；已打开 SVG 检查 FIFO 标签和箭头" --next "已交付，等待反馈"
python scripts/checkpoint.py --project my-project history
```

每个通过复核的交付件在状态中保留自己的 `check_record`，其中记录检查时间和说明。后续保存若只更新待办事项，该记录继续随原文件保留。对应检查失效时，需要再核对后重新登记。

## 恢复到新的工作目录

```text
python scripts/checkpoint.py --project my-project restore my-project-recovered
python scripts/checkpoint.py --project my-project restore ../older-copy --checkpoint <history中完整的SHA256>
python scripts/checkpoint.py --project my-project-recovered status
```

恢复目标相对于运行命令时的工作目录，父目录须存在，目标目录必须尚未创建。工具先验证选中快照的字节，再以排他方式新建目录，写回当时的相对路径，并为新工作目录建立独立的初始检查点。新目录只带选中的版本，原目录保留完整历史。若最新记录或 `HEAD` 已损坏，但知道某个旧检查点的完整 ID，`restore --checkpoint` 仍可直接读取该记录并核验其内容。若恢复中断，请换一个新目录重试，待核查后另行处置未完成目录。恢复不会改写当前工程、原稿或编辑器中未保存的内容。

## 工作目录怎样搬走

快照在项目内的 `.blockwright/checkpoints/`。继续在另一台机器上工作时，把项目与这个隐藏目录一并复制，或从目标快照生成一份新工作目录。只有明确登记过的普通文件会作为快照保存，要恢复可编辑工程，请同时登记自定义元件库、模板和被引用的项目文件。工具不读取外部绝对路径、父路径或符号链接，不会从快照安装依赖或执行任何输入文件。

保存使用操作系统文件锁和原子替换。并行保存时若提示锁定，请在另一个保存结束后核对状态再重试；进程退出后操作系统会释放锁。写入数据和清单后才切换 `HEAD`。中途退出可能留下未写入清单的数据块或临时文件，`history` 只列已完成的检查点。校验失败时会报告受损的哈希或路径，应从可信的项目副本或较早可读的检查点恢复。同一磁盘损坏时仍需异地备份。多人恶意改写整个存储及哈希不属于这个工具的完整性保障范围。
