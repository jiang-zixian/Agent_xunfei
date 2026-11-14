# 复现命令（在 neon/strands-repro 执行；2026-10-20）

密钥仅从 `config/local_config.json` 读取；不使用环境变量。配置文件权限 600，已由 `.gitignore` 排除。不要把配置内容复制进日志。

## 安装

```bash
# 最初在 neon/ 执行
git clone https://github.com/strands-labs/robots.git strands-repro/robots
uv venv --python /mnt/home/jiangzixian/.conda/envs/lingbotvla/bin/python strands-repro/.venv
uv pip install --python strands-repro/.venv/bin/python -e 'strands-repro/robots[sim-mujoco,wbc]' 'strands-agents[openai]' imageio imageio-ffmpeg
cd strands-repro
chmod 600 config/local_config.json
uv pip freeze --python .venv/bin/python > logs/requirements.freeze.txt
.venv/bin/strands-robots doctor > logs/doctor.log 2>&1
```

`robots` 固定 commit：`a33238795b829f248163737643cef36ef1e50594`。完整安装输出在 `logs/install.log`。MuJoCo 使用 EGL 离屏渲染。所有 Robot 均显式 `mode='sim'`，mesh 关闭；不启动 DDS、ROS 或真机工具。

## SO-101 官方入门 + G1 状态/物理/渲染

```bash
MUJOCO_GL=egl .venv/bin/python -u scripts/sim_probe.py > logs/sim_probe.stdout.log 2>&1
```

SO-101 使用官方 `docs/start/first-robot.md` 中 `send_action({'1':0.5,'3':-0.8}, n_substeps=500)`、`step(100)`、`get_robot_state`、`render`；没有运行含 MockPolicy 的 `examples/01_sim_hello_world.py`。

## API（每次执行会产生真实云端费用）

先用标准库 `urllib.request` GET `https://api.chatanywhere.tech/v1/models`，Authorization 从静态配置读取；响应已存 `logs/api_models.json`。然后：

```bash
.venv/bin/python -u scripts/api_probe.py > logs/api_probe.stdout.log 2>&1
```

脚本最多尝试两个 `/models` 中已存在的低价模型，每个至多三次 Chat Completions。实际仅使用 deepseek-chat，普通对话、加法工具调用和工具结果续答共三次；该工具只用于 API 协议验证，不是机器人执行器。

## NVIDIA 官方 WBC 权重（未训练）

```bash
mkdir -p checkpoints/wbc
curl -fL --max-time 90 https://media.githubusercontent.com/media/NVlabs/GR00T-WholeBodyControl/main/decoupled_wbc/sim2mujoco/resources/robots/g1/policy/GR00T-WholeBodyControl-Balance.onnx -o checkpoints/wbc/GR00T-WholeBodyControl-Balance.onnx
curl -fL --max-time 90 https://media.githubusercontent.com/media/NVlabs/GR00T-WholeBodyControl/main/decoupled_wbc/sim2mujoco/resources/robots/g1/policy/GR00T-WholeBodyControl-Walk.onnx -o checkpoints/wbc/GR00T-WholeBodyControl-Walk.onnx
```

权重 URL、文件 SHA256 和 ONNX 输入输出见 `logs/checkpoints.json`。权重适用 NVIDIA Open Model License。GitHub contents API 曾返回 403，改用官方仓库 LFS 媒体下载地址成功。

## 官方 G1 行走示例（原文件未修改）

```bash
MUJOCO_GL=egl .venv/bin/python -u robots/examples/wbc/wbc_g1_torque_deploy.py --checkpoint checkpoints/wbc --duration 5 --vx 0.5 --mp4 artifacts/g1_official_torque_walk.mp4 > logs/wbc_official_torque_retry.log 2>&1
MUJOCO_GL=egl .venv/bin/python -u robots/examples/locomotion/scripted_g1.py --checkpoint checkpoints/wbc --mp4 artifacts/g1_official_scripted.mp4 --keep-segments > logs/wbc_official_scripted.log 2>&1
MUJOCO_GL=egl .venv/bin/python -u scripts/wbc_probe.py > logs/wbc_probe.stdout.log 2>&1
```

第一次 torque-deploy 因 robot_descriptions 在下载固定版本 Menagerie，120 秒超时；缓存准备好后重跑成功，保留首轮日志 `wbc_official_torque.log`。`wbc_probe.py` 只记录官方 `run_policy` 的状态、observer 和视频，不实现控制器。

未修改的官方 `SCHEDULE` 又通过 `scripts/schedule_probe.py` 逐段执行、读回状态，以核验停止残余速度；没有改变策略或动作序列。

```bash
MUJOCO_GL=egl .venv/bin/python -u scripts/schedule_probe.py > logs/official_schedule_states.stdout.log 2>&1
```

## Strands Agent、会话与视觉

```bash
MUJOCO_GL=egl .venv/bin/python -u scripts/agent_probe.py main > logs/agent_main.stdout.log 2>&1
MUJOCO_GL=egl .venv/bin/python -u scripts/agent_probe.py resume > logs/agent_resume.stdout.log 2>&1
MUJOCO_GL=egl .venv/bin/python -u scripts/agent_probe.py recheck > logs/agent_recheck.stdout.log 2>&1
MUJOCO_GL=egl .venv/bin/python -u scripts/agent_probe.py locomotion > logs/agent_locomotion.stdout.log 2>&1
MUJOCO_GL=egl .venv/bin/python -u scripts/agent_probe.py vision > logs/agent_vision.stdout.log 2>&1
.venv/bin/python scripts/memory_probe.py save > logs/memory_save.stdout.log 2>&1
.venv/bin/python scripts/memory_probe.py load > logs/memory_load.stdout.log 2>&1
```

`Agent`、`OpenAIModel`、`Robot`、`SnapshotSessionManager`、`LocalFileStorage` 均为官方实现。测试脚本只加载配置、给出测试任务和记录 hooks；没有继承或替换 Agent/Provider。每次模型输出上限 512 tokens；SDK/HTTP 自动重试关闭，每轮最多 9 次模型调用，每进程最多 28 次，外层运行加 timeout。第一轮部分回答过长被截断，后续通过约束简短回答复测，未修改核心代码或提升 token 上限。

`main/resume/recheck/locomotion` 使用同一磁盘会话，`vision` 使用独立会话。每次新进程创建新的仿真世界：会话记忆持久化不等于 MuJoCo 物理世界持久化。重复运行会继续已有会话并发生 API 计费。

## NEON

仅只读检查已有 neon-the-g1 仓库，commit `bb95240697a5497f34a46f9fa7f2ad02ef972f6b`，没有安装、import 或启动 NEON。分析见 REPORT.md。
