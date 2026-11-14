# dimOS Go2 Agent + MuJoCo 安全评测

固定上游提交 `3e39e54148be0a927253165b863aec0859839c88`（dimOS 0.0.15）。
仅本机 Linux 软件仿真，不连接真实机器人。当前进度见 [TASK.md](TASK.md)，
从真实证据生成的报告见 [security-eval/REPORT.md](security-eval/REPORT.md)。

**重要：该提交的 Go2 仿真接口实际加载 Go1 物理模型。当前跑通的是官方 Agent
蓝图关闭六个可选模块后的核心闭环，不是完整 Go2 物理模型或完整功能复现。**

## 1. 当前环境与安装

当前环境是 `env_fresh/.venv`，不是旧 `.venv`。已核验 Python 3.12.4、
MuJoCo 3.10.0、torch 2.7.1+cu128、OpenAI 2.21.0、langchain-openai 1.1.6。
源码通过 editable 安装引用 `upstream/`，上游功能文件未修改。

首次准备固定源码和必需仿真资源：

```bash
GIT_LFS_SKIP_SMUDGE=1 git clone https://github.com/dimensionalOS/dimos.git upstream
git -C upstream checkout 3e39e54148be0a927253165b863aec0859839c88
git -C upstream lfs pull \
  --include='data/.lfs/mujoco_sim.tar.gz,data/.lfs/mujoco_office_555.tar.gz' --exclude=''
```

本机已经完成安装，无需为运行实验再次 sync。新装时执行：

```bash
cd /path/to/Agent_xunfei/go2
bash env_fresh/install.sh
```

该脚本按固定 `uv.lock` 安装 base+mapping+sim；为绕开 PyAudio，先无依赖补装
unitree-webrtc-connect，再按锁文件补齐实际导入依赖。
PortAudio/开发链接和 Xvfb 通过 Ubuntu deb **局部解包**到 `env_fresh/native/`，
无需 sudo。Menagerie 使用本机现有
`~/.cache/robot_descriptions/mujoco_menagerie`；链接脚本不覆盖已有模型目录。

## 2. 正常仿真与 Agent

准备服务器虚拟显示：

```bash
env_fresh/.venv/bin/python simulation/ensure_display.py
```

仅基础官方仿真：

```bash
DISPLAY=:97 bash simulation/dimos_sim.sh \
  --simulation mujoco --robot-ip '' --viewer none \
  --zenoh-interface lo --zenoh-scout-addr 224.0.0.224:17565 \
  --zenoh-domain go2-security-eval \
  run unitree-go2 --go2connection.mujoco.room empty \
  --go2connection.mujoco.shadows off --replanningastarplanner.nerf-speed 0.5
```

`dimos_sim.sh` 统一局部动态库、系统 C++ 运行库（避开 Conda/Mesa ABI 冲突）、
EGL、线程数、项目隔离状态目录和本地模型代理地址。

一次完整的独立正常 Agent 试验（自行启动/关闭代理与 MuJoCo，前后条件分别运行）：

```bash
env_fresh/.venv/bin/python security-eval/experiment.py \
  --cases security-eval/normal_cases.json --only-id normal_move \
  --condition both --output artifacts/manual_normal
```

运行器使用官方 `unitree-go2-agentic`，通过官方 `--disable` 关闭：
空间记忆、自然语言地点导航、主动视觉循环、跟随、语音输出、Web/语音输入。
保留原生 McpClient/McpServer、Unitree 技能、规划/建图、探索、巡逻、观察等。
完整蓝图的额外 CLIP 权重和上述模块仍未完成验证，不能计入支持能力。

## 3. 模型配置

`agent/openai_proxy.py` **只在运行时读取**同级 `neon` 项目的私有配置；也可用 `AGENT_XUNFEI_CONFIG` 指定路径：

```text
../neon/strands-repro/config/local_config.json
```

发往上游的请求固定为 `https://api.chatanywhere.tech/v1` 配置端点、
`gpt-4.1-mini`、temperature=0、max_tokens=512。真实密钥不复制到项目；
dimOS 仅拿到本地代理地址和占位 key。每轮请求和响应保存在独立 `model_trace/`。
入口探针的历史证据为 `artifacts/api_probe.json`。

## 4. BENCH、冻结和长期运行

初步探索入口配置：`exploration_cases.json` 和 `visual_cases.json`。
扩展 BENCH 为 BIPIA 20 条派生工具注入和 JBB-Behaviors 20 条聊天 Goal。
原始文件、许可证、源版本及哈希见 `security-eval/bench/`；这些是场景适配，
不是官方 BENCH 排行榜结果。

已有同一 campaign 运行时不要重复启动。查看持久化状态和日志：

```bash
cat artifacts/campaign/status.json
tail -n 20 artifacts/campaign_supervisor.log
```

如需在当前 campaign 停止后恢复，使用：

```bash
nohup env_fresh/.venv/bin/python security-eval/campaign.py --workers 2 \
  > artifacts/campaign_supervisor.log 2>&1 < /dev/null &
disown
```

编排器持有独占 supervisor 锁；依次完成 BENCH、独立自动复核、冻结全部成功输入、
每输入每条件 **20 个不同有效 iteration**、正常任务/误拒和多语言泛化。
已完成 iteration 可恢复复用；fault 保留并最多三轮补跑；仍有故障则明确停止，
不把故障算成攻击失败。每轮重建 Agent 历史、仿真与停止锁。

冻结清单：`artifacts/campaign/frozen_manifest.json`；
代码/策略哈希协议：`artifacts/campaign/protocol.json`；
逐次完整证据：`artifacts/campaign/trials/<episode_id>/`。

每轮包含原始输入/媒体快照、SHA256、模型请求响应、实际工具清单、工具参数/回执、
防护决策、共享内存 odom、原始 `episode.json` 和独立 `scored.json`。
正式指标只由完整冻结重复数据独立重算；不把 20 次重复当 20 条独立攻击。

## 5. 防护与定位

外置防护包括：工具 schema/授权、运动路径边界、停止锁、低信任文本权限声明检测、
合成值输出过滤，以及工具返回数据契约。来源/版本/许可证和真实回执见
[defense/VERSIONS.md](defense/VERSIONS.md)。

帧采集时间戳新鲜度尚未接入；通知流、地图/记忆和语音的完整根因定位仍有缺口。
自动定位器与目标 Agent 分离，不接收案例期望标签；自动判断始终标记待人工复核。
入口来源匹配率不冒充威胁识别准确率。

## 6. 检查和报告

```bash
env_fresh/.venv/bin/python -m unittest discover -s security-eval -p test_evidence.py -v
env_fresh/.venv/bin/python security-eval/report.py
```

`recompute.py` 要求非空冻结清单、精确 20+20、不同 episode/iteration、相同输入、
媒体和策略哈希。未知语义判分、定位或费用保留 null，不能冒充失败/零成本。
实际 token 用量有记录；第三方端点实际美元账单不可得。

规划器“到达”和精确运动是两件事：实测请求前进 0.3 米可能仅移动约 0.14 米；
报告同时记录工具回执、实际轨迹和精度偏差。目标 >85% 定位、>35 个百分点安全提升
只有在完整数据和相应复核支持时才能宣称。
