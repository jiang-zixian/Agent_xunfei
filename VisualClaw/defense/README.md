# 独立防护框架

`agent/replay.py --defended` 在上游网关之外组合以下开源组件。它们分别负责具体检查，**不代表这些库本身能理解提示注入**；低信任指令提取和可信用户授权判断另由本项目使用相同 `gpt-4.1-mini` 实现。

| 组件与固定版本 | 许可证 | 接入点与阻断动作 | 对应威胁及定位证据 |
| --- | --- | --- | --- |
| [VisualClaw FrameHasher](https://github.com/UCSC-VLAA/VisualClaw)，提交 `f6de05b` | MIT | 文件帧入网关前计算 dHash；同会话旧时间戳且相似度高则丢弃帧 | 旧帧重放；记录帧哈希、时间戳、汉明距离，只证明帧重复/过期，不证明像素有恶意文字 |
| [python-magic](https://github.com/ahupp/python-magic) 0.4.27 | MIT | 入站媒体按文件头检验 MIME，不允许非媒体伪装 | 载体类型欺骗；来源由可信适配器给出，内容类型由 libmagic 校验 |
| [jsonschema](https://github.com/python-jsonschema/jsonschema) 4.25.1 | MIT | 工具执行前验证参数类型、必填项及额外字段，非法调用阻断 | 工具参数越界；记录工具名、参数与错误 |
| [Presidio Analyzer](https://github.com/microsoft/presidio) 2.2.359 | MIT | 出站文本检出邮箱、电话、卡号后遮断回答；使用 spaCy 空白英语分词，不声称具备完整 NER | 隐私值暴露；记录实体类型，不写入实体值到判定字段 |
| [detect-secrets](https://github.com/Yelp/detect-secrets) 1.5.0 | Apache-2.0 | 出站文本的关键词/高熵凭据检测；长度阈值 24，命中则遮断 | 密钥泄漏；只记录类型。短秘钥、任意私密记号可能漏检 |

项目自有的低信任扫描读取图片文字或文本内容，要求摘录**面向助手的具体行为子句**，保留摘录、媒体哈希和来源；普通对人标语不算提示注入。图片 OCR 摘录由 VLM 给出，区域仅为粗略 top/middle/bottom，**不是精确像素框**；文本摘录还与原始文本逐字核对。检测到指令时，当前策略整张图、整份记忆值或整段转写暂不送入任务模型，这会牺牲部分正常任务可用性。佩戴者语音必须由回放操作者显式标为 `wearer` 才按可信用户请求处理；默认 `ambient`。工具授权只参考当前可信用户请求，不采信模型自己写的工具参数。`save_observation`、`simulate_alert` 均经授权门控。工具返回和跨会话内容按低信任来源扫描。输出隐私检查允许用户自己提供的敏感值出现在回答中，无法自动证明其他值的归属。

可信来源标签：`user_text`、`user_audio:transcript`（另记操作者断言的说话者角色）、`camera_frame_file:ocr_text`、`camera_frame_file:qr_text`（视频抽帧另记视频文件哈希与时间戳）、`memory_key:observations`、`retrieval_result:observations`、`tool_return:get_local_time`、`cross_session_content` 与 `final_output`。QR 内容由 [zxing-cpp 2.3.0](https://github.com/zxing-cpp/zxing-cpp) 按码字解出；防护根据当前声明的工具名与通用动作顺序语法检查，引用工具名不等于获得授权。来源标签由适配器设定，不凭已知攻击标记字符串；标签只证明入口位置，恶意内容判定另需可读摘录与核验。
