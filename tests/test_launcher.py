from pathlib import Path

import pytest

from nightreign_relic_assistant.launcher import (
    GAME_EXE_NAME,
    STEAM_APP_ID,
    GamePathStore,
    GameLaunchError,
    OfflineLauncher,
    find_steam_game_executable,
    parse_steam_libraryfolders,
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
    assert result.cleanup_message == "已删除 steam_appid.txt。"


def test_launcher_deletes_existing_appid_file_after_launch(tmp_path: Path):
    exe_path = tmp_path / GAME_EXE_NAME
    appid_path = tmp_path / "steam_appid.txt"
    exe_path.write_text("", encoding="utf-8")
    appid_path.write_text("old-value", encoding="ascii")
    launcher = OfflineLauncher(popen=lambda *_, **__: FakeProcess(), sleep=lambda _: None)

    result = launcher.launch(exe_path)

    assert not appid_path.exists()
    assert result.cleanup_message == "已删除 steam_appid.txt。"


def test_resolve_game_executable_accepts_game_root(tmp_path: Path):
    exe_path = tmp_path / "Game" / GAME_EXE_NAME
    exe_path.parent.mkdir()
    exe_path.write_text("", encoding="utf-8")

    assert resolve_game_executable(tmp_path) == exe_path.resolve()


def test_resolve_game_executable_rejects_missing_exe(tmp_path: Path):
    with pytest.raises(GameLaunchError):
        resolve_game_executable(tmp_path)


def test_parse_steam_libraryfolders_reads_new_vdf_paths(tmp_path: Path):
    library_a = tmp_path / "SteamLibraryA"
    library_b = tmp_path / "SteamLibraryB"
    libraryfolders = tmp_path / "libraryfolders.vdf"
    libraryfolders.write_text(
        f'''
"libraryfolders"
{{
  "0"
  {{
    "path" "{str(library_a).replace("\\", "\\\\")}"
  }}
  "1"
  {{
    "path" "{str(library_b).replace("\\", "\\\\")}"
  }}
}}
''',
        encoding="utf-8",
    )

    assert parse_steam_libraryfolders(libraryfolders) == [library_a, library_b]


def test_find_steam_game_executable_uses_appmanifest_install_dir(tmp_path: Path):
    library = tmp_path / "SteamLibrary"
    game_exe = library / "steamapps" / "common" / "Custom Nightreign Dir" / "Game" / GAME_EXE_NAME
    game_exe.parent.mkdir(parents=True)
    game_exe.write_text("", encoding="utf-8")
    manifest = library / "steamapps" / "appmanifest_2622380.acf"
    manifest.write_text('"AppState"\n{\n  "installdir" "Custom Nightreign Dir"\n}\n', encoding="utf-8")

    assert find_steam_game_executable([library]) == game_exe.resolve()


def test_path_store_saves_and_loads_selected_executable(tmp_path: Path):
    exe_path = tmp_path / "Game" / GAME_EXE_NAME
    exe_path.parent.mkdir()
    exe_path.write_text("", encoding="utf-8")
    store = GamePathStore(tmp_path / "settings.json")

    store.save(exe_path)

    assert store.load() == exe_path.resolve()


def test_launch_preferred_uses_saved_path(tmp_path: Path):
    exe_path = tmp_path / "Game" / GAME_EXE_NAME
    exe_path.parent.mkdir()
    exe_path.write_text("", encoding="utf-8")
    store = GamePathStore(tmp_path / "settings.json")
    store.save(exe_path)
    calls = []

    def fake_popen(args, cwd):
        calls.append((args, cwd))
        return FakeProcess()

    launcher = OfflineLauncher(popen=fake_popen, sleep=lambda _: None, path_store=store)

    result = launcher.launch_preferred()

    assert result.exe_path == exe_path.resolve()
    assert calls == [([str(exe_path.resolve())], str(exe_path.parent.resolve()))]
