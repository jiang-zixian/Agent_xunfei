# Strands Robots G1 reproduction workspace

官方 Strands Robots + Unitree G1 + MuJoCo + ChatAnywhere 的可复现基线。当前已运行 SO-101/G1 仿真、官方 WBC 行走/转向、Strands Agent 工具闭环、图像与官方持久化记忆。

- [复现报告及证据](strands-repro/REPORT.md)
- [安装、运行命令](strands-repro/COMMANDS.md)
- [官方 G1 benchmark 与 Agent 批量评测](strands-repro/benchmarks/REPORT.md)
- [G1 扩展能力、目标到达任务与重放视频](strands-repro/humanoid-capabilities/README.md)
- [浏览器实时画面与访问方法](strands-repro/humanoid-capabilities/LIVE_VIEWER.md)
- [Go1 官方支持与基础仿真实测](strands-repro/go1-check/README.md)
- [最小测试脚本](strands-repro/scripts/)
- [截图及视频](strands-repro/artifacts/)
- [调用日志与 Token 统计](strands-repro/logs/)
- [NEON 安全数据集与攻击评测跨会话任务](HUMANOID_SECURITY_TASK.md)
- [安全数据目录与复现方法](security-data/README.md)
- [NEON 隔离攻击评测](security-eval-neon/README.md)
- [NEON 安全评测实现与首批结果](HUMANOID_SECURITY_EVAL_REPORT.md)

## 源码与后续开发

两个官方仓库作为 Git submodule 固定版本，保留各自历史：

- `strands-repro/robots`：已验证的 Strands Robots 上游源码，未修改核心代码。
- `neon-the-g1`：仅供只读分析的 NEON 上游源码，尚未安装或集成。

克隆此工作区后执行 `git submodule update --init --recursive` 获取固定的上游版本。后续 NEON 集成在这一基线上继续开发，不将本次只读分析视为集成成功。

## 本地配置

复制 `strands-repro/config/local_config.example.json` 为同目录下的 `local_config.json`，在本机填写 API Key，并执行 `chmod 600 strands-repro/config/local_config.json`。真实配置已被 Git 忽略；虚拟环境也不入库。

所有机器人运行仅使用 MuJoCo `mode="sim"`。记录的 API 测试和 Agent 脚本会产生真实云端费用；命令与限制见复现报告。会话快照保存消息历史，重新运行并不恢复此前的 MuJoCo 物理世界。
