from pathlib import Path

import pytest

from nightreign_relic_assistant.launcher import (
    GAME_EXE_NAME,
    STEAM_APP_ID,
    GameLaunchError,
    OfflineLauncher,
    resolve_game_executable,
)


class FakeProcess:
    pid = 12345


def test_launcher_writes_appid_for_launch_then_deletes_temp_file(tmp_path: Path):
    exe_path = tmp_path / GAME_EXE_NAME
    exe_path.write_text("", encoding="utf-8")
    calls = []

    def fake_popen(args, cwd):
        calls.append((args, cwd, (tmp_path / "steam_appid.txt").read_text(encoding="ascii")))
        return FakeProcess()

    launcher = OfflineLauncher(popen=fake_popen, sleep=lambda _: None)

    result = launcher.launch(exe_path)

    assert result.pid == 12345
    assert calls == [([str(exe_path.resolve())], str(tmp_path.resolve()), STEAM_APP_ID)]
    assert not (tmp_path / "steam_appid.txt").exists()
    assert result.cleanup_message == "已删除临时 steam_appid.txt。"


def test_launcher_restores_existing_appid_file(tmp_path: Path):
    exe_path = tmp_path / GAME_EXE_NAME
    appid_path = tmp_path / "steam_appid.txt"
    exe_path.write_text("", encoding="utf-8")
    appid_path.write_text("old-value", encoding="ascii")
    launcher = OfflineLauncher(popen=lambda *_, **__: FakeProcess(), sleep=lambda _: None)

    result = launcher.launch(exe_path)

    assert appid_path.read_text(encoding="ascii") == "old-value"
    assert result.cleanup_message == "已恢复原有 steam_appid.txt。"


def test_resolve_game_executable_accepts_game_root(tmp_path: Path):
    exe_path = tmp_path / "Game" / GAME_EXE_NAME
    exe_path.parent.mkdir()
    exe_path.write_text("", encoding="utf-8")

    assert resolve_game_executable(tmp_path) == exe_path.resolve()


def test_resolve_game_executable_rejects_missing_exe(tmp_path: Path):
    with pytest.raises(GameLaunchError):
        resolve_game_executable(tmp_path)
