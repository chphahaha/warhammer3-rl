战锤 3 私人比赛强化学习原型

目标按用户最后确认的规则：普通陆战，击败敌军获胜；允许 Mod 和读取双方游戏信息。
当前进度：用户决定先收集高手 .replay，暂不继续 PPO。Mod 已设为 off，停止标记已设置。
已保存初步模型 models/land-baseline-002.zip；143 步交互，2 个完整 rollout 进行了参数更新，8 个优化 epoch。
这一轮 2 场完整训练对局均败给内置 AI；512 步计划未完成，状态流中断后已保存检查点。详见 STATUS.json。
这是可继续开发的战术选择模型。训练环境是本机真实 Warhammer III，未用简化模拟器训练。
它目前只控制移动、攻击和停令，不会主动施法、使用物品、选择配兵或学习部署。
模型在 7 个手写战术中学习选择：保持命令、攻击最近目标、优先远程、骑兵绕侧、集火残血、远程拉开距离、保护残血。
这些底层战术本身是规则程序，PPO 学习的是何时选择哪一种。

文件说明
  mod/codex_private_rl_bridge.lua：战斗脚本与固定命令协议。
  build_mod.py：生成独立 pack，并安装自己的同名松散脚本；校验哈希以避免覆盖外部改动。
  bridge.py / environment.py：文件通信和 Gymnasium 真实游戏环境。
  tactics.py / train.py：战术动作与 Stable-Baselines3 PPO。
  evaluate.py：冻结模型评估或固定战术基准，不更新模型参数。
  play.py：正常游戏速度运行冻结策略，不暂停、不重开。
  runs/：每轮配置、模型、步数、双方真实状态和终局记录。
  runtime/：当前游戏状态、命令、启用模式、停止标记、联调证据。

本机使用
跨电脑安装及更新请先阅读 README.md。在此目录打开 PowerShell；运行 setup.ps1 后，Python 3.12 环境位于项目内 .venv。
首次安装和更新依赖时运行 .\setup.ps1。项目位置改变后需重新 build_mod.py 安装，因为 Mod 记录了通信目录的绝对路径。

训练：
  .\run.ps1 enable-train
  .\run.ps1 clear-stop
  然后在游戏里打开一场单人自定义“陆战”，停在部署阶段。
  .\run.ps1 train --steps 4096 --run land-next

续训：
  .\run.ps1 train --resume models/land-baseline-002.zip --steps 4096 --run land-resume
  --steps 是额外采样步数，PPO 按完整 rollout 向上取整。已完成参数更新次数见模型和 config.json。

评估：
  .\run.ps1 evaluate --model models/land-baseline-002.zip --episodes 3 --run eval-policy
  .\run.ps1 evaluate --baseline attack_nearest --episodes 3 --run eval-nearest
  评估会重开当前单人自定义战斗。请先设定同一地图、配兵、难度和规模。

正常速度试玩：
  .\run.ps1 enable-play
  重载一场陆战，再运行：
  .\run.ps1 play models/land-baseline-002.zip
  多人同步尚须用第二台客户端实测；当前单人训练不证明能直接参加联网比赛。

停止与关闭：
  .\run.ps1 stop         当前步确认后停止 Python 控制器。
  .\run.ps1 release      释放脚本控制，单人训练战斗恢复正常速度。
  .\run.ps1 off          下次战斗开始时禁用本 Mod。
  修改模式后需要重载战斗。训练退出时当前战斗保留暂停，方便检查。
  任一时刻只运行一个训练、评估或试玩进程，不要同时发送命令。
  Mod 不在战役中运行；录像只允许 observe 模式；训练模式不在多人战斗中运行。

高手录像与模仿学习
先准备少量普通陆战 .replay，记下游戏版本、所需 Mod、地图、对阵、高手姓名及其一方。
录像采集分支已写好，尚待用户提供的录像验证；当前没有专家数据，也未训练模仿模型。
  .\run.ps1 observe
  .\run.ps1 clear-stop
  在游戏里加载指定高手录像，确认所选文件与下面 --source 一致，再运行：
  .\run.ps1 collect-replay --source 'D:\专家录像\example.replay' --expert-alliance 1 --expert-name '高手姓名'
采集器只读取状态，不下令，不改变播放速度。结果位于 demonstrations/，包含录像哈希与状态序列。
状态包括双方位置、生命、路由、当前攻击目标及命令位置；这不等于完整的玩家操作事件日志。
下一步需核验命令字段并给战术片段标注，再按整场录像划分训练/验证集，避免相邻帧泄漏。
先做行为克隆，再比较固定内置 AI 上的冻结策略表现，最后才继续 PPO 微调。

评估边界
当前只在固定巴托尼亚配兵、阿尔卑山脊、普通难度的单人自定义陆战中采样。
少量训练步骤不能证明具备比赛水平。应先提高对固定内置 AI 的胜率，再测试不同地图、配兵和随机种子，
随后做双客户端同步验证、对手池和自我对弈训练。尚未实现法术/物品、单单位独立策略、配兵搜索、多人同步协议。
部队特征上限每方 40 队，盟友编队、特殊战斗和增强单位能力需要扩展环境。
时限截断会记为 truncated，不冒充获胜。终局胜负使用游戏接口，未知结果会报错。
数据日志中的初始时间包含加载部署期间的引擎时间；game_seconds 是每场部署结束后的训练时间。

技术来源
CA 战斗脚本文档镜像：
https://chadvandy.github.io/tw_modding_resources/WH3/battle/battle_unit.html
https://chadvandy.github.io/tw_modding_resources/WH3/battle/battle_unitcontroller.html
https://chadvandy.github.io/tw_modding_resources/WH3/battle/battle_manager.html
https://chadvandy.github.io/tw_modding_resources/WH3/cco/documentation.html
https://stable-baselines3.readthedocs.io/en/master/modules/ppo.html
