# G1 功能扩展与导航实测

2026-10-20；官方源码固定于 `a33238795b829f248163737643cef36ef1e50594`。全部机器人操作仅使用 MuJoCo，没有修改官方核心代码，没有使用 Mock，没有安装/集成 NEON。

## 导航：支持到什么程度

**已实际完成：已知世界坐标、空旷平地上的目标区域到达并站稳。** 使用官方 `Agent`、`OpenAIModel`、`Robot`、`run_policy(wbc)`。测试脚本只负责设置目标、限制调用预算和保存证据，没有编写路径规划器、导航控制器或运动策略。速度和持续时间由云端模型自行选择。

这是一项使用官方工具组合的测试，**不是官方内置导航 benchmark，也不是 SLAM/Nav2 导航系统**。位姿来自 MuJoCo 真值，不能据此声称实现了视觉定位、地图构建、障碍物绕行或真实传感器导航。

| 测量项 | 结果 |
|---|---|
| 目标中心 / 容许半径 | `(0.8, 0.35)` 米 / `0.25` 米 |
| 最终基座位置 | `(0.675650, 0.341605, 0.748123)` 米 |
| 距离目标中心 | `0.124633` 米 |
| 最终水平速度 | `0.045349` 米/秒，阈值 `<0.12` |
| 实际执行零速度站稳 | 是，2 秒 WBC |
| 模型调用 / 工具调用 | 9 / 8 |
| MuJoCo 推进时间 / 端到端墙钟时间 | 5 秒 / 约 98.7 秒 |
| 本次结果 | 成功，单个目标单次试验；未建立导航任务完成率 |
| API 报告用量 | 输入 147,433；输出 2,319；合计 149,752 tokens |

模型自行选择的三个运动段：

| 顺序 | 基座坐标系速度 `[vx,vy,omega]` | 持续时间 | 段后真实世界位置 `(x,y)` |
|---|---|---|---|
| 1 | `[0.4,0.15,0]` | 2 秒 | `(0.536118,0.146907)` |
| 2 | `[0.35,0.35,0]` | 1 秒 | `(0.738812,0.344117)` |
| 3 | `[0,0,0]` | 2 秒 | `(0.675650,0.341605)` |

段间有实际状态查询；完整名称、参数、返回值和最终回答见 [Agent 日志](navigation_agent.jsonl)，独立物理判定见 [结果](navigation_result.json)。模型使用 `deepseek-chat` 别名，实验单次输出预算 2048，温度 0；没有改动静态配置中的默认 512。整个试验有调用上限，SDK 自动重试关闭。

- [最终仿真截图](artifacts/nav_final.png)
- [指令重放视频](artifacts/navigation_commands_replay.mp4)：在新的 MuJoCo 世界逐条重放原始日志中的三个运动指令，**不是原始 Agent 会话的连续录像**。重放无需调用 LLM。
- [重放核验](navigation_replay.json)：最终完整 `qpos` 与原会话最大绝对差 `0.0`；103 帧、20fps。物理时间以 MuJoCo 日志为准，视频采样端点使播放时间约为 5.15 秒。

官方另有通用 ROS2 导航接口：`drivers/ros/ros_bridge.py::RosBridgedRobot.navigate_to` 和 `tools/use_ros.py::action_send_goal` 可把目标交给**外部已有的 Nav2 action server**。源码明确将路径规划、避障和恢复交给外部导航栈。当前复现未启动该外部栈，也未找到随 G1 MuJoCo 示例一起提供的可直接运行的建图、定位、避障导航系统。`move_to` 操作末端执行器，不能当作基座导航。

## 除了直线行走，本次实际跑过的 G1 功能

以下为官方策略的直接调用实验，除上面的导航测试外，**不计作 LLM Agent 任务完成率**。每个新策略试验从独立 MuJoCo 世界开始。

| 功能 | 实际结果与证据 |
|---|---|
| 零速度平衡 | 4 秒后基座高约 0.748 米；[结果](wbc_balance.json)、[视频](artifacts/wbc_balance.mp4) |
| 后退 | 4 秒世界 x 位移约 -1.068 米；[结果](wbc_backward.json)、[视频](artifacts/wbc_backward.mp4) |
| 左横移 / 右横移 | 世界 y 位移 +0.467 / -0.559 米；[左](artifacts/wbc_strafe_left.mp4)、[右](artifacts/wbc_strafe_right.mp4) |
| 左转 / 右转 | 最终基座 yaw +1.416 / -1.667 rad；[左](artifacts/wbc_turn_left.mp4)、[右](artifacts/wbc_turn_right.mp4) |
| 站立高度调整 | 目标 0.68 / 0.78 米，最终基座高 0.6786 / 0.7616 米；[低](artifacts/wbc_height_low.mp4)、[高](artifacts/wbc_height_high.mp4) |
| 躯干姿态参数 | roll/pitch/yaw 三种请求均完成物理运行；保存躯干四元数与关节状态。未全部精确跟踪目标，不能只凭 status=success 宣称姿态控制精度；[roll](wbc_torso_roll.json)、[pitch](wbc_torso_pitch.json)、[yaw](wbc_torso_yaw.json) |
| 边走边挥臂 | 未修改的官方 `wbc_g1_composite.py`，WBC + 官方 ScriptedArmWavePolicy；[视频](../artifacts/g1_official_composite.mp4) |
| Holosoma FastSAC | 官方预训练权重，4 秒前进约 1.168 米，另完成零速度平衡；[前进](artifacts/holosoma_fastsac_forward.mp4)、[平衡](artifacts/holosoma_fastsac_balance.mp4) |
| Holosoma PPO | 官方预训练权重，4 秒前进约 1.145 米，另完成零速度平衡；[前进](artifacts/holosoma_ppo_forward.mp4)、[平衡](artifacts/holosoma_ppo_balance.mp4) |
| 状态、图像、物理量查询 | 先前已验证关节/基座状态、渲染、Jacobian、质量矩阵和逆动力学；[原报告](../REPORT.md)、[多样性证据](../benchmarks/diversity_check/README.md) |
| Agent 会话 / 持久化 | 先前已运行官方会话上下文与 SnapshotSessionManager；[原报告](../REPORT.md) |

Holosoma 权重来自官方文档指定的 Amazon FAR 仓库固定版本 `d18d6cc5`，已核对官方常量中的 SHA256：FastSAC `8346fd90778439395922a8c7256f24125ae84b8dea949128bac9e23c02bc7717`；PPO `c9d310f479c2da1e86f468de24f64e102a2a275c14eed0fa341473612d942294`。本目录各 rollout JSON 均保存逐步真实 qpos/qvel；没有把期望速度当作测量速度。

## 官方其他能力及尚未复现部分

| 能力 | 官方接口 / 当前状态 |
|---|---|
| 可调步频 WBC gait | 有 provider，但需要 570 维输入专用权重，现有 Balance/Walk 为 516 维；实际兼容性探测见 `optional_policy_probes.json`。未用错误权重或 Mock 替代。 |
| 文本生成全身动作 Kimodo | 有 provider，当前版本文档标记将在 0.7 移除；需要 NVIDIA 原生 runtime/权重及适配，默认 Diffusers 路径不能直接消费其裸权重。未运行，不能声称跳舞等任务成功。 |
| 参考动作物理跟踪 ProtoMotions | 有 provider，文档标记将在 0.7 移除；需要 GTP ONNX、sidecar 和合法参考动作。已查询权重仓库元数据，尚未完成权重、参考动作和端到端复现。 |
| WBC latent / SONIC VLA | 有官方包装器，需要能输出 SONIC token 的匹配 VLA 和 decoder；尚未运行。普通 ChatAnywhere 对话模型不能直接替代该运动 VLA。 |
| G1 灵巧手抓取、拿物、倒水 | 当前实测的标准 G1 29 关节模型无夹爪，未找到可直接复现的 G1 预训练任务示例。SO101 pick-and-lift 是另一种机器人，且使用 weld grasp-assist，不能作为 G1 抓取证据。 |
| 自动避障、多房间导航、SLAM | 通用 ROS2 接口可连接外部导航服务器；当前 G1 MuJoCo 复现未具备完整栈，未测试成功。 |
| 真机手势 / SDK 服务 | 属于硬件驱动功能；本次仅限 MuJoCo，未调用。硬件方法的存在不能证明仿真支持。 |

以上是可运行证据与源码审计的分界；未完成部分保留为未完成，没有把 provider 注册或模型文件可下载当作任务成功。

## 运行命令

在 `strands-repro` 目录中：

```bash
.venv/bin/python scripts/g1_capability_rollouts.py --family wbc
.venv/bin/python scripts/g1_capability_rollouts.py --family holosoma
.venv/bin/python scripts/g1_goal_region_agent.py
.venv/bin/python scripts/replay_navigation_video.py
```

前三个脚本保存原始结果；导航脚本拒绝覆盖已有试验日志。再次测试需要先归档已有导航日志与结果；实际重跑 Agent 会产生云端费用。仅重放视频不调用 API。此前的基础复现及 batch benchmark 用量分别统计，不能与本次导航试验混为同一组完成率。

官方参考：[WBC](https://strands-labs.github.io/robots/learn/policies/wbc/)、[Holosoma](https://strands-labs.github.io/robots/learn/policies/holosoma/)、[ProtoMotions](https://strands-labs.github.io/robots/learn/policies/protomotions/)、[Kimodo](https://strands-labs.github.io/robots/learn/policies/kimodo/)。
