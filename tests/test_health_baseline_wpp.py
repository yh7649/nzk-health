from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from nzk_health.config.paths import WPP_RAW_DIR
from nzk_health.health_baseline import wpp
from nzk_health.health_baseline.tables import AGE_BANDS, END_YEAR, HISTORICAL_YEARS


def _wpp_csv(path: Path, value: str, ages: list[int], amount: float) -> Path:
    """A WPP-shaped file: Korea and one other country, 2024 and 2025, in thousands."""
    rows = [
        {
            "SortOrder": 1,
            "LocID": 410,
            "ISO3_code": iso3,
            "Location": "x",
            "Variant": "Medium",
            "Time": year,
            "AgeGrp": str(age),
            "AgeGrpStart": age,
            value: amount * (2 if iso3 == "JPN" else 1),
        }
        for iso3 in ("KOR", "JPN")
        for year in (2024, 2025)
        for age in ages
    ]
    pd.DataFrame(rows).to_csv(path, index=False, compression="gzip")
    return path


def test_korea_death_rates_sum_wpp_ages_into_the_packages_bands(tmp_path: Path) -> None:
    deaths = _wpp_csv(tmp_path / "deaths.csv.gz", "DeathTotal", list(range(0, 101)), 0.001)
    population = _wpp_csv(tmp_path / "population.csv.gz", "PopTotal", list(range(0, 101, 5)), 1.0)
    table = wpp.korea_death_rates(deaths, population)
    assert list(table.columns) == list(wpp.COLUMNS)
    assert table["age_band"].tolist()[: len(AGE_BANDS)] == list(AGE_BANDS)
    band = table.set_index(["year", "age_band"])
    # 0-4: five single ages of one death each over 1,000 persons.
    assert band.loc[(2024, "0-4"), "deaths"] == 5
    assert band.loc[(2024, "0-4"), "population"] == 1000
    # 80+: ages 80 to 100+ (21 deaths) over the groups 80-84 to 100+ (5,000 persons).
    assert band.loc[(2025, "80+"), "deaths"] == 21
    assert band.loc[(2025, "80+"), "rate_per_person"] == pytest.approx(21 / 5000)


def test_korea_death_rates_do_not_depend_on_the_chunk_size(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    deaths = _wpp_csv(tmp_path / "deaths.csv.gz", "DeathTotal", list(range(0, 101)), 0.001)
    population = _wpp_csv(tmp_path / "population.csv.gz", "PopTotal", list(range(0, 101, 5)), 1.0)
    whole = wpp.korea_death_rates(deaths, population)
    # Seven rows at a time splits Korea's rows, and one chunk holds both countries.
    monkeypatch.setattr(wpp, "CHUNK_ROWS", 7)
    pd.testing.assert_frame_equal(wpp.korea_death_rates(deaths, population), whole)


def test_wpp_refuses_a_file_without_korea(tmp_path: Path) -> None:
    columns = ["ISO3_code", "Variant", "Time", "AgeGrpStart", "PopTotal"]
    header_only = tmp_path / "header_only.csv"
    pd.DataFrame(columns=columns).to_csv(header_only, index=False)
    japan_only = tmp_path / "japan_only.csv"
    pd.DataFrame([["JPN", "Medium", 2024, 0, 1.0]], columns=columns).to_csv(
        japan_only, index=False
    )
    for path in (header_only, japan_only):
        with pytest.raises(wpp.WppError, match="no rows for KOR"):
            wpp._korea(path, "PopTotal")


def test_wpp_refuses_a_table_that_skips_a_band() -> None:
    table = wpp.read_rates()
    with pytest.raises(wpp.WppError, match="each year and band once"):
        wpp.check_rates(table.iloc[1:])


def test_wpp_refuses_a_file_that_is_not_the_pinned_one(tmp_path: Path) -> None:
    for filename, _ in wpp.FILES.values():
        (tmp_path / filename).write_bytes(b"not the UN's file")
    with pytest.raises(wpp.WppError, match="not the pinned"):
        wpp.download(tmp_path)


def test_packaged_rates_cover_every_year_from_the_last_registered_to_the_end() -> None:
    table = wpp.read_rates()
    assert table["year"].min() <= HISTORICAL_YEARS[-1]
    assert table["year"].max() >= END_YEAR
    assert table["rate_per_person"].between(0, 1, inclusive="neither").all()


def test_packaged_rates_match_the_pinned_wpp_files() -> None:
    paths = [WPP_RAW_DIR / filename for filename, _ in wpp.FILES.values()]
    if not all(path.is_file() for path in paths):
        pytest.skip("the WPP 2024 files are not downloaded (nzk-health wpp-rates)")
    remade = wpp.korea_death_rates(*paths)
    pd.testing.assert_frame_equal(remade, wpp.read_rates())
