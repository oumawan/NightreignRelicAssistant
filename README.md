# 黑夜君临遗物修改助手

PyQt6 桌面工具，用于连接当前运行的 `nightreign.exe`，读取并修改 6 个装备遗物槽位（3 个普通、3 个深夜），并基于内置中文 CSV 检查词条合法性。

## 功能

- 连接当前运行的游戏进程，并在检测到 EAC 进程时拒绝连接。
- 读取 6 个遗物，每个遗物支持 3 个正面词条和 3 个负面词条。
- 每个词条槽都可按 ID 或关键词搜索。
- 搜索结果根据 CSV 叠加显示 `普通`、`深夜`、`需负面`、`负面` 标记。
- 每个槽位旁的 `?` 会在词条存在说明时显示悬浮解释。
- 合法性检查按固定顺序执行：可否出现、词条冲突、顺序、负面存在、负面重复。
- 一键修改前会再次校验；发现非法遗物时可选择强制写入。

## 启动

```powershell
python -m pip install -r requirements.txt
python -m nightreign_relic_assistant
```

如果想安装为本地开发包并使用命令行入口：

```powershell
python -m pip install -e .
nightreign-relic-assistant
```

## 开发验证

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m compileall src tests
```

## 结构

- `domain`：纯数据结构。
- `data`：中文 CSV 读取、编码 fallback、搜索和标记数据。
- `memory`：进程连接、EAC 检测、AOB 扫描、6 槽内存读写。
- `legality`：合法性检查，输出结构化错误。
- `app_service`：UI 与核心逻辑之间的门面。
- `ui`：PyQt 控件、窗口、弹窗和样式。
