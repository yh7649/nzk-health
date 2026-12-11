"""Write the health baseline APHIAM reads (``aphiam/health-baseline/1``).

APHIAM never reads KOSIS files or this package's intermediate tables. It reads one manifest
and the files it names, so a health package for another region can write the same files
without APHIAM knowing where the numbers came from. ``docs/health_baseline.md`` documents the
layout, and APHIAM's ``docs/schemas/health-baseline.md`` documents it for every region.

Reads: the tables from ``tables.py``, the admin units from ``admin_units/``, and
``reference/korean_crfs.csv``.
Writes: ``manifest.json``, ``admin_units.geojson``, ``population.csv``, ``mortality.csv`` and
``crfs.csv`` in the output folder (by default ``data/processed/health_baseline/``).
Decisions: none.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
from typing import Any

import geopandas as gpd
import pandas as pd

from nzk_health.admin_units.boundaries import LICENSE, URL, file_sha256
from nzk_health.config.paths import REFERENCE_DIR
from nzk_health.health_baseline import wpp
from nzk_health.health_baseline.tables import AGE_BANDS
from nzk_health.run.provenance import producer

SCHEMA = "aphiam/health-baseline/1"
REGION = "South Korea"
COUNTRY = "KOR"
FILES = {
    "admin_units": "admin_units.geojson",
    "population": "population.csv",
    "mortality": "mortality.csv",
    "crfs": "crfs.csv",
}
KOREAN_CRFS = REFERENCE_DIR / "korean_crfs.csv"
KOREAN_CRF_EVIDENCE = REFERENCE_DIR / "korean_crf_evidence.csv"

KOSIS = "Korean Statistical Information Service (KOSIS), Statistics Korea"


def _article(authors: list[str], year: int, title: str, journal: str, doi: str) -> dict[str, Any]:
    return {
        "type": "article",
        "authors": authors,
        "year": year,
        "title": title,
        "source": journal,
        "doi": doi,
    }


# The references APHIAM puts in a run's bibliography: the four KOSIS tables, the boundary
# map, WPP 2024, and the papers behind each Korean CRF (the DOIs in korean_crfs.csv's
# source_url).
CITATIONS: list[dict[str, Any]] = [
    {
        "type": "dataset",
        "authors": ["Statistics Korea"],
        "title": f"{title} ({table})",
        "source": KOSIS,
        "url": "https://kosis.kr/openapi/",
    }
    for table, title in (
        ("DT_1B04006", "Resident population by district, sex and single-year age"),
        ("DT_1B80A18", "Deaths and death rates by district, sex and five-year age"),
        ("DT_1BPB002E", "Projected population by district, sex and age group"),
        ("DT_1BPB001", "Projected population by province, sex and age group"),
    )
] + [
    {
        "type": "dataset",
        "authors": ["vuski"],
        "title": "admdongkor: administrative boundaries of Korea, version 2021-10-01",
        "source": "GitHub, from Statistics Korea SGIS boundaries",
        "url": "https://github.com/vuski/admdongkor",
    },
    {
        "type": "dataset",
        "authors": [
            "United Nations, Department of Economic and Social Affairs, Population Division"
        ],
        "year": 2024,
        "title": "World Population Prospects 2024, Online Edition",
        "source": "United Nations",
        "url": "https://population.un.org/wpp/",
    },
    _article(
        ["Byun, G.", "et al."],
        2024,
        "Long-term exposure to PM2.5 and mortality in a national cohort in South Korea: "
        "effect modification by community deprivation, medical infrastructure, and greenness",
        "BMC Public Health 24, 1266",
        "10.1186/s12889-024-18752-y",
    ),
    _article(
        ["Kim, I.-S.", "et al."],
        2020,
        "Long-term fine particulate matter exposure and cardiovascular mortality in the general "
        "population: a nationwide cohort study",
        "Journal of Cardiology 75(5), 549-558",
        "10.1016/j.jjcc.2019.11.004",
    ),
    _article(
        ["Lim, Y.-H.", "et al."],
        2020,
        "Long-term exposure to moderate fine particulate matter concentrations and "
        "cause-specific mortality in an ageing society",
        "International Journal of Epidemiology 49(6), 1792-1801",
        "10.1093/ije/dyaa146",
    ),
    _article(
        ["Hoek, G.", "et al."],
        2013,
        "Long-term air pollution exposure and cardio-respiratory mortality: a review",
        "Environmental Health 12, 43",
        "10.1186/1476-069x-12-43",
    ),
    _article(
        ["Kim, J.", "et al."],
        2025,
        "Analysis of Health Impacts from Future Air Quality Changes Considering the Aging "
        "Population in Korea",
        "Atmosphere 16(1), 41",
        "10.3390/atmos16010041",
    ),
]


def admin_id(code: pd.Series) -> pd.Series:
    return f"{COUNTRY}-" + code.astype(str)


def _entry(path: Path) -> dict[str, Any]:
    return {"path": path.name, "sha256": file_sha256(path)}


def write_health_baseline(
    output_dir: Path,
    *,
    admin_units: gpd.GeoDataFrame,
    population: pd.DataFrame,
    mortality: pd.DataFrame,
    report: dict[str, Any],
) -> Path:
    """Write the four files and the manifest, and return the manifest path."""
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = {name: output_dir / filename for name, filename in FILES.items()}

    geo = admin_units.assign(
        admin_id=admin_id(admin_units["admin_code"]),
        province_id=admin_id(admin_units["province_code"]),
    )
    geo = geo[["admin_id", "admin_name", "admin_code", "province_id", "province_name", "geometry"]]
    paths["admin_units"].unlink(missing_ok=True)
    geo.to_file(paths["admin_units"], driver="GeoJSON", COORDINATE_PRECISION=6)

    population.assign(admin_id=admin_id(population["admin_code"]))[
        ["admin_id", "year", "age_band", "population", "source"]
    ].to_csv(paths["population"], index=False)
    mortality.assign(admin_id=admin_id(mortality["admin_code"]))[
        ["admin_id", "year", "age_band", "endpoint", "rate_per_person", "deaths", "source"]
    ].to_csv(paths["mortality"], index=False)
    shutil.copyfile(KOREAN_CRFS, paths["crfs"])

    manifest: dict[str, Any] = {
        "schema": SCHEMA,
        "producer": producer(),
        "created_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "region": REGION,
        "country_iso3": COUNTRY,
        "admin_level": "district",
        "admin_level_local": (
            "2021 시군구 (Statistics Korea codes), the 229 KOSIS units: a city with "
            "non-autonomous gu (구) is one admin unit, as KOSIS projects its population"
        ),
        "parent_levels": ["province"],
        "path_resolution": "relative_to_this_manifest",
        "files": {name: _entry(path) for name, path in paths.items()},
        "admin_units": int(len(geo)),
        "age_bands": list(AGE_BANDS),
        "population_years": sorted(int(year) for year in population["year"].unique()),
        "mortality_years": sorted(int(year) for year in mortality["year"].unique()),
        "endpoints": sorted(mortality["endpoint"].unique().tolist()),
        "notes": [
            "Population is KOSIS resident registration (year end) through the last historical "
            "year and the KOSIS district projection after it.",
            "Admin units KOSIS does not project by district (전라남도, 세종) keep their last "
            "registered share of their province in each age band, times KOSIS's province "
            "projection. Their rows say so in `source`.",
            "Baseline mortality rates are all-cause deaths by residence over KOSIS's own "
            "denominators, through the last registered year.",
            "After the last registered year, each admin unit and age band's baseline mortality "
            "rate is its last registered rate times the change in Korea's death rate for that "
            "band in the UN's World Population Prospects 2024 (medium variant). These rows "
            "have no deaths, and their `source` says so.",
            "Population stops at the last year of KOSIS's district projection. APHIAM carries "
            "it on with GCAM's population.",
            "crfs.csv holds Korean sensitivity CRFs (three from Korean cohort studies and the "
            "WHO HRAPIE / Hoek et al. 2013 coefficient) beside APHIAM's own.",
        ],
        "harmonization": report,
        "citations": CITATIONS,
        "sources": [
            {
                "name": "KOSIS (Statistics Korea)",
                "tables": ["DT_1B04006", "DT_1B80A18", "DT_1BPB002E", "DT_1BPB001"],
                "url": "https://kosis.kr/openapi/",
            },
            {"name": "admdongkor 2021-10-01 행정동 boundaries", "url": URL, "license": LICENSE},
            {
                "name": "UN World Population Prospects 2024 (medium variant), Korea's deaths "
                "and population by age, as death rates by age band",
                "files": [wpp.BASE_URL + filename for filename, _ in wpp.FILES.values()],
                "license": wpp.LICENSE,
            },
        ],
    }
    manifest_path = output_dir / "manifest.json"
    partial = manifest_path.with_suffix(".json.part")
    partial.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    partial.replace(manifest_path)
    return manifest_path
