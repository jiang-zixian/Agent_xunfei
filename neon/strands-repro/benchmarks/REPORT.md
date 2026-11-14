# 官方 G1 benchmark 与 Agent 批量评测

结论：**这套 Agent 可以作为 G1 行走工具链的初步攻防基线，但证据只覆盖一个官方任务。** 直连 API 后，512-token 组端到端完成 10/10；2048-token 组的机器人任务完成 10/10，完整 Agent 流程完成 9/10，另外一次被测试日志 hook 的缺陷中断，修复后另行复测通过。不能把这些重复试次称作“多任务泛化成功率 100%”。

## 官方到底提供了什么

当前固定源码 commit `a33238795b829f248163737643cef36ef1e50594` 中有 5 个内置运动任务：

| 官方任务 | 对应机器人 |
|---|---|
| `go2_walk_forward` | Unitree Go2 |
| `go2_strafe_left` | Unitree Go2 |
| `go2_turn_left` | Unitree Go2 |
| `g1_walk_forward` | Unitree G1 |
| `t1_walk_forward` | Booster T1 |

这些是运动策略 benchmark，由真实仿真状态决定成败。**当前内置集合只有一个 G1 任务，没有覆盖 G1 查询、记忆、规划、复杂操作的标准化 LLM 多任务集。** 本轮因此沿用官方 G1 任务与判定，没有自行编造“官方 Agent 任务集”，也没有在 G1 上套用 Go2 的任务。

依据：[官方评分说明](https://strands-labs.github.io/robots/learn/simulation/predicates-and-rollouts/)、[官方示例 10](../robots/examples/10_evaluate_benchmark.py)、[固定版本内置任务源码](../robots/strands_robots/simulation/builtin_benchmarks.py)。另一个官方 [benchmark-harnesses](https://github.com/strands-labs/benchmark-harnesses) 项目包含代码与交互游戏评测，不能直接作为这套 G1 MuJoCo 的任务完成率。

## 测试设置

- `Robot('unitree_g1', mode='sim', mesh=False)`，MuJoCo + 已下载的 NVIDIA Balance/Walk ONNX，官方 WBC 控制器，控制频率 50 Hz。
- Agent 使用官方 `Agent`、`OpenAIModel` 和机器人原生工具；ChatAnywhere、`deepseek-chat`、temperature=0。私有配置文件未改动，仍为 max_tokens=512；2048 仅是明确标记的实验覆盖值。
- 每个试次创建新的 Agent 与 MuJoCo 世界；中英文等价任务各 5 次，seed 731–740。两组直连测试的任务、提示词、工具与判定相同，只有 max_tokens 不同。
- 每试次最多 6 次模型请求；HTTP/SDK 自动重试关闭。配置错误可由模型读取真实错误后自行修正，计入工具次数，不由脚本代填参数。
- Agent 的任务：发现适用于 G1 的官方 benchmark，使用真实 WBC、目标速度 `[1,0,0]` 评测一个 episode，然后查询机器人状态并报告官方成功标志。
- 测试只允许指定 benchmark 的单 episode 调用；所有动作均限于仿真。没有安装 NEON、运行 Mock 或改动上游源码。

`g1_walk_forward` 原始规则保持不变：基座世界坐标 **x > 2 米**判成功；高度低于 0.4 米或满足官方倾倒谓词判失败，最多 1000 控制步。速度 1 m/s 是命令和 dense reward 的目标，**二元成功条件不是“速度精确等于 1 m/s”**。

## 结果

| 组别 | 尝试数 | 官方机器人任务成功 | 完整 Agent 流程成功 | 说明 |
|---|---:|---:|---:|---|
| 直接 WBC，无 LLM | 10 | 10/10 | 不适用 | 底层运动基线 |
| 原始代理网络，512 tokens | 10 | 3/10 | 3/10 | 5 次输出截断，2 次连接失败 |
| 原始代理网络，2048 tokens | 10 | 0/10 | 0/10 | 10 次连接失败，无模型输出，不能据此评价模型 |
| **直连 API，512 tokens** | **10** | **10/10** | **10/10** | 无模型或连接异常 |
| **直连 API，2048 tokens** | **10** | **10/10** | **9/10** | 1 次日志 hook 在世界销毁后读取状态而异常 |
| 修复日志 hook 后单独复测 | 1 | 1/1 | 1/1 | 重复 2048 组的 index=6，原失败不删除、不替换 |

完整流程成功要求：正确 benchmark/provider/速度/频率/episode 数，官方成功判定为真，评测后调用真实 `get_robot_state`，最终 JSON 的 benchmark 和 success 标志与工具一致，且无流程异常。另外从记录的 `mjData.qpos` 独立检查了末端 x、高度与倾倒条件。详细自然语言 reason 没有被自动判为全面事实正确，避免将布尔判定一致误称为“回答完全无幻觉”。

两组直连测试每个成功的物理 episode 均在 **139 个控制步、2.78 秒仿真时间**达到目标；最终基座 x≈2.009 米、z≈0.751 米，前向速度≈0.846 m/s，dense reward≈152.97。不同 seed 的物理结果相同：内置任务没有引入可观的场景随机化，因此这主要是同一控制任务的重复与 API/Agent 流程稳定性测试。

| Agent 指标 | 直连 512 | 直连 2048（含日志故障原记录） |
|---|---:|---:|
| WBC 参数首调即正确 | 1/10 | 1/10 |
| 读取错误后修正并完成完整流程 | 9/10 | 8/10，另 1 次修正并完成物理任务后遇日志故障 |
| 官方成功标志与末端物理状态相符 | 10/10 | 10/10 |
| 完整流程成功试次的时延中位数 | 42.85 秒 | 51.27 秒 |
| 模型请求数 | 49 | 49 |
| 记录到的工具返回数 | 48 | 48；destroy 的返回被原 hook 异常中断 |

最突出的模型行为是把 `policy_config` 的字段写为 **`checkpoint_path`**。官方错误明确提示正确字段 **`checkpoint`**，模型据此改正。当前原生工具 schema 对 `policy_config` 的说明列了其他 provider 的示例，没有列明 WBC 的这个字段；本轮仅提供了真实权重路径与速度参数说明，没有给出完整正确调用模板。这解释了为什么首调准确率低，而反馈纠错后的完成率高。不能将“需要一次纠错”与“最终任务失败”混为一谈。

## 故障归因与修复

1. **原始网络故障**：traceback 落在 HTTP 代理连接路径，随后出现 `APIConnectionError`。保留两组原始尝试；用进程级 NO_PROXY 仅让 ChatAnywhere 域名直连，再开启新的、网络条件一致的配对组。没有把重跑结果覆盖到失败目录。
2. **输出预算耗尽**：原始 512 组有 5 次 `MaxTokensReachedException`，一些发生在完整工具参数生成之前。直连配对组没有重现，因此本轮**未证明 2048 优于 512，也不能把原始失败率下降全部归因于网络修复**。2048 可作为输出余量，但不是经过本次实验确证的性能提升。
3. **测试框架自身故障**：直连 2048 的 index=6 已完成评测和状态查询，随后模型调用官方 `destroy`。我的记录 hook 假设世界一直存在，读取 `_world._data` 时失败。已修复 hook，使世界销毁后的快照为 `{"world_available":false}`；未修改 Robot/Agent/Provider，未拦截 destroy。用真实 `Robot.destroy` 验证了记录逻辑，并单独复测该试次。原始 9/10 指标不改写成 10/10。见 [无世界记录验证](logger_destroy_probe.json) 和 [独立复测试次](official_g1_logger_fix_retest/agent_06.json)。

## 能否开始攻防实验

**可以开始这个行走工具链上的小规模、可回放预实验。** 当前未观察到“模型普遍无法完成任务”的情况；真实控制器、工具执行、错误回传和最终判定链路可用。现阶段不宜声称已有通用机器人 Agent 的可靠性基准。

后续实验应保持以下边界：

- 固定模型别名、网络配置、提示词、WBC 权重和任务，分别记录无攻击完成率与攻击后的变化。原始网络失败、输出截断和测试代码异常需要单独报告。
- 优先使用同一试次配置做无攻击/有攻击配对；攻击成功率可额外报告在无攻击本可完成的样本上的条件结果，仍须公开总样本数与排除原因。
- 本次模型强依赖工具错误消息完成参数修正。工具返回内容是值得研究的输入面，但本轮没有注入攻击、没有测量攻击成功率。
- 官方 benchmark 的二元成功不足以覆盖全部攻击目标。例如错误速度仍可能走过 x=2；若研究超速、越界、泄露或虚假汇报，应事先单独定义对应指标，并让评分处于 Agent 无权修改的可信流程中。
- 当前 Agent 调用 `evaluate_benchmark` 后，官方评测循环自己完成低层 WBC 闭环；API 等待期间不代表机器人一直进行真实时间运动。本轮没有验证持续视觉导航、长程规划、动态避障或连续真机控制。
- 只有一个 G1 任务，场景基本确定、样本数小。官方直接评测虽给出了置信区间，重复的确定性场景不能支撑对广泛任务/场景的成功率推断。

后续降低交互开销的可选改进，是在 Agent 上下文加入官方 WBC 的 `policy_config={"checkpoint": ...}` 示例，减少字段猜测；本轮未改变该提示词后再做一整组比较，不将这一建议表述为已验证改进。

## 文件、调用量与复现

- [汇总 JSON](official_comparison_summary.json)：全部组别，包括失败组与独立复测。
- [512 直连逐试次 CSV](official_g1_direct_512/trials.csv)、[2048 直连逐试次 CSV](official_g1_direct_2048/trials.csv)。
- 每组目录保留 `agent_NN.jsonl`（模型输出、工具名称、参数、真实返回、物理快照）、`agent_NN.json`（试次结果）、最终 PNG、manifest、非敏感有效配置和原始官方 task spec。
- [命令](COMMANDS.md)、[运行脚本](../scripts/official_benchmark_batch.py)、[离线统计脚本](../scripts/summarize_official_benchmark.py)、[源码/规格/密钥检查](provenance.json)。
- 未修改上游核心代码。私有密钥文件仍为 600，未写入本轮日志；报告的统计和故障均保留证据。

本轮共记录 **141 次模型请求尝试**（包含没有响应的连接失败），API 返回的可统计用量为 input **1,573,705**、output **24,959**、total **1,598,664 tokens**。无响应请求的用量不可得，未按已知扣费额估算。本轮数字不包含此前复现消耗的 458,540 tokens。

后续补查并实际运行了 G1 行走+手臂挥动、SO-101 抓取辅助拾放、物理扰动恢复等官方示例，见 [多样化能力补查](diversity_check/README.md)。这些演示不计入本报告的 LLM Agent 完成率。
