import os
import subprocess
import sys


def test_package_imports_from_repo_root_without_pythonpath():
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "from nightreign_relic_assistant.data import EffectRepository; "
                "from nightreign_relic_assistant.resources import bundled_csv_path; "
                "repo=EffectRepository.from_csv(bundled_csv_path()); "
                "print(len(repo.effects)); "
                "print(repo.get(6001400).name)"
            ),
        ],
        cwd=os.getcwd(),
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == ["1089", "提升物理攻击力＋３"]
