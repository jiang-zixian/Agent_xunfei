# Agent_xunfei 迁移仓库

三个项目统一保存在本仓库中：

- `VisualClaw/`：智能眼镜 Agent、攻击评测与外置防护。
- `neon/`：G1 人形机器人 Agent、攻击评测与外置防护。
- `go2/`：机器狗 Agent、攻击评测与外置防护。

在 Ubuntu 中执行 `git clone --recurse-submodules` 获取本仓库和四个固定版本的上游源码。三个目录应保持同级；VisualClaw 和 go2 默认从 `neon/strands-repro/config/local_config.json` 读取私有模型配置，也可设置 `AGENT_XUNFEI_CONFIG` 指定位置。复制 `neon/strands-repro/config/local_config.example.json` 后在新机器填写密钥。

Python 虚拟环境、缓存、大型运行产物和密钥未纳入 Git。按各目录 README 重建环境。已完成实验的原始运行目录若需要完整保留，请另行备份。
