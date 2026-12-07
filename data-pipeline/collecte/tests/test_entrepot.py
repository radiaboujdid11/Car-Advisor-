from __future__ import annotations

import pandas as pd

from moteur_scraper.entrepot import save_snapshot


def version(source_id, prix, **extra):
    return {
        "source_id": source_id,
        "source_url": f"https://x.test/fiche-{source_id}.html",
        "url_modele": "https://x.test/marque/modele/",
        "marque": "Marque",
        "modele": "Modèle",
        "version": f"Version {source_id}",
        "annee": 2026,
        "energie": "essence",
        "transmission": "manuelle",
        "carrosserie": "SUV",
        "places": 5.0,
        "prix_showroom_dh": prix,
        "prix_cle_en_main_dh": prix + 5000 if prix else None,
        "puissance_ch": 100,
        "consommation_l100km": 5.0,
        "volume_coffre_l": 400.0,
        "date_collecte": "2026-01-01",
        **extra,
    }


def test_save_snapshot_une_photo_par_jour(tmp_path):
    first = save_snapshot(pd.DataFrame([version(1, 100_000)]), tmp_path, "2026-01-01")
    again = save_snapshot(pd.DataFrame([version(1, 120_000)]), tmp_path, "2026-01-01")
    assert first == again == tmp_path / "versions_2026-01-01.parquet"
    assert pd.read_parquet(again)["prix_showroom_dh"].tolist() == [120_000]
