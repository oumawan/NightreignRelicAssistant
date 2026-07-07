from __future__ import annotations

import json
import os
import re
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Protocol


STEAM_APP_ID = "2622380"
STEAM_APPID_FILENAME = "steam_appid.txt"
GAME_EXE_NAME = "nightreign.exe"
DEFAULT_STEAM_INSTALL_DIR = "ELDEN RING NIGHTREIGN"
CONFIG_DIR_NAME = "NightreignRelicAssistant"
CONFIG_FILENAME = "settings.json"


class GameLaunchError(RuntimeError):
    pass


class GamePathNotFoundError(GameLaunchError):
    pass


class PopenLike(Protocol):
    pid: int


@dataclass(frozen=True, slots=True)
class LaunchResult:
    pid: int
    exe_path: Path
    appid_path: Path
    cleanup_message: str


@dataclass(slots=True)
class GamePathStore:
    config_path: Path = field(default_factory=lambda: default_config_path())

    def load(self) -> Path | None:
        try:
            data = json.loads(self.config_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        raw_path = data.get("game_exe_path")
        if not isinstance(raw_path, str) or not raw_path.strip():
            return None
        try:
            return resolve_game_executable(raw_path)
        except GameLaunchError:
            return None

    def save(self, exe_path: str | Path) -> None:
        resolved = resolve_game_executable(exe_path)
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        self.config_path.write_text(
            json.dumps({"game_exe_path": str(resolved)}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )


class OfflineLauncher:
    def __init__(
        self,
        popen: Callable[..., PopenLike] = subprocess.Popen,
        sleep: Callable[[float], None] = time.sleep,
        path_store: GamePathStore | None = None,
    ) -> None:
        self._popen = popen
        self._sleep = sleep
        self.path_store = path_store or GamePathStore()

    def launch(self, target_path: str | Path, cleanup_delay_seconds: float = 1.0) -> LaunchResult:
        exe_path = resolve_game_executable(target_path)
        appid_path = exe_path.parent / STEAM_APPID_FILENAME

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
            cleanup_message = delete_steam_appid_file(appid_path)

        if process is None:
            raise GameLaunchError("启动失败：未能创建游戏进程。")
        return LaunchResult(
            pid=int(process.pid),
            exe_path=exe_path,
            appid_path=appid_path,
            cleanup_message=cleanup_message,
        )

    def launch_preferred(self, cleanup_delay_seconds: float = 1.0) -> LaunchResult:
        exe_path = find_preferred_game_executable(self.path_store)
        result = self.launch(exe_path, cleanup_delay_seconds=cleanup_delay_seconds)
        self.path_store.save(result.exe_path)
        return result

    def launch_manual(self, target_path: str | Path, cleanup_delay_seconds: float = 1.0) -> LaunchResult:
        result = self.launch(target_path, cleanup_delay_seconds=cleanup_delay_seconds)
        self.path_store.save(result.exe_path)
        return result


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


def find_preferred_game_executable(path_store: GamePathStore | None = None) -> Path:
    store = path_store or GamePathStore()
    saved_path = store.load()
    if saved_path is not None:
        return saved_path

    steam_path = find_steam_game_executable(discover_steam_libraries())
    if steam_path is not None:
        return steam_path

    raise GamePathNotFoundError("未自动找到 nightreign.exe，请手动选择一次。")


def find_steam_game_executable(steam_libraries: Iterable[str | Path]) -> Path | None:
    for library in steam_libraries:
        library_path = Path(library)
        steamapps = library_path / "steamapps"
        install_dirs = []
        manifest_install_dir = read_appmanifest_install_dir(steamapps / f"appmanifest_{STEAM_APP_ID}.acf")
        if manifest_install_dir:
            install_dirs.append(manifest_install_dir)
        install_dirs.append(DEFAULT_STEAM_INSTALL_DIR)

        for install_dir in dedupe_strings(install_dirs):
            game_root = steamapps / "common" / install_dir
            for candidate in (game_root / "Game" / GAME_EXE_NAME, game_root / GAME_EXE_NAME):
                if candidate.is_file():
                    return candidate.resolve()
    return None


def discover_steam_libraries(steam_roots: Iterable[str | Path] | None = None) -> list[Path]:
    roots = [Path(root) for root in steam_roots] if steam_roots is not None else candidate_steam_roots()
    libraries: list[Path] = []
    for root in roots:
        if not root:
            continue
        libraries.append(root)
        libraries.extend(parse_steam_libraryfolders(root / "steamapps" / "libraryfolders.vdf"))
    return dedupe_paths(libraries)


def parse_steam_libraryfolders(libraryfolders_path: Path) -> list[Path]:
    try:
        text = libraryfolders_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return []

    paths: list[Path] = []
    for pattern in (r'"path"\s+"([^"]+)"', r'"\d+"\s+"([^"]+)"'):
        for match in re.finditer(pattern, text):
            value = unescape_vdf_path(match.group(1))
            if looks_like_path(value):
                paths.append(Path(value))
    return dedupe_paths(paths)


def read_appmanifest_install_dir(manifest_path: Path) -> str | None:
    try:
        text = manifest_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return None
    match = re.search(r'"installdir"\s+"([^"]+)"', text)
    return match.group(1) if match else None


def candidate_steam_roots() -> list[Path]:
    roots: list[Path] = []
    roots.extend(candidate_steam_roots_from_registry())
    for raw in (
        os.environ.get("STEAM_PATH"),
        os.environ.get("ProgramFiles(x86)"),
        os.environ.get("ProgramFiles"),
    ):
        if raw:
            roots.append(Path(raw) / "Steam")
    roots.extend([Path("C:/Program Files (x86)/Steam"), Path("C:/Program Files/Steam")])
    return dedupe_paths(roots)


def candidate_steam_roots_from_registry() -> list[Path]:
    try:
        import winreg
    except ImportError:
        return []

    roots: list[Path] = []
    registry_locations = (
        (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\Valve\Steam"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\WOW6432Node\Valve\Steam"),
    )
    for hive, key_path in registry_locations:
        try:
            with winreg.OpenKey(hive, key_path) as key:
                for value_name in ("SteamPath", "InstallPath"):
                    try:
                        value, _ = winreg.QueryValueEx(key, value_name)
                    except OSError:
                        continue
                    if isinstance(value, str) and value.strip():
                        roots.append(Path(value))
        except OSError:
            continue
    return dedupe_paths(roots)


def default_config_path() -> Path:
    appdata = os.environ.get("APPDATA")
    base_dir = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
    return base_dir / CONFIG_DIR_NAME / CONFIG_FILENAME


def delete_steam_appid_file(appid_path: Path) -> str:
    try:
        if appid_path.exists():
            appid_path.unlink()
        return "已删除 steam_appid.txt。"
    except OSError as exc:
        raise GameLaunchError(f"游戏已启动，但清理 steam_appid.txt 失败：{exc}") from exc


def unescape_vdf_path(value: str) -> str:
    return value.replace("\\\\", "\\")


def looks_like_path(value: str) -> bool:
    return bool(value.strip()) and (":\\" in value or ":/" in value or value.startswith("\\\\") or value.startswith("/"))


def dedupe_paths(paths: Iterable[Path]) -> list[Path]:
    result: list[Path] = []
    seen: set[str] = set()
    for path in paths:
        key = str(path).casefold()
        if key not in seen:
            seen.add(key)
            result.append(path)
    return result


def dedupe_strings(values: Iterable[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        key = value.casefold()
        if key not in seen:
            seen.add(key)
            result.append(value)
    return result
