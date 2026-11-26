# Warhammer III PvP AI

面向私人 AI PvP 比赛的《全面战争：战锤 III》真实游戏训练项目，允许 Mod 和完整状态读取。2026-11-26 的训练目标更新为**征服战 + 冰川湖（Glacial Lake）**。

这是早期研究原型，**尚未达到比赛水平**。九场高手回放已经在游戏中播放并采集双方状态：9,564 帧、7,008 条命令事件，推断出 4,719 条粗粒度动作样本。完成整场划分验证和九场重训后，使用共享单位策略进行真实游戏 PPO 微调。实测结果见 [STATUS.json](STATUS.json)，算法与数据边界见 [docs/EXPERT_PIPELINE.md](docs/EXPERT_PIPELINE.md)。旧版 7 宏普通陆战模型仅作历史保留。

[两小时进展报告](docs/reports/two-hour-progress-20261126.md)记录回放学习指标、实际优化步数、冻结模型对照和训练中断。v0.2.0 同时包含九场 BC 权重和本轮最终 PPO 权重。

## 在另一台电脑部署

运行游戏需要 Windows x64、Steam 版 Warhammer III 和相应的游戏内容。每台电脑独立安装游戏；该仓库提供代码与模型，不包含游戏本体。当前真实游戏验证版本为 **9.0.5 Build 51143.4399233**；其他版本需要重新验证脚本和录像兼容性。

1. 登录拥有访问权限的 GitHub 账号，克隆私有仓库，或从 Releases 下载部署 ZIP。
2. 把项目放在固定位置，例如 C:\Games\warhammer3-rl。在该目录打开 PowerShell，执行：

~~~powershell
# 使用 GitHub CLI 克隆，或从网页下载 ZIP 并解压。
gh repo clone chphahaha/warhammer3-rl
cd warhammer3-rl
powershell -ExecutionPolicy Bypass -File .\setup.ps1
~~~

安装脚本在项目中创建 .venv，自动安装 Python 3.12 和固定版本依赖，自动寻找 Steam 游戏目录，安装自己的 Mod，并执行检查。没有 uv 时会从 Astral 官方下载固定版本的 uv。第一次安装需要网络；环境准备好后运行本地训练不依赖 GitHub。

如果游戏未被找到，指定路径：

~~~powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1 -GamePath 'D:\SteamLibrary\steamapps\common\Total War WARHAMMER III'
~~~

安装默认为 off，带停止标记。安装不会启动游戏、训练或控制战役。更新已有安装时保留你选择的模式和停止状态。项目移动位置后，保留本机 install.json 并重新运行 setup；每台电脑都要重新生成 Mod，不能复制其他电脑生成的 .pack。

只做代码开发、暂未安装游戏的电脑：

~~~powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1 -SkipGame
.\run.ps1 doctor --no-game
~~~

## 使用与停止

~~~powershell
.\run.ps1 doctor
.\run.ps1 test
~~~

环境检查验证 Python、依赖、模型哈希和 Mod 安装。它不证明已经连接到运行中的游戏；加载相应战斗后使用下面命令检查实时状态：

~~~powershell
.\run.ps1 status
~~~

当前专家数据流程已用九场真实回放执行。采集其他回放时：

~~~powershell
.\run.ps1 observe
.\run.ps1 clear-stop
.\run.ps1 replay-catalog inventory
# 在游戏中打开相应原生录像，再绑定其文件名前缀。
.\run.ps1 replay-catalog bind --prefix '2026-09-27_21_18_28'
# 播放结束后归档；完整流程见 EXPERT_PIPELINE.md。
.\run.ps1 replay-catalog finalize
~~~

观察模式只读回放。动作标签由状态变化与命令事件交叉推断，并非完整解析原始玩家指令。七场用于选择训练轮数、两场整场留作验证，然后重新用全部九场拟合；最终九场模型没有独立测试集。

另一台电脑部署后，可直接评估随版本提供的模仿学习模型。先启用控制，再在游戏创建单人自定义征服战，选择冰川湖及双方配兵，停在部署阶段：

~~~powershell
.\run.ps1 enable-train
.\run.ps1 clear-stop
# 核对游戏 UI 的地图、难度和单位规模后，记录本机当前场景。
.\run.ps1 record-scenario --confirm-map 'Glacial Lake' --difficulty normal --unit-size normal
.\run.ps1 evaluate-units --model models/expert-v2/expert-bc.pt --output runs/my-pc-bc-eval --episodes 2
~~~

要评估本轮 PPO 权重，将模型参数换为 `--model models/conquest-v1/policy.pt`，并使用新的输出目录。若当前已在战斗或结果页，另加 `--restart-first`。模型比较结果见进展报告，发布最终权重不表示其优于 BC。

强化学习还需要本机处理数据 `demonstrations/processed-v1/dataset.npz`，用于 BC 辅助损失。该数据不随源码分发：从已采集机器复制这一指定文件，或按照专家流程重新采集与处理。然后执行：

~~~powershell
.\run.ps1 train-units --model models/expert-v2/expert-bc.pt --output runs/my-pc-ppo --restart-first --seconds 3600
.\run.ps1 evaluate-units --model runs/my-pc-ppo/final.pt --output runs/my-pc-ppo-eval --restart-first --episodes 2
~~~

从本轮 PPO 权重继续实验时，将训练命令的源模型换为 `models/conquest-v1/policy.pt`。这是权重续训；优化器和未完成 rollout 不随检查点恢复。

每次实验使用新目录，防止覆盖。策略控制移动、攻击、停止、继续命令和向据点移动；技能与法术尚未实现。重新加载会话后会核对阵容，地图目前依赖 UI 核验。若自动重开未生效，需要在游戏结束弹窗点击“重新开始”；脚本等待新会话，超时会停止并保存检查点。

~~~powershell
.\run.ps1 stop
.\run.ps1 release
.\run.ps1 off
~~~

stop 在当前步确认后停止 Python 控制器；release 释放当前战斗的脚本控制；off 在下次战斗加载时生效。训练退出默认保留暂停。单台电脑同一时刻只允许一个控制器运行。

## 多台电脑的代码、模型和数据

- **代码与选定模型**：通过私有 GitHub 仓库同步。models/manifest.json 记录新模型及报告的 SHA-256；models/baseline.json 保留历史基线。
- **游戏路径与虚拟环境**：每台电脑独立。config.local.json、install.json、.venv 不提交。
- **运行现场**：runtime 不同步，避免一台电脑的指令影响另一台电脑。
- **新训练结果和专家数据**：runs、demonstrations、原始 .replay 默认保留本地。停止采集后可把指定实验目录压缩转移；大数据不随每次代码更新上传。
- **分布式训练**：本版本支持在不同电脑独立部署、手动交换模型；没有自动汇总多机经验、调度训练或双客户端自我对弈。

更新代码前关闭训练和游戏，然后：

~~~powershell
.\update.ps1
~~~

更新脚本只做 Git 快进更新，再重新安装依赖和本机 Mod；有未提交源码修改时会停止。不会删除训练记录或本机配置。

## 发布与开发

- 主分支保留可部署版本；用不同分支开发新功能。
- GitHub Actions 在 Windows 上安装依赖、执行离线测试并构建部署 ZIP。远程 CI 不运行游戏，也不验证实战效果。
- 运行下面命令生成 dist 中的源码、基线模型和逐文件 SHA-256 清单；不包含账号凭据、运行状态和本机路径配置。
- 已实现专家模仿学习、逐单位候选动作策略和真实游戏 PPO。法术物品、配兵选择、对手池、自我对弈和多人同步尚待实现。
- 项目下一步与算法设计见 [docs/TRAINING_PLAN.md](docs/TRAINING_PLAN.md)。
- 更新打包版本时修改 VERSION，并发布对应 Git 标签与 Release。仅从自己信任的项目版本加载模型文件。

~~~powershell
.\run.ps1 bundle
~~~

## 技术资料

- [CA 战斗脚本文档镜像](https://chadvandy.github.io/tw_modding_resources/WH3/battle/battle_unitcontroller.html)
- [Stable-Baselines3 PPO](https://stable-baselines3.readthedocs.io/en/master/modules/ppo.html)
- [uv 与 PyTorch](https://docs.astral.sh/uv/guides/integration/pytorch/)
- [GitHub Python CI](https://docs.github.com/en/actions/tutorials/build-and-test-code/python)

本项目为私人研究工具，与游戏官方无关联。仓库保持私有；此版本未授予公开再分发许可。
