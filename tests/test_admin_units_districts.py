from __future__ import annotations

import pandas as pd
import pytest

from nzk_health.admin_units.districts import HarmonizationError, assign_admin_units, harmonize


def test_assign_admin_units_by_code_province_renumbering_city_and_name(
    crosswalk: pd.DataFrame, admin_units: pd.DataFrame
) -> None:
    districts = pd.DataFrame(
        {
            "district_code": ["51720", "41111", "36510", "31012"],
            "district_name": ["홍천군", "장안구", "담양군", "권선구"],
        }
    )
    mois = assign_admin_units(districts.iloc[:2], "mois", crosswalk, admin_units)
    assert mois["admin_code"].tolist() == ["32310", "31010"]
    assert mois["assigned_by"].tolist() == ["code", "code"]
    assert mois["city_gu"].tolist() == [False, True]
    kostat = assign_admin_units(districts.iloc[2:], "kostat", crosswalk, admin_units)
    # KOSTAT renumbered every county (gun) in 2024 (담양군 36310 → 36510): matched by name.
    assert kostat["admin_code"].tolist() == ["36310", "31010"]
    assert kostat["assigned_by"].tolist() == ["name", "code"]


def _population(rows: list[tuple[str | None, str, int, float | None]]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "district_code": code,
                "district_name": name,
                "geography_level": "district",
                "year": year,
                "age_band": "0-4",
                "population": value,
            }
            for code, name, year, value in rows
        ]
    )


def test_harmonize_prefers_the_city_row_and_drops_abolished_districts(
    crosswalk: pd.DataFrame, admin_units: pd.DataFrame
) -> None:
    table = _population(
        [
            ("41110", "수원시", 2021, 30.0),
            ("41111", "장안구", 2021, 10.0),
            ("41113", "권선구", 2021, 20.0),
            ("11110", "종로구", 2021, 5.0),
            ("99990", "폐지구", 2021, 0.0),
        ]
    )
    rows, report = harmonize(table, "mois", crosswalk, admin_units, value="population")
    assert sorted(zip(rows["admin_code"], rows["population"])) == [
        ("11010", 5.0),
        ("31010", 30.0),
    ]
    assert report["abolished_district_years_dropped"] == 1
    assert report["admin_unit_years_summed_from_gu"] == []


def test_harmonize_drops_a_district_year_only_when_all_its_values_are_blank_or_zero(
    crosswalk: pd.DataFrame, admin_units: pd.DataFrame
) -> None:
    table = _population(
        [
            ("11110", "종로구", 2021, None),  # one blank and one value: both rows stay
            ("11110", "종로구", 2021, 5.0),
            ("11110", "종로구", 2022, None),  # blank and zero: abolished
            ("11110", "종로구", 2022, 0.0),
            ("11110", "종로구", 2023, -3.0),  # values that cancel out still count
            ("11110", "종로구", 2023, 3.0),
        ]
    )
    rows, report = harmonize(table, "mois", crosswalk, admin_units, value="population")
    assert rows["year"].tolist() == [2021, 2021, 2023, 2023]
    assert rows["population"].tolist()[1:] == [5.0, -3.0, 3.0]
    assert report["abolished_district_years_dropped"] == 1


def test_harmonize_refuses_a_blank_code_with_data_and_drops_an_empty_one(
    crosswalk: pd.DataFrame, admin_units: pd.DataFrame
) -> None:
    # A blank district code is read back from the CSV as missing. With data, the row must
    # stop harmonize rather than be dropped as an abolished district-year.
    with_data = _population([(None, "이름없음", 2021, 7.0), ("11110", "종로구", 2021, 5.0)])
    with pytest.raises(HarmonizationError, match="rows with data whose code is not five digits"):
        harmonize(with_data, "mois", crosswalk, admin_units, value="population")
    empty = _population([(None, "이름없음", 2021, 0.0), ("11110", "종로구", 2021, 5.0)])
    rows, report = harmonize(empty, "mois", crosswalk, admin_units, value="population")
    assert rows["district_code"].tolist() == ["11110"]
    assert report["abolished_district_years_dropped"] == 1


def test_harmonize_sums_gu_when_the_city_is_not_reported(
    crosswalk: pd.DataFrame, admin_units: pd.DataFrame
) -> None:
    table = _population([("41111", "장안구", 2021, 10.0), ("41113", "권선구", 2021, 20.0)])
    rows, report = harmonize(table, "mois", crosswalk, admin_units, value="population")
    assert rows["population"].sum() == 30.0
    assert report["admin_unit_years_summed_from_gu"] == ["31010:2021"]


def test_harmonize_refuses_a_district_with_data_and_no_admin_unit(
    crosswalk: pd.DataFrame, admin_units: pd.DataFrame
) -> None:
    table = _population([("99990", "어딘가", 2021, 3.0)])
    with pytest.raises(HarmonizationError, match="no 2021 admin unit"):
        harmonize(table, "mois", crosswalk, admin_units, value="population")


def test_harmonize_drops_listed_aggregates_and_maps_seven_digit_gu(
    crosswalk: pd.DataFrame, admin_units: pd.DataFrame
) -> None:
    table = _population([("1224", "광주광역시", 2030, 9.0), ("1101053", "종로구", 2030, 9.0)])
    with pytest.raises(HarmonizationError, match="not five digits"):
        harmonize(table, "kostat", crosswalk, admin_units, value="population")
    table = _population([("1224", "광주광역시", 2030, 9.0), ("11010", "종로구", 2030, 4.0)])
    rows, report = harmonize(table, "kostat", crosswalk, admin_units, value="population")
    assert rows["admin_code"].tolist() == ["11010"]
    assert report["aggregate_rows_dropped"] == ["1224"]


def test_harmonize_refuses_an_unlisted_short_code_with_data(
    crosswalk: pd.DataFrame, admin_units: pd.DataFrame
) -> None:
    table = _population([("29", "세종특별자치시", 2021, 3.0), ("11110", "종로구", 2021, 1.0)])
    # MOIS 29 is 광주, not 세종, so it is not one of the listed aggregates.
    with pytest.raises(HarmonizationError, match="not five digits"):
        harmonize(table, "mois", crosswalk, admin_units, value="population")
