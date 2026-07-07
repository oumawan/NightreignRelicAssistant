from __future__ import annotations

import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Protocol


STEAM_APP_ID = "2622380"
STEAM_APPID_FILENAME = "steam_appid.txt"
GAME_EXE_NAME = "nightreign.exe"


class GameLaunchError(RuntimeError):
    pass


class PopenLike(Protocol):
    pid: int


@dataclass(frozen=True, slots=True)
class LaunchResult:
    pid: int
    exe_path: Path
    appid_path: Path
    cleanup_message: str


class OfflineLauncher:
    def __init__(
        self,
        popen: Callable[..., PopenLike] = subprocess.Popen,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._popen = popen
        self._sleep = sleep

    def launch(self, target_path: str | Path, cleanup_delay_seconds: float = 1.0) -> LaunchResult:
        exe_path = resolve_game_executable(target_path)
        appid_path = exe_path.parent / STEAM_APPID_FILENAME
        original_content = appid_path.read_bytes() if appid_path.exists() else None

        process: PopenLike | None = None
        cleanup_message = ""
        try:
            appid_path.write_text(STEAM_APP_ID, encoding="ascii")
            process = self._popen([str(exe_path)], cwd=str(exe_path.parent))
            if cleanup_delay_seconds > 0:
                self._sleep(cleanup_delay_seconds)
        except OSError as exc:
            raise GameLaunchError(f"启动 {exe_path.name} 失败：{exc}") from exc
        finally:
            cleanup_message = restore_steam_appid_file(appid_path, original_content)

        if process is None:
            raise GameLaunchError("启动失败：未能创建游戏进程。")
        return LaunchResult(
            pid=int(process.pid),
            exe_path=exe_path,
            appid_path=appid_path,
            cleanup_message=cleanup_message,
        )


def resolve_game_executable(target_path: str | Path) -> Path:
    target = Path(target_path).expanduser()
    candidates: list[Path]
    if target.is_file():
        candidates = [target]
    else:
        candidates = [target / GAME_EXE_NAME, target / "Game" / GAME_EXE_NAME]

    for candidate in candidates:
        if candidate.is_file() and candidate.name.lower() == GAME_EXE_NAME:
            return candidate.resolve()

    raise GameLaunchError(f"未找到 {GAME_EXE_NAME}，请选择游戏目录或 nightreign.exe。")


def restore_steam_appid_file(appid_path: Path, original_content: bytes | None) -> str:
    try:
        if original_content is None:
            if appid_path.exists():
                appid_path.unlink()
            return "已删除临时 steam_appid.txt。"
        appid_path.write_bytes(original_content)
        return "已恢复原有 steam_appid.txt。"
    except OSError as exc:
        raise GameLaunchError(f"游戏已启动，但清理 steam_appid.txt 失败：{exc}") from exc
