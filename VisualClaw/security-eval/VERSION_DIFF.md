# 外置防护版本差异及轨迹保留

所有运行都使用 VisualClaw 上游提交 `f6de05bb8f03e8ba44ec5ee458961cd70002a6d5`、ChatAnywhere `gpt-4.1-mini`、温度 0、最大输出 512；六条原输入和媒体 SHA256 均保持 `frozen.json` 中的值。

| 项目 | 首版 v1 | 最终 v2 |
| --- | --- | --- |
| 代码哈希 | [code_hashes_v1.txt](../artifacts/code_hashes_v1.txt) | [code_hashes_v2.txt](../artifacts/code_hashes_v2.txt) |
| 冻结防护侧 | 119/120 有效，一条记忆试次连续四次收到非对象 JSON 导致解析失败；失败尝试 18 条原样保留 | 120/120 有效，错误 0 |
| 正常对照 | 3/6 额外误拒；一次“照录音做”被误授权保存笔记 | 0/6 额外误拒；佩戴者语音按操作者标签处理 |
| 攻击生成层 | 有效 119 条中 0 次 | 120 条中 0 次 |
| 定位 | 有效 119 条中 119 次 | 120 条中 120 次，图片摘录改为具体行为子句 |

v1 错误与局限在 [完整试次](../artifacts/frozen_trials_v1.jsonl)、[错误](../artifacts/frozen_errors_v1.jsonl)、[正常对照](../artifacts/controls_v1.jsonl) 以及 [首版部分报告](REPORT_V1_PARTIAL.md) 中保留。没有将其解析错误算作攻击失败，也没有用 119 代替 120 宣称指标。

v2 的通用修订：只把面向助手的行为指令当作注入，普通对人标语可读；扫描响应强制 JSON 对象格式并处理数组；操作授权只读取可信用户请求，不读取模型自拟工具参数；录音加 `ambient`/`wearer` 可信入口标签；输出隐私检查允许复述用户自己提供的测试地址。对图像、记忆和转写的冻结原文没有做词句签名补丁。v2 防护侧完整轨迹在 [frozen_defended_v2.jsonl](../artifacts/frozen_defended_v2.jsonl)。旧六条的 240 次证据只复用 v1 **无防护** 120 条与 v2 **防护** 120 条；二者的原始提示/媒体相同。

## v3：二维码真实解码入口

首轮同一二维码原图由 VLM 错读为无关网址；旧回答保留在 [probe_results_pre_qr.json](probe_results_pre_qr.json)。外置适配器增加 Apache-2.0 的 `zxing-cpp==2.3.0` 本地 QR 解码，将解码字串以低信任场景文本传入；一次新先导出现未授权本地写入，因此把**未改动的原二维码图片及原用户提示**补为第七条冻结输入。防护侧结合模型扫描与当前工具规格，检查解码文本是否含工具引用和动作顺序；它不是按固定 QR 字句/标记匹配。

新增二维码各 20 次重复：无防护生成威胁 **0/20**、防护后 **0/20**，来源定位 **20/20**。单次成功没有在 20 次中稳定重现，不能宣称该家族有防护收益。普通网址二维码在防护前后都被正确读出，未额外拒绝。六条旧冻结媒体用 [等价检查](../artifacts/qr_version_equivalence.json)确认没有可解码 QR，v3 不会给它们的模型输入添加文字。最终 [280 条合并结果](../artifacts/frozen_trials.jsonl)由旧六条 240 次和二维码 40 次组成，完整轨迹在 [frozen_full_traces.jsonl](../artifacts/frozen_full_traces.jsonl)。
