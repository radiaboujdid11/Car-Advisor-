"""Historique des collectes et entrepôt DuckDB.

Chaque collecte garde une photo datée de ses versions (historique/versions_AAAA-MM-JJ.parquet) ;
l'entrepôt est reconstruit entièrement à partir de ces photos (opération idempotente).
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

SNAPSHOT_PREFIX = "versions_"


def snapshot_path(directory: Path, date: str) -> Path:
    return directory / f"{SNAPSHOT_PREFIX}{date}.parquet"


def save_snapshot(versions: pd.DataFrame, directory: Path, date: str) -> Path:
    """Écrit la photo du jour ; une seconde collecte le même jour remplace la première."""
    directory.mkdir(parents=True, exist_ok=True)
    path = snapshot_path(directory, date)
    versions.to_parquet(path, index=False)
    return path
