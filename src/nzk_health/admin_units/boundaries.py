"""The admin units of Korea's health baseline: 2021 districts from the 행정동 boundary map.

The 행정동 map (vuski/admdongkor, 2021-10-01, drawn from Statistics Korea's SGIS) gives
every 행정동 two codes. The first five digits of ``adm_cd`` are the Statistics Korea
(KOSTAT) district code that KOSIS mortality and projection tables use (종로구 = 11010).
``sgg`` is the Ministry of the Interior (MOIS) code of the resident-population table
(종로구 = 11110). The same five digits name different districts in the two systems
(11110 is 노원구 to KOSTAT), so every join goes through :func:`crosswalk`, never through a
bare code.

An admin unit is a district, except that a city with non-autonomous gu (구), such as 수원시 or
창원시, is one admin unit, because KOSIS projects those cities' population as a whole, not by
gu.

Reads: the pinned 행정동 GeoJSON, downloaded once into ``data/raw/boundaries/``.
Writes: ``data/raw/boundaries/HangJeongDong_ver_20211001.geojson`` (the download only).
Decisions: health-A1 (admin-units-229-with-cities-whole), health-A2 (boundary-map-2021-10-01).
"""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path
import shutil
from urllib.request import Request, urlopen

import geopandas as gpd
import pandas as pd

from nzk_health.config.paths import BOUNDARY_RAW_DIR
from nzk_health.run.provenance import user_agent

# Pinned to the commit whose file has SHA256. The file on master changed twice in 2026.
URL = (
    "https://raw.githubusercontent.com/vuski/admdongkor/"
    "7360288277dfd12d74e54b959c59bdd66f852e3a/ver20211001/HangJeongDong_ver_20211001.geojson"
)
SHA256 = "311dc4d177f8917c6e40f9ffed05177cb15e84e278f3ecfc268043f9a23cfa82"
FILENAME = "HangJeongDong_ver_20211001.geojson"
LICENSE = "CC BY 4.0 (vuski/admdongkor), from Statistics Korea SGIS (KOGL Type 1)"


class BoundaryError(ValueError):
    """The boundary file is not the pinned one, or its codes do not line up."""


def file_sha256(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(raw_dir: Path = BOUNDARY_RAW_DIR) -> Path:
    """The pinned 행정동 GeoJSON, downloaded once and checked against its SHA-256."""
    path = raw_dir / FILENAME
    if not path.exists():
        raw_dir.mkdir(parents=True, exist_ok=True)
        partial = path.with_suffix(".part")
        request = Request(URL, headers={"User-Agent": f"{user_agent()} (academic research)"})
        with urlopen(request, timeout=120) as response, partial.open("wb") as output:
            shutil.copyfileobj(response, output, length=1024 * 1024)
        partial.replace(path)
    actual = file_sha256(path)
    if actual != SHA256:
        raise BoundaryError(f"{path} has SHA-256 {actual}, not the pinned {SHA256}")
    return path


def admin_code_of(code: str) -> str:
    """The admin unit of a district code: a gu's code is its city's with the last digit set to
    0 (31011 → 31010), and any other district is its own admin unit."""
    return code if code.endswith("0") else code[:4] + "0"


def read_dong(path: Path) -> gpd.GeoDataFrame:
    """One row per 행정동 with its KOSTAT and MOIS district codes and its admin unit."""
    dong = gpd.read_file(path)
    missing = {"adm_cd", "sgg", "sidonm", "sggnm", "geometry"} - set(dong.columns)
    if missing:
        raise BoundaryError(f"{path.name} lacks {sorted(missing)}")
    table = gpd.GeoDataFrame(
        {
            "kostat": dong["adm_cd"].astype(str).str[:5],
            "mois": dong["sgg"].astype(str),
            "province_name": dong["sidonm"].astype(str),
            "district_name": dong["sggnm"].astype(str).str.replace(" ", ""),
        },
        geometry=dong.geometry,
        crs=dong.crs or "EPSG:4326",
    )
    table["admin_code"] = table["kostat"].map(admin_code_of)
    return table.to_crs("EPSG:4326")


def _unit_name(district_name: str, is_gu: bool) -> str:
    if not is_gu:
        return district_name
    city, separator, _ = district_name.partition("시")
    if not separator:
        raise BoundaryError(f"{district_name} is a gu with no city name before it")
    return city + "시"


def admin_units(dong: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """The districts dissolved from the 행정동, one row per admin unit, cities with gu whole."""
    names = dong.drop(columns="geometry").drop_duplicates("kostat").copy()
    names["is_gu"] = names["kostat"] != names["admin_code"]
    names["admin_name"] = [
        _unit_name(name, is_gu) for name, is_gu in zip(names["district_name"], names["is_gu"])
    ]
    per_unit = names.groupby("admin_code").agg(
        admin_name=("admin_name", "first"),
        name_count=("admin_name", "nunique"),
        province_name=("province_name", "first"),
    )
    if (per_unit["name_count"] > 1).any():
        raise BoundaryError(
            f"admin units with more than one name: {per_unit[per_unit.name_count > 1]}"
        )
    dissolved = dong[["admin_code", "geometry"]].dissolve(by="admin_code")
    units = dissolved.join(per_unit).reset_index()
    units["province_code"] = units["admin_code"].str[:2]
    return units[
        ["admin_code", "admin_name", "province_code", "province_name", "geometry"]
    ].sort_values("admin_code", ignore_index=True)


def crosswalk(dong: gpd.GeoDataFrame) -> pd.DataFrame:
    """``system, code, admin_code, city_gu`` for every KOSTAT and MOIS district code in the 2021
    map.

    ``city_gu`` marks the gu of a city with non-autonomous gu, whose rows sum to the city's own
    row.

    Each gu of a city also gives its city's MOIS code (41111 → 41110), so a table that
    reports the city as a whole lands on the same admin unit as one that reports its gu. Only
    those gu: MOIS codes of other districts often end in a non-zero digit (광진구 = 11215).
    """
    pairs = dong[["kostat", "mois", "admin_code"]].drop_duplicates()
    pairs["city_gu"] = pairs["kostat"] != pairs["admin_code"]
    city_gu = pairs[pairs["city_gu"]]
    rows = [
        pairs[["kostat", "admin_code", "city_gu"]].rename(columns={"kostat": "code"}),
        pairs[["admin_code"]].assign(code=pairs["admin_code"], city_gu=False),
        pairs[["mois", "admin_code", "city_gu"]].rename(columns={"mois": "code"}),
        city_gu[["admin_code"]].assign(code=city_gu["mois"].map(admin_code_of), city_gu=False),
    ]
    for frame, system in zip(rows, ("kostat", "kostat", "mois", "mois")):
        frame["system"] = system
    table = pd.concat(rows, ignore_index=True).drop_duplicates()
    clashes = table.groupby(["system", "code"])[["admin_code", "city_gu"]].nunique().max(axis=1)
    if (clashes > 1).any():
        raise BoundaryError(f"codes with two meanings: {clashes[clashes > 1].index.tolist()}")
    return table[["system", "code", "admin_code", "city_gu"]].sort_values(
        ["system", "code"], ignore_index=True
    )
