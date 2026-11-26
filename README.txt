战锤 3 私人 AI 比赛研究原型

最新目标：征服战，冰川湖（Glacial Lake），允许 Mod 和完整状态读取。
九场真实高手回放已采集并生成 4,719 条推断动作样本，已训练逐单位模仿模型。
实战 PPO 与冻结评估结果以 STATUS.json 及 docs/reports 为准。尚未达到比赛水平。

安装和更新
  在项目目录运行：powershell -ExecutionPolicy Bypass -File .\setup.ps1
  指定游戏路径：.\setup.ps1 -GamePath 'D:\SteamLibrary\steamapps\common\Total War WARHAMMER III'
  开发机没有游戏：.\setup.ps1 -SkipGame
  检查：.\run.ps1 doctor
  测试：.\run.ps1 test
  更新前关闭训练与游戏，再运行：.\update.ps1
  首次安装默认 off 并设置停止标记，不自动控制游戏。

新电脑评估
  .\run.ps1 enable-train
  .\run.ps1 clear-stop
  然后在游戏创建单人自定义征服战，选择冰川湖及双方阵容，停在部署阶段。
  核对地图、难度与单位规模后，记录本机场景：
  .\run.ps1 record-scenario --confirm-map 'Glacial Lake' --difficulty normal --unit-size normal
  .\run.ps1 evaluate-units --model models/expert-v2/expert-bc.pt --output runs/my-bc-eval --episodes 2
  地图名称由操作者核对；脚本检查实时游戏模式与每次重开的阵容。

强化学习
  先复制已处理的 demonstrations/processed-v1/dataset.npz，或重做回放采集和处理。
  .\run.ps1 train-units --model models/expert-v2/expert-bc.pt --output runs/my-ppo --restart-first --seconds 3600
  .\run.ps1 evaluate-units --model runs/my-ppo/final.pt --output runs/my-ppo-eval --restart-first --episodes 2
  每次使用新目录。默认每 6 秒游戏时间决策，6 倍速，64 步 rollout，附加专家 BC 损失。
  若结果弹窗未自动重开，点击重新开始；脚本等待新会话，超时保存检查点并停止。
  检查点保存权重与统计，未保存优化器和未完成 rollout；续训不等于精确恢复轨迹。

停止
  .\run.ps1 stop        当前步确认后停止控制器。
  .\run.ps1 release     释放当前战斗脚本控制，恢复正常速度。
  .\run.ps1 off         下次战斗载入时禁用。
  不要同时运行两个控制器。战役不运行本 Mod，录像只允许 observe，训练拒绝多人战斗。

模型和代码
  unit_policy.py / unit_ppo.py / train_units.py：共享单位策略、PPO 和实战训练/评估。
  capture_catalog.py / prepare_experts.py / behavior_clone.py：回放归档、标签推断和行为克隆。
  models/expert-v2：九场行为克隆权重、七场验证权重及指标。
  models/conquest-v1/policy.pt：本轮最终 PPO 权重，用于继续实验，尚未证明优于 BC。
  docs/reports/two-hour-progress-20261126.md：两小时进展、训练计数与冻结对照。
  models/manifest.json：选定模型及报告哈希。
  models/land-baseline-002.zip：旧版普通陆战 7 宏历史模型，不能与新模型混用。
  docs/EXPERT_PIPELINE.md：算法、数据来源、验证拆分和当前限制。

当前边界
  支持移动、攻击、继续命令、停令、向据点移动；未实现技能、法术、物品或选兵。
  尚无多人同步、自我对弈、自动多机采样或对手池。
  回放标签是状态与事件的近似恢复，不是完整鼠标操作。
  九场重训包括原验证场次，最终模型没有独立测试集。动作命中率不是胜率。
  GitHub 同步代码、选定权重和统计；原始录像、处理数据、runtime、凭据和本机配置留本地。
  各电脑单独安装和生成 Mod；不要同步实时 runtime。

详细说明见 README.md。实测版本 9.0.5 Build 51143.4399233；其他版本和 Mod 组合需重新验证。
仓库保持私有。
