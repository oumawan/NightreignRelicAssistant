# 黑夜君临遗物修改助手

一个用于《艾尔登法环 黑夜君临》的本地遗物修改工具。程序会连接当前运行的 `nightreign.exe`，读取 6 个遗物槽位，并基于内置中文词条表检查和写入遗物词条。

## 主要功能

- 屏蔽小蓝熊启动：临时写入 `steam_appid.txt` 启动游戏，启动后立即删除该文件。
- 自动寻找游戏路径：优先使用已保存路径，其次扫描 Steam 库；找不到时手动选择一次 `nightreign.exe`。
- 连接当前游戏：检测到 EAC 进程时拒绝连接，避免误连。
- 读取当前遗物：读取 3 个普通遗物和 3 个深夜遗物。
- 编辑词条：每个遗物支持 3 个正面词条和 3 个负面词条。
- 搜索词条：支持按 ID 或名称关键字搜索，并显示 `普通`、`深夜`、`需负面`、`负面` 标记。
- 词条说明：有说明的词条会在 `?` 悬浮提示中显示解释。
- 合法性检查：按“可否出现、词条冲突、顺序、负面存在、负面重复”的顺序检查。
- 一键写入：写入前自动再次检查；如存在非法遗物，会弹窗确认是否强制写入。

## 使用方式

推荐直接使用打包后的单文件程序：

```text
dist\NightreignRelicAssistant.exe
```

常见流程：

1. 点击 `屏蔽小蓝熊启动` 启动游戏。
2. 进入游戏后点击 `连接当前游戏`。
3. 点击 `读取当前配装`。
4. 修改需要的词条。
5. 点击 `检验合法性`。
6. 确认无误后点击 `一键修改`。

## 注意事项

- 使用本工具前请确保游戏没有通过 EAC 在线环境启动。
- `steam_appid.txt` 只会被临时创建，游戏启动后会立即删除，避免后续默认离线启动。
- 如果自动找不到游戏路径，手动选择一次 `Game\nightreign.exe` 后，程序会记住该路径。
- 空词条统一使用 `-1`。
- 普通遗物不允许负面词条；深夜遗物的负面词条按同位置正面词条绑定。

## 从源码运行

```powershell
python -m pip install -r requirements.txt
python -m nightreign_relic_assistant
```

也可以安装为本地开发包：

```powershell
python -m pip install -e .
nightreign-relic-assistant
```

## 打包

项目提供了 PyInstaller 打包脚本：

```powershell
powershell -ExecutionPolicy Bypass -File .\build_exe.ps1
```

打包结果位于：

```text
dist\NightreignRelicAssistant.exe
```

CSV 资源会被打包进单文件 exe，不会作为外部 CSV 暴露。

## 项目结构

- `src/nightreign_relic_assistant/domain.py`：数据结构。
- `src/nightreign_relic_assistant/data.py`：CSV 读取、词条搜索和标记。
- `src/nightreign_relic_assistant/legality.py`：遗物合法性检查。
- `src/nightreign_relic_assistant/memory.py`：进程连接、符号扫描和内存读写。
- `src/nightreign_relic_assistant/launcher.py`：屏蔽小蓝熊启动和游戏路径发现。
- `src/nightreign_relic_assistant/app_service.py`：UI 与核心逻辑之间的服务层。
- `src/nightreign_relic_assistant/ui/main_window.py`：PyQt6 主界面。
