# Warhammer III PvP AI

面向私人 AI PvP 比赛的《全面战争：战锤 III》真实游戏训练项目。规则为**普通陆战，击败敌军获胜**，允许 Mod 和完整状态读取。

这是早期研究原型。当前 PPO 模型选择 7 种战术宏；143 步交互，两个完整 rollout、8 个优化 epoch，2 场完整对局均告负。**尚未达到比赛水平；尚无专家数据和模仿学习模型。** 详细状态见 [STATUS.json](STATUS.json)。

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

当前工作重点是先收集高手 .replay。录像观察分支已编写，仍需真实专家录像验证：

~~~powershell
.\run.ps1 observe
.\run.ps1 clear-stop
# 在游戏中打开指定录像；确认加载的文件与 --source 一致。
.\run.ps1 collect-replay --source 'D:\Replays\example.replay' --expert-alliance 1 --expert-name '高手姓名'
~~~

采集器只读状态，不自动恢复可靠的专家操作标签。需要核验目标、命令位置等字段，再做行为克隆。按整场录像划分训练与验证集。

需要主动继续现有 PPO 实验时：

~~~powershell
.\run.ps1 enable-train
.\run.ps1 clear-stop
# 在游戏中打开一场单人自定义普通陆战，停在部署阶段。
.\run.ps1 train --resume models/land-baseline-002.zip --steps 4096 --run my-pc-experiment-001
~~~

每次实验使用新名称，防止覆盖。评估命令、正常速度试玩和控制边界见 [README.txt](README.txt)。

~~~powershell
.\run.ps1 stop
.\run.ps1 release
.\run.ps1 off
~~~

stop 在当前步确认后停止 Python 控制器；release 释放当前战斗的脚本控制；off 在下次战斗加载时生效。训练退出默认保留暂停。单台电脑同一时刻只允许一个控制器运行。

## 多台电脑的代码、模型和数据

- **代码与基线模型**：通过私有 GitHub 仓库同步。models/baseline.json 记录模型哈希、接口和训练事实。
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
- 专家模仿学习、单单位策略、法术物品、配兵选择、对手池、自我对弈和多人同步尚待实现。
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
