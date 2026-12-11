from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from nzk_health.health_baseline import output
from nzk_health.health_baseline.tables import AGE_BANDS


def _grid(codes: list[str], years: tuple[int, ...], value: float, source: str) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {"admin_code": c, "year": y, "age_band": a, "population": value, "source": source}
            for c in codes
            for y in years
            for a in AGE_BANDS
        ]
    )


def test_health_baseline_manifest_names_every_file(
    tmp_path: Path, admin_units: pd.DataFrame
) -> None:
    codes = admin_units["admin_code"].tolist()
    population = _grid(codes, (2021,), 10.0, "registered")
    mortality = population.drop(columns=["population", "source"]).assign(
        endpoint="all_cause", rate_per_person=0.001, deaths=1, source="registered"
    )
    path = output.write_health_baseline(
        tmp_path, admin_units=admin_units, population=population, mortality=mortality, report={}
    )
    manifest = json.loads(path.read_text(encoding="utf-8"))
    assert manifest["schema"] == "aphiam/health-baseline/1"
    assert manifest["admin_level"] == "district"
    assert manifest["parent_levels"] == ["province"]
    assert set(manifest["files"]) == {"admin_units", "population", "mortality", "crfs"}
    written = pd.read_csv(tmp_path / "population.csv")
    assert written["admin_id"].str.startswith("KOR-").all()
    assert list(pd.read_csv(tmp_path / "mortality.csv").columns) == [
        "admin_id",
        "year",
        "age_band",
        "endpoint",
        "rate_per_person",
        "deaths",
        "source",
    ]
    assert any("World Population Prospects 2024" in c["title"] for c in manifest["citations"])
    crfs = pd.read_csv(tmp_path / "crfs.csv")
    assert crfs["specification_role"].isin({"primary", "sensitivity"}).all()
    assert crfs["crf_id"].is_unique


def test_citations_cover_every_korean_crf_source() -> None:
    crfs = pd.read_csv(output.KOREAN_CRFS)
    dois = {citation.get("doi") for citation in output.CITATIONS}
    cited = crfs["source_url"].str.removeprefix("https://doi.org/").str.lower()
    assert set(cited) <= {doi.lower() for doi in dois if doi}
    assert all(citation["title"] for citation in output.CITATIONS)
