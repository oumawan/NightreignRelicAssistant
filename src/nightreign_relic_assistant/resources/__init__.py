from __future__ import annotations

from importlib.resources import files
from pathlib import Path


CSV_FILENAME = "relic_effect_legality_table_zh-CN.csv"


def bundled_csv_path() -> Path:
    return Path(files(__name__).joinpath(CSV_FILENAME))
