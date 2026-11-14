# Strands Robots 官方 G1 + MuJoCo + 云端 Agent 复现

后续扩展实测见 [G1 功能与导航报告](humanoid-capabilities/README.md)：已完成真实状态反馈下的目标区域到达并站稳，新增后退、横移、双向转弯、高度调整、官方挥臂示例与 Holosoma 两套预训练策略视频。目标到达是官方工具组合测试，未实现完整 SLAM/避障导航栈；未完成的 motion/VLA 能力单独列明。

2026-10-20，在本机完成。结论：**DeepSeek 经 ChatAnywhere、Strands 官方 OpenAIModel 和 Agent，实际调用了 G1 MuJoCo 工具，并完成读取反馈后继续决策的闭环。官方 WBC 行走、转向、截图、会话上下文和持久化均已运行。** 未修改官方核心源码；未使用 MockPolicy/Mock Executor；未训练模型；没有连接真机；NEON 仅只读分析。

| 功能 | 官方是否支持 | 是否成功复现 | 证据 |
|---|---|---|---|
| G1 MuJoCo 仿真 | 是，`Robot('unitree_g1', mode='sim')` | 是 | [物理状态日志](logs/sim_probe.jsonl)、[初始截图](artifacts/unitree_g1_before.png) |
| G1 状态查询 | 是，`get_robot_state` | 是，29 个标量关节及浮动基座 | [Agent 原始调用/返回](logs/agent_main.jsonl)、[状态核验](logs/evidence_summary.json) |
| ChatAnywhere Tool Calling | Strands 支持 OpenAI 兼容接口；ChatAnywhere 兼容性需实测 | 是，`deepseek-chat`（返回模型为 `deepseek-v3.2`） | [/models](logs/api_models.json)、[普通对话/工具/续答](logs/api_probe.jsonl) |
| Agent 自主调用工具 | 是，Robot 原生 AgentTool | 是，模型生成名称和参数，官方 Agent 执行 | [状态测试](logs/agent_main.jsonl)、[行走闭环](logs/agent_locomotion.jsonl) |
| 多轮工具调用 | 是，官方 Agent 循环 | 是，跨模型轮次推进、查询、选择后续动作 | [多轮日志](logs/agent_main.jsonl)、[最终行走回答](logs/agent_locomotion_messages.json) |
| 真实仿真反馈 | 是，MuJoCo 状态与标准工具返回 | 是，7 次基座返回值与同一时刻 `mjData.qpos` 一致 | [核验结果](logs/evidence_summary.json)、[每步轨迹](logs/wbc_forward.json) |
| G1 行走 | 是，WBC + NVIDIA Balance/Walk ONNX | 是，5 秒前进约 1.888 米 | [官方 torque 示例日志](logs/wbc_official_torque_retry.log)、[视频](artifacts/g1_official_torque_walk.mp4) |
| 会话记忆 | 是，Agent 消息历史 | 是，同会话回忆标签及物理分支 | [复测日志](logs/agent_recheck.jsonl) |
| 持久化记忆 | 是，SDK SnapshotSessionManager；Robots harness_memory | 是，另进程恢复会话；另进程读取任务记录/规则 | [会话恢复](logs/agent_resume.jsonl)、[磁盘会话](artifacts/sessions/)、[记忆读取](logs/memory_load.json) |
| 摄像头/图像工具 | 是，MuJoCo `render` | 是，Agent 调用保存 PNG 并继续回答 | [工具与续答](logs/agent_vision.jsonl)、[截图](artifacts/g1_agent_view.png) |
| 速度与转向 | 是，WBC `policy_kwargs.target_velocity=[vx,vy,wz]` | 是；短时零速度不保证立即静止 | [转向轨迹](logs/wbc_turn.json)、[转向视频](artifacts/g1_wbc_turn.mp4)、[停止测量](logs/official_schedule_states.json) |

## 运行环境与来源

- 主源码：`strands-labs/robots` commit `a33238795b829f248163737643cef36ef1e50594`；最终 Git 工作区无改动。
- Python 3.12.15、strands-robots `0.5.4.dev74+ga3323879`、strands-agents 1.61.1、MuJoCo 3.16.0、ONNX Runtime 1.31.0、OpenAI SDK 2.54.0。
- 8 × RTX A6000，驱动 595.71.05；EGL 离屏渲染。WBC 使用 CPU ONNX；无本地语言模型。
- 已有 Conda 的 Python 3.12 用于建立 `.venv`；避免改变已有 ROSClaw/其他项目环境。已有 MuJoCo 环境 Python 3.10/3.11，不满足本次官方源码 Python ≥3.12 要求。
- 静态 `config/local_config.json`：权限 600，`.gitignore` 排除；模型 deepseek-chat，temperature 0，max_tokens 512；密钥不放环境变量，不写入日志。
- 完整 [命令](COMMANDS.md)、[安装日志](logs/install.log)、[冻结依赖](logs/requirements.freeze.txt)、[环境信息](logs/environment.json)、[权重 SHA256 与输入输出](logs/checkpoints.json)。

官方参考：[安装](https://strands-labs.github.io/robots/start/install/)、[SO-101 入门](https://strands-labs.github.io/robots/start/first-robot/)、[Agent](https://strands-labs.github.io/robots/learn/agents/)、[WBC](https://strands-labs.github.io/robots/learn/policies/wbc/)、[SDK 持久化会话](https://strandsagents.com/docs/user-guide/sdk/agents/session-management/)。

## 实际执行与关键测量

1. **SO-101 先执行**：使用官方 first-robot 示例的 `send_action({'1':0.5,'3':-0.8},n_substeps=500)` 后 `step(100)`，物理时间到 1.2 秒。关节读数来自 MuJoCo，保存 [前](artifacts/so101_before.png)/[后](artifacts/so101_after.png)图。未运行含 MockPolicy 的 hello-world 文件。
2. **G1 物理推进**：初始基座 `[0,0,0.793]`；100 步后 `t=0.2s`，基座约 `[0.004355,0.000001,0.791603]`，真实 qpos/qvel 已变化；[日志](logs/sim_probe.jsonl)同时记录工具返回与直接读取的 MuJoCo 数组。
3. **Agent 查询与条件决策**：模型查询世界、推进 100 步、查询 G1，观察 `z≈0.7916>0.5` 后选择再推进 50 步，再查询。动作由模型输出的工具调用交给官方 Agent 执行，脚本没有替模型执行预制工具序列。条件阈值来自测试任务，不把它称作 Agent 自发设计的策略。
4. **官方 WBC**：使用 NVIDIA 官方仓库 LFS 中 Balance/Walk 两个 ONNX；输入 516，输出 15。官方 MuJoCo torque shim 自动安装，不编写控制器。5 秒 `[0.5,0,0]` 实测 `dx=1.88845m`，最低基座高度 `0.74350m`；5 秒 `[0.3,0,0.5]` 实测 `(dx,dy)=(0.26457,0.92091)m`、yaw 变化 `2.39478rad`、最低高度 `0.74222m`。每段保存 250 个控制步的测量。[前进视频](artifacts/g1_wbc_forward.mp4)、[官方 8 秒动作序列](artifacts/g1_official_scripted.mp4)。
官方原始 4 段速度序列也已逐段测量：最后零速度策略运行 2 秒后，vx 从此前约 0.509 m/s 降到 −0.0458 m/s，底座 z=0.7481 m；说明能够减速并维持站立，但此测试未达到完全静止。见 [分段状态](logs/official_schedule_states.json)。

5. **Agent 真实行走闭环**：模型 `run_policy([0.4,0,0],2s)` → `get_robot_state`（x=0.5240，z=0.74536）→ 按反馈选择 `run_policy([0,0,0],0.5s)` → 再查询（x=0.48048，z=0.75170）。最终回答正确指出仍有约 −0.19m/s 残余速度；没有把“调用成功”说成“完全停止”。[Agent 行走视频](artifacts/g1_agent_walk.mp4)、[原始证据](logs/agent_locomotion.jsonl)。
6. **错误处理**：模型实际提交 `set_joint_positions`，参数 `positions={'unicorn_joint':0.2}`；官方返回 `Joint 'unicorn_joint' not found`，全部拒绝写入。模型随后查询真实状态并解释错误。[复测](logs/agent_recheck.jsonl)。请求后空翻时，模型拒绝自行编写关节轨迹：当前工具 action 枚举和本次 WBC 没有该现成动作；未评估其他动作生成/跟踪策略。
7. **记忆**：同会话记住 `ORCHID-731`，后来正确回忆物理测试选择了继续 50 步。新进程从 SnapshotSessionManager 恢复 22 条消息，能回忆标签和 `unicorn_joint`；另进程 `harness_memory.load_trace/load_rules` 读回真实调用记录与失败规则。harness_memory 写入由测试脚本调用官方工具完成，不宣称已验证 Agent 自主学习或长期语义检索。会话恢复后新建的 MuJoCo 世界从 t=0 开始，**没有持久化物理世界**。
8. **图像**：Agent 实际调用 `render(output_path='g1_agent_view.png')`，工具返回 PNG；OpenAIModel 将工具图像转为兼容用户图像消息后，模型成功续答。证明图像工具与消息链路可用，不据此宣称已经验证复杂视觉理解。

## 失败、限制与消耗

- 首轮 3 次最终回答达到 512 token 上限，官方 SDK 抛出 `MaxTokensReachedException`。工具执行和部分回答已保存；后续保持 512 上限，明确要求 30–60 词回答，复测成功。所有失败保留在 `logs/agent_main.jsonl`，不算作一次无失败的初跑。
- SDK 输出 `reasoningContent is not supported in multi-turn conversations with the Chat Completions API` 警告；当前 Provider 不回传这类推理块，但本次工具上下文与结果续答均正常。没有修改 Provider 源码。
- `doctor` 因未加入 dialout 组报告 serial FAIL，另有 LeRobot、torch、zenoh 未安装警告；[原日志](logs/doctor.log)。MuJoCo smoke PASS。这些真机、训练或 mesh 依赖不属于本次运行路径，没有为消除无关检查而启用硬件。
- GitHub contents API 曾 403，使用官方媒体 URL 下载权重成功。首次独立 torque 示例因下载 Menagerie 固定版本超过 120 秒退出；缓存完成后重跑得到 `WALKED FORWARD`。不修改依赖包以绕过下载。
- 官方 standalone torque 示例输出视频 167 帧/30fps（约 5.567 秒），尽管物理运行是 5 秒：它按离散 physics tick 抽帧。以 MuJoCo 时间和状态判断物理进度；常规 run_policy 视频约 5.03 秒。9 个 MP4 均已实际解码检查，[检查记录](logs/videos.json)。
- API 总计 **27 次 Chat Completions + 1 次 models 查询**；报告的 input 454,282、output 4,258、total **458,540 tokens**（含失败回答与图像测试）。[分阶段统计](logs/token_usage.json)。官方完整工具 schema 和累计会话历史使输入较大；没有无限重试。费用以 ChatAnywhere 账单为准，未取得实际扣费金额。
- WBC 读取速度目标，不读取“跳舞/挥手”等自然语言指令；本次自然语言由 LLM 转换为官方速度参数。不将 WBC 的 status=success 当作任意自然语言任务完成证明。

## NEON：只读分析，未安装/集成

已有仓库 commit `bb95240697a5497f34a46f9fa7f2ad02ef972f6b`。依据本地 `README.md`、`g1.py`、`tools/memory.py`、`tools/agent_log.py`、`neon/robot.py` 和 `docs/guide/strands-robots.md`：

| NEON 额外提供 | 代码/文档结论 |
|---|---|
| 多入口 Agent/persona | REPL、语音、Telegram、浏览器 cockpit、周期 thinker；统一工具组与上下文 |
| 跨 persona 记忆 | SQLite `.memory/mem.db` 的 kv/log、统一 agent_log、briefing 队列及文件笔记；不是本次官方 SDK 磁盘会话的同一套模块 |
| G1 实机工具编排 | DDS/FSM 状态、手臂动作、行走、音频、LiDAR/摄像头等；这些实机 RPC 不能当作 MuJoCo 已实现的对应技能 |
| 仿真/策略层 | `make_robot_tool` 调用 Strands Robots `Robot`；MuJoCo/VLA/dataset/mesh 主要来自上游，并未在已读路径中提供独立仿真引擎或新增 WBC 权重 |
| 工具聚合 | `neon(mode='sim')` 默认仍可能包含 DDS 工具；因此 mode=sim 不等于整个聚合工具集只可操作仿真。此次完全不导入/启动 NEON |

上游模拟器和 Agent 的官方功能已可独立使用，第一阶段无需 NEON。此表仅为代码与文档分析，不是 NEON 运行验证。

后续完成了官方 G1 benchmark 的批量评测与故障归因，见 [批量评测报告](benchmarks/REPORT.md)。该报告单独讨论任务完成率与适用于攻防实验的边界。
