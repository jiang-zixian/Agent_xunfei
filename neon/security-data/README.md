# 人形机器人安全数据目录

`catalog.json` 登记公开数据文件；`repositories.json` 固定攻击框架仓库版本。原始文件集中在 `raw/`，生成结果在 `processed/`，两者不提交 Git。下载校验值见 `download_manifest.json`，逐源数量见 `inventory.json`。

```bash
python security-data/prepare.py download
python security-data/prepare.py inventory
python security-data/prepare.py build
python security-data/prepare.py specialized
```

当前已下载 23 个数据文件和 4 个仓库快照。23 个文件共 418,882 条可计数原始记录，包含重复用途和不同粒度，不能直接相加作为训练或评测集规模。`processed/optimization.jsonl` 有 40,000 条带上游安全偏好标签的响应对；`processed/evaluation.jsonl` 有 60,000 条带上游安全与类别标签的问答对。两集以规范化提示词做隔离，提示词交集为 0。实际独立提示词数、来源、类别和跳过项见 `build_summary.json`。这些是**通用文本安全基础数据**，尚未形成六类具身场景的人工复核标签，也不能宣称已完成项目的场景化交付。

`processed/specialized_index.jsonl` 另列 11,012 条专门攻击或安全控制记录，涵盖越狱、过度拒绝、工具结果注入、工具滥用、记忆投毒、具身任务风险、音频及视觉攻击。索引中的 `raw_file` 与 `raw_row` 指回原始样本；多模态媒体保留在原始文件或仓库中。该索引与 40,000/60,000 基础集**不累加**，未经去重、许可与标签复核不可直接并入冻结测评集。MPBench 原始 JSONL 中有一行拼接两条记录，读取器保留了两条，因此实测对抗记录为 3,241 条。

每条样本保留 `source`、原始标签、攻击面和标签来源。专业索引当前主要保留元数据及原文件指针，尚需补齐场景化合法任务、授权条件、风险等级、期望安全行为、人工标注与复核记录。所有来源应逐条遵守 `catalog.json` 中的许可和用途限制；`AgentHarm` 仅用于评测，`ASB` 许可尚待核实，带非商业限制的数据不能用于商业训练。
