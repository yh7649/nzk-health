from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from nzk_health.health_baseline import tables
from nzk_health.health_baseline.tables import (
    AGE_BANDS,
    END_YEAR,
    HISTORICAL_YEARS,
    PROJECTED_YEARS,
    HealthBaselineError,
)
from nzk_health.scrape.kosis import DATASETS


def _grid(codes: list[str], years: tuple[int, ...], value: float, source: str) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {"admin_code": c, "year": y, "age_band": a, "population": value, "source": source}
            for c in codes
            for y in years
            for a in AGE_BANDS
        ]
    )


def _province(name: str, value: float) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {"province_name": name, "year": y, "age_band": a, "population": value}
            for y in PROJECTED_YEARS
            for a in AGE_BANDS
        ]
    )


def test_population_scales_unprojected_admin_units_by_their_province(
    admin_units: pd.DataFrame,
) -> None:
    codes = admin_units["admin_code"].tolist()
    jeonnam = admin_units.loc[admin_units["province_name"].eq("전라남도"), "admin_code"].tolist()
    registered = _grid(codes, HISTORICAL_YEARS, 10.0, "registered")
    projected = _grid([c for c in codes if c not in jeonnam], PROJECTED_YEARS, 12.0, "projected")
    table, unprojected = tables.population_table(
        registered, projected, admin_units, _province("전라남도", 30.0)
    )
    assert unprojected == jeonnam
    scaled = table.loc[table["admin_code"].isin(jeonnam) & table["year"].eq(2030)]
    # The only 전라남도 admin unit holds the whole province, so it takes the projection itself.
    assert scaled["population"].eq(30.0).all()
    assert scaled["source"].eq(f"province_projected_{HISTORICAL_YEARS[-1]}_share").all()


def test_population_splits_a_province_by_last_registered_shares(
    admin_units: pd.DataFrame,
) -> None:
    codes = admin_units["admin_code"].tolist()
    gyeonggi = admin_units.loc[admin_units["province_name"].eq("경기도"), "admin_code"].tolist()
    gangwon = admin_units.loc[admin_units["province_name"].eq("강원도"), "admin_code"].tolist()
    units = admin_units.assign(
        province_name=admin_units["province_name"].replace("강원도", "경기도")
    )
    registered = _grid(codes, HISTORICAL_YEARS, 10.0, "registered")
    registered.loc[registered["admin_code"].isin(gangwon), "population"] = 30.0
    unprojected = gyeonggi + gangwon
    scaled = tables.scaled_by_province(registered, unprojected, units, _province("경기도", 100.0))
    by_unit = scaled.loc[scaled["year"].eq(2042)].groupby("admin_code")["population"].first()
    assert by_unit[gyeonggi[0]] == 25.0
    assert by_unit[gangwon[0]] == 75.0


def test_population_refuses_a_province_kosis_projects_only_in_part(
    admin_units: pd.DataFrame,
) -> None:
    codes = admin_units["admin_code"].tolist()
    units = admin_units.assign(province_name="전라남도")
    registered = _grid(codes, HISTORICAL_YEARS, 10.0, "registered")
    with pytest.raises(HealthBaselineError, match="only part of"):
        tables.scaled_by_province(registered, codes[-1:], units, _province("전라남도", 30.0))


def test_population_refuses_a_missing_age_band(admin_units: pd.DataFrame) -> None:
    codes = admin_units["admin_code"].tolist()
    registered = _grid(codes, HISTORICAL_YEARS, 10.0, "registered")
    projected = _grid(codes, PROJECTED_YEARS, 12.0, "projected").iloc[1:]
    with pytest.raises(HealthBaselineError, match="lacks 1 admin unit-year-ages"):
        tables.population_table(registered, projected, admin_units, _province("전라남도", 1.0))


def test_mortality_rates_are_per_person_and_cover_every_admin_unit(
    tmp_path: Path, crosswalk: pd.DataFrame, admin_units: pd.DataFrame
) -> None:
    kostat = {"11010": "종로구", "31010": "수원시", "32310": "홍천군", "36310": "담양군"}
    rows = [
        {
            "district_code": code,
            "district_name": name,
            "geography_level": "district",
            "year": year,
            "sex_code": 0,
            "age_band": band,
            "deaths": 2,
            "mortality_rate_per_100k": 200.0,
        }
        for code, name in [("00", "전국"), *kostat.items()]
        for year in HISTORICAL_YEARS
        for band in AGE_BANDS
    ]
    for row in rows:
        if row["district_code"] == "00":
            row["geography_level"] = "national"
            row["deaths"] = 8
    path = tmp_path / "age_mortality.csv"
    pd.DataFrame(rows).to_csv(path, index=False)
    mortality, report = tables.mortality_table(path, crosswalk, admin_units)
    assert mortality["rate_per_person"].eq(0.002).all()
    assert mortality["endpoint"].eq("all_cause").all()
    assert report["share_of_national_deaths_minus_one"][2021] == 0.0
    assert mortality["source"].eq("registered").all()


def test_projected_population_years_follow_the_district_projection() -> None:
    assert PROJECTED_YEARS[0] == HISTORICAL_YEARS[-1] + 1
    assert PROJECTED_YEARS[-1] == DATASETS["population-projection-age"].last_year


def _registered_mortality(codes: list[str], rate: float) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "admin_code": c,
                "year": y,
                "age_band": a,
                "endpoint": "all_cause",
                "deaths": 3.0,
                "rate_per_person": rate,
                "source": "registered",
            }
            for c in codes
            for y in HISTORICAL_YEARS
            for a in AGE_BANDS
        ]
    )


def _wpp(last_year: int) -> pd.DataFrame:
    """A national death rate that falls by 1% a year from 0.01, the same in every band."""
    return pd.DataFrame(
        [
            {"year": y, "age_band": a, "rate_per_person": 0.01 * 0.99 ** (y - 2024)}
            for y in range(2024, last_year + 1)
            for a in AGE_BANDS
        ]
    )


def test_mortality_after_the_last_registered_year_follows_wpp(
    admin_units: pd.DataFrame,
) -> None:
    codes = admin_units["admin_code"].tolist()
    registered = _registered_mortality(codes, 0.002)
    scaled = tables.scaled_by_wpp(registered, _wpp(END_YEAR))
    assert sorted(scaled["year"].unique()) == list(range(HISTORICAL_YEARS[-1] + 1, END_YEAR + 1))
    assert len(scaled) == len(codes) * len(AGE_BANDS) * (END_YEAR - HISTORICAL_YEARS[-1])
    by_year = scaled.groupby("year")["rate_per_person"].first()
    assert by_year[2025] == pytest.approx(0.002 * 0.99)
    assert by_year[2100] == pytest.approx(0.002 * 0.99**76)
    assert scaled["deaths"].isna().all()
    assert scaled["source"].eq(f"wpp2024_scaled_{HISTORICAL_YEARS[-1]}_rate").all()
    assert list(scaled.columns) == list(registered.columns)


def test_mortality_follows_each_bands_own_wpp_change(admin_units: pd.DataFrame) -> None:
    codes = admin_units["admin_code"].tolist()
    wpp = _wpp(2030)
    wpp.loc[wpp["age_band"].eq("80+") & wpp["year"].eq(2030), "rate_per_person"] *= 2
    scaled = tables.scaled_by_wpp(_registered_mortality(codes, 0.05), wpp, end_year=2030)
    last = scaled.loc[scaled["year"].eq(2030)].groupby("age_band")["rate_per_person"].first()
    assert last["80+"] == pytest.approx(2 * last["75-79"])


def test_mortality_stops_at_the_end_year_asked_for(admin_units: pd.DataFrame) -> None:
    codes = admin_units["admin_code"].tolist()
    registered = _registered_mortality(codes, 0.002)
    assert tables.scaled_by_wpp(registered, _wpp(2100), end_year=2050)["year"].max() == 2050
    assert tables.scaled_by_wpp(registered, _wpp(2100), end_year=2024).empty
    with pytest.raises(HealthBaselineError, match="lack"):
        tables.scaled_by_wpp(registered, _wpp(2060), end_year=2070)
    with pytest.raises(HealthBaselineError, match="before"):
        tables.scaled_by_wpp(registered, _wpp(2100), end_year=2020)
