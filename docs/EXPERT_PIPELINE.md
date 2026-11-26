# 九场回放 → 行为克隆 → 冰川湖征服战 PPO

本流程控制真实游戏。训练目标已经更新为征服战（引擎 `conquest`）和冰川湖（Glacial Lake）。旧版普通陆战的 7 宏策略与新的逐队策略不能互换模型。

## 回放数据

在 `observe` 模式打开原生回放后，Lua 每 500ms 游戏时间记录一次双方单位状态，并记录 Move、Attack Unit 等指令事件。快速播放仍按游戏时间采集，不依赖屏幕录像。每份源文件与采集文件保存 SHA-256，原始 `.replay` 不改写。

~~~powershell
.\run.ps1 observe
.\run.ps1 replay-catalog inventory
# 在游戏重放界面选择并载入相应文件，再绑定当前会话。
.\run.ps1 replay-catalog bind --prefix '2026-09-27_21_18_28'
# 播放完成后归档。
.\run.ps1 replay-catalog finalize
~~~

部分录像到文件结尾时，引擎没有提供胜负。只有已经在 UI 看见回放结束弹窗时，才使用 `finalize --ui-ended-session <session>` 归档；胜负保留为空，不从文件名、血量或积分猜测。比赛结束、录像播完是不同事实。

动作标签是近似恢复：必须同时出现指令事件和单位新目标/新移动目的地。事件不提供发令单位，因此不能声称已经逐字节解析出原始鼠标指令。攻击中的 ordered_position 会跟随当前位置，该变化被排除。移动离散为朝敌方中心方向的相对 16 个角度 × 3 个距离（25/80/200 米），另有占点动作。难以表示的移动被丢弃。保留少量继续当前命令样本；每个标签保存来源帧、单位、阵营和量化误差。

## 模仿学习

~~~powershell
.\run.ps1 prepare-experts
.\run.ps1 clone-experts --output models/my-expert-model --epochs 600
~~~

输入仅取下令前的状态。共享网络给每个单位的候选动作评分，单位 ID 不输入网络；相对位置、血量、弹药、速度、兵种性质、附近双方中心与据点进入特征。网络是 96/64 隐藏单元的 MLP，使用交叉熵和 AdamW（学习率 0.0003），并做 90 度旋转增强。

按时间顺序的第 3、8 场整场留作验证，其余 7 场选训练轮数；相邻帧不会跨训练/验证集。选择验证交叉熵最好的轮数后，重新初始化并用全部 9 场训练同样轮数。发布的第二轮模型为 `models/expert-v2/expert-bc.pt`，最多 600 轮、12 轮未改善即早停，实际选择 131 轮。报告中的验证指标属于重训前的七场模型；九场重训后没有独立测试集。动作一致率不等于胜率。

数据共 4,719 条：验证 565 条、选轮数用训练 4,154 条。验证交叉熵为 3.1704，首选动作一致率 20.0%，前五候选一致率 51.15%。始终选择“继续当前命令”的简单基线已达 19.82%，所以首选动作指标几乎没有超过基线。不能把前五一致率宣传成实战胜率。

## 实战 PPO

先启用训练模式，再在游戏创建单人自定义战斗，模式征服战、地图冰川湖，停在部署界面。用 `record-scenario` 将 UI 核对结果与实时阵容保存在本机 `runtime/scenario-glacial-lake.json`。训练器每次重开检查游戏模式与阵容一致；地图名称由 UI 核验，当前接口不能独立读取地图键。

~~~powershell
.\run.ps1 enable-train
.\run.ps1 clear-stop
# 模式在战斗载入时生效，因此先启用，再进入该战斗。
.\run.ps1 record-scenario --confirm-map 'Glacial Lake' --difficulty normal --unit-size normal
.\run.ps1 evaluate-units --model models/expert-v2/expert-bc.pt --output runs/bc-evaluation --episodes 2
.\run.ps1 train-units --model models/expert-v2/expert-bc.pt --output runs/conquest-ppo --restart-first --seconds 3600
.\run.ps1 evaluate-units --model runs/conquest-ppo/final.pt --output runs/ppo-evaluation --restart-first --episodes 2
~~~

每 6 秒游戏时间决策，默认 6 倍游戏速度。各单位共享策略，价值网络汇总当前部队特征。64 步一批、最多 4 轮更新，学习率 0.0001，gamma=0.995，GAE lambda=0.95，clip=0.1，熵系数 0.005。采用逐单位 PPO 比率裁剪，每个战场时间步等权，避免残存单位数量改变样本权重。附加 0.05 × 专家交叉熵，减少遗忘；这一版系数固定。

奖励取真实引擎胜负（胜 +1、负 -1、平 0），加 `gamma*Phi(next)-Phi(previous)`，终局 Phi 为 0。Phi 为双方有效血量比例差 ×0.15，加据点控制差 ×0.35。血量没有按兵种价格加权。截断时对价值进行 bootstrap，并切断跨局 GAE。专家数据只做 BC 辅助项，不伪装成当前策略的 PPO rollout。

运行保存源模型哈希、参数、逐步指令、模型时间、每局结果和每次梯度更新。训练和冻结评估用不同目录。重复相同配兵和地图的少量自定义战斗，只能说明此场景行为，不能证明私人 PvP 比赛水平。

检查点保存策略和价值网络权重、来源及计数，没有保存优化器状态或未完成 rollout。加载检查点属于权重续训，不能声称逐步精确恢复原训练轨迹。新机器评估不需要专家数据；继续 PPO 需要另外转移处理后的 dataset.npz。回放、处理数据、runtime 与本机路径配置默认不提交 GitHub。

## 当前边界

支持移动、指定敌军攻击、继续命令、停止及向据点移动。尚未学习法术、技能、物品、精确阵型、配兵选择、地形路径规划、多人同步或自我对弈。两小时实验属于首次闭环验证。原始回放、处理数据和实时控制文件默认保留本地；只同步选定模型、代码和统计报告。

方法参考：[PPO](https://arxiv.org/abs/1707.06347)、[共享策略多智能体 PPO](https://arxiv.org/abs/2103.01955)。本项目采用其中的优化思路，并非论文环境或完整基准复现。
