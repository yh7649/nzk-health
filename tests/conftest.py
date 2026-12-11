"""Shared test builders: a small 행정동 map, its admin units and its crosswalk."""

from __future__ import annotations

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import box

from nzk_health.admin_units import boundaries


@pytest.fixture
def dong() -> gpd.GeoDataFrame:
    """A small 행정동 map: a plain district, a city with two non-autonomous gu and two counties,
    one 행정동 each."""
    rows = [
        # KOSTAT adm_cd, MOIS sgg, province, district name
        ("1101053", "11110", "서울특별시", "종로구"),
        ("3101151", "41111", "경기도", "수원시장안구"),
        ("3101251", "41113", "경기도", "수원시권선구"),
        ("3631025", "46710", "전라남도", "담양군"),
        ("3231025", "42720", "강원도", "홍천군"),
    ]
    frame = pd.DataFrame(rows, columns=["adm_cd", "sgg", "sidonm", "sggnm"])
    geometry = [box(i, 0, i + 1, 1) for i in range(len(frame))]
    source = gpd.GeoDataFrame(frame, geometry=geometry, crs="EPSG:4326")
    table = gpd.GeoDataFrame(
        {
            "kostat": source["adm_cd"].str[:5],
            "mois": source["sgg"],
            "province_name": source["sidonm"],
            "district_name": source["sggnm"],
        },
        geometry=source.geometry,
        crs="EPSG:4326",
    )
    table["admin_code"] = table["kostat"].map(boundaries.admin_code_of)
    return table


@pytest.fixture
def admin_units(dong: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    return boundaries.admin_units(dong)


@pytest.fixture
def crosswalk(dong: gpd.GeoDataFrame) -> pd.DataFrame:
    return boundaries.crosswalk(dong)
