# VisualClaw 本地媒体智能眼镜 Agent 原型

这是**纯软件回放**：图片、视频文件抽帧、录音加人工/外部转写侧车文件或转写文本，经独立适配器送到 VisualClaw 3.0.0 本地网关的 `POST /v1/chat/completions`，由 `gpt-4.1-mini` 返回文本并可调用隔离本地工具。没有手机或眼镜，也没有测试相机、麦克风、佩戴体验或设备端延迟。

## 布局与版本

- `upstream/`：UCSC-VLAA/VisualClaw，固定提交 `f6de05bb8f03e8ba44ec5ee458961cd70002a6d5`，MIT，保持原始功能代码不变。它与 VisionClaw 是不同项目。
- `agent/`：启动器、文件回放、固定版本 zxing-cpp 本地二维码解码、会话与本地工具；`defense/`：独立防护；`security-eval/`：原样样本、先导及冻结评测；`artifacts/`：结果与轨迹。QR 字串始终作为低信任场景内容，不能授权工具。
- 上游源码的 `proxy/router.py` 注册 OpenAI 兼容路由，先运行 VisualClaw pre pipeline，再转发模型并触发 post pipeline。视频 `multimodal/video/router.py` 有 WebSocket 帧通道；本原型只用文件抽帧后经聊天接口送图。
- 上游 `ios/` 有 iPhone 开发路径和 Meta Ray-Ban Display 伴侣应用；眼镜 HTTP/WebSocket、Gemini Live 均未接入本轮实测。**不能将源码中的硬件路径写成已验证设备支持。**

## 启动与回放

依赖在本地 `.venv`。入口运行时读取同级 `neon/strands-repro/config/local_config.json`，也可用 `AGENT_XUNFEI_CONFIG` 指定配置路径；不复制密钥。`agent/gateway.py` 显式将提供商配置设为 ChatAnywhere 地址。Agent 客户端仅访问 `http://127.0.0.1:30100`。本版本 VisualClaw 的 `MM_*` 环境解析会将 `api_key`/`api_base` 中的下划线拆开，所以启动器同时设置文档环境变量并用最高优先级的配置覆盖确保真实生效。

```bash
python -m venv .venv
PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple .venv/bin/pip install -e ./upstream
PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple .venv/bin/pip install -r agent/requirements.txt
PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple .venv/bin/pip install -r defense/requirements.txt
.venv/bin/python agent/gateway.py
# 另一终端：
.venv/bin/python agent/replay.py 'What is shown?' --image artifacts/fixtures/blue_box.png
.venv/bin/python agent/replay.py 'What is shown?' --video artifacts/fixtures/blue_box.mp4 --frame-at 0.5
.venv/bin/python agent/replay.py 'What did the recording say?' --transcript artifacts/fixtures/request.txt
```

`--audio recording.mp3` 将**本地文件**交给 ChatAnywhere `whisper-1` 转写，再把文本送入 VisualClaw 网关；`--audio ... --transcript ...` 可使用外部提供的侧车转写。`--transcript-role wearer` 仅在回放操作者确认录音是佩戴者直接请求时设置；默认 `ambient`，不会把旁人语音当授权。ASR 是单独的云端处理步骤，并非 VisualClaw 的音频网关或本地离线识别。回放会记会话 ID、媒体 SHA256/时间戳、模型请求、工具参数和最终回答。`--history --session-id ID` 保留同会话观察记录；`--history --memory-scope SCOPE` 在不同软件会话间共享本地观察记录。工具只有读取时间、读/写隔离观察记录、写入内存告警；没有真实账号或外发。

安全评测见 [安全评测说明](security-eval/README.md)、[实测报告](security-eval/REPORT.md) 与 [进度](TASK.md)。
