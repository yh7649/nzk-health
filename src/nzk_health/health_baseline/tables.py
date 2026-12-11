"""Population and all-cause baseline mortality rates by admin unit, age band and year.

Four KOSIS tables feed the health baseline.

- Resident population by single-year age (``DT_1B04006``, MOIS codes, year end), binned to
  five-year bands, for the historical years.
- Deaths and death rates by five-year age (``DT_1B80A18``, KOSTAT codes), for the historical
  years.
- Projected population by age (``DT_1BPB002E``, KOSTAT codes, 2022-2042), for the years after.
- Projected population by province and age (``DT_1BPB001``), for the provinces the district
  projection leaves out.

Population is the registered population through the last historical year, then projected. KOSIS
publishes no district projection for 전라남도 or 세종. Each of their admin units keeps its
last registered share of its province in each age band, times the medium scenario of the province projection for that band and year, and
``source`` says so on every such row. 세종 is one admin unit, so it takes its province
projection as it is. APHIAM uses this table only to split GCAM's national
population across admin units and ages. Each admin unit's share matters, not its level.

Reads: the normalized KOSIS tables under ``data/interim/kosis/``, and the crosswalk and the
admin units from ``admin_units/``.
Writes: nothing (returns the tables to ``run/cli.py``).
Decisions: health-P1 (population-years-2015-to-2042), health-P2 (registered-population-at-year-end),
health-P3 (unprojected-admin-units-scaled-by-province), health-P4 (population-source-registered),
health-P5 (five-year-age-bands-both-sexes), health-A4 (national-total-within-half-percent),
health-M1 (baseline-mortality-rates-from-kosis), health-M2 (single-year-mortality-rates).
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from nzk_health.admin_units.districts import harmonize

AGE_BANDS = tuple(f"{low}-{low + 4}" for low in range(0, 80, 5)) + ("80+",)
HISTORICAL_YEARS = tuple(range(2015, 2025))
PROJECTED_YEARS = tuple(range(HISTORICAL_YEARS[-1] + 1, 2043))
NATIONAL_TOLERANCE = 0.005


class HealthBaselineError(ValueError):
    """A table does not cover every admin unit, year and age band, or does not add up."""


def _read(path: Path, years: tuple[int, ...]) -> pd.DataFrame:
    table = pd.read_csv(path, dtype={"district_code": str}, low_memory=False)
    table = table.loc[
        table["sex_code"].eq(0) & table["year"].isin(years) & table["age_band"].isin(AGE_BANDS)
    ].copy()
    missing = sorted(set(years) - set(table["year"]))
    if missing:
        raise HealthBaselineError(f"{path.name} has no rows for {missing}")
    return table


def _complete(
    table: pd.DataFrame, admin_units: pd.DataFrame, years: tuple[int, ...], what: str
) -> None:
    expected = pd.MultiIndex.from_product(
        [admin_units["admin_code"], years, AGE_BANDS], names=["admin_code", "year", "age_band"]
    )
    present = pd.MultiIndex.from_frame(table[["admin_code", "year", "age_band"]])
    absent = expected.difference(present)
    if len(absent):
        raise HealthBaselineError(
            f"{what} lacks {len(absent)} admin unit-year-ages, e.g. {list(absent[:5])}"
        )
    if present.duplicated().any():
        raise HealthBaselineError(f"{what} repeats admin unit-year-ages")


def _check_national(
    admin_units_total: pd.Series, table: pd.DataFrame, column: str, what: str
) -> dict[int, float]:
    national = (
        table.loc[table["district_code"].eq("00")].groupby("year")[column].sum().astype(float)
    )
    gaps = {}
    for year, total in admin_units_total.items():
        if year in national and national[year] > 0:
            gaps[int(year)] = float(total / national[year] - 1)
    off = {year: gap for year, gap in gaps.items() if abs(gap) > NATIONAL_TOLERANCE}
    if off:
        raise HealthBaselineError(
            f"{what}: admin units do not add up to the national total: {off}"
        )
    return gaps


def registered_population(
    path: Path, crosswalk: pd.DataFrame, admin_units: pd.DataFrame
) -> tuple[pd.DataFrame, dict[str, object]]:
    table = _read(path, HISTORICAL_YEARS)
    rows, report = harmonize(table, "mois", crosswalk, admin_units, value="population")
    out = rows.groupby(["admin_code", "year", "age_band"], as_index=False)["population"].sum(
        min_count=1
    )
    if out["population"].isna().any():
        raise HealthBaselineError("registered population has suppressed cells")
    report["share_of_national_minus_one"] = _check_national(
        out.groupby("year")["population"].sum(), table, "population", "registered population"
    )
    out["source"] = "registered"
    return out, report


def projected_population(
    path: Path, crosswalk: pd.DataFrame, admin_units: pd.DataFrame
) -> tuple[pd.DataFrame, dict[str, object]]:
    table = _read(path, PROJECTED_YEARS)
    rows, report = harmonize(table, "kostat", crosswalk, admin_units, value="population_projected")
    out = (
        rows.groupby(["admin_code", "year", "age_band"], as_index=False)["population_projected"]
        .sum(min_count=1)
        .rename(columns={"population_projected": "population"})
    )
    if out["population"].isna().any():
        raise HealthBaselineError("projected population has suppressed cells")
    out["source"] = "projected"
    return out, report


def province_projection(path: Path) -> pd.DataFrame:
    """KOSIS's province projection by province name, year and age band, both sexes."""
    table = pd.read_csv(path, dtype={"province_code": str}, low_memory=False)
    table = table.loc[
        table["sex_code"].eq(0)
        & table["year"].isin(PROJECTED_YEARS)
        & table["age_band"].isin(AGE_BANDS)
    ]
    missing = sorted(set(PROJECTED_YEARS) - set(table["year"]))
    if missing:
        raise HealthBaselineError(f"{path.name} has no rows for {missing}")
    if table["population_projected"].isna().any():
        raise HealthBaselineError("province projection has suppressed cells")
    return table.rename(columns={"population_projected": "population"})[
        ["province_name", "year", "age_band", "population"]
    ]


def scaled_by_province(
    registered: pd.DataFrame,
    unprojected: list[str],
    admin_units: pd.DataFrame,
    province: pd.DataFrame,
) -> pd.DataFrame:
    """health-P3 (unprojected-admin-units-scaled-by-province): each admin unit's last
    registered share of its province in an age band, times the province projection."""
    units = admin_units[["admin_code", "province_name"]]
    names = sorted(units.loc[units["admin_code"].isin(unprojected), "province_name"].unique())
    partial = units.loc[
        units["province_name"].isin(names) & ~units["admin_code"].isin(unprojected)
    ]
    if len(partial):
        raise HealthBaselineError(
            f"KOSIS projects only part of {sorted(partial['province_name'].unique())}, "
            "so the province projection cannot be split by share"
        )
    # Province names match between the 행정동 map and KOSIS (전라남도, 세종특별자치시). Matching
    # by name avoids the two-digit codes, which KOSTAT and MOIS give to different provinces.
    absent = sorted(set(names) - set(province["province_name"]))
    if absent:
        raise HealthBaselineError(f"the province projection lacks {absent}")
    last = registered.loc[
        registered["year"].eq(HISTORICAL_YEARS[-1]) & registered["admin_code"].isin(unprojected)
    ].merge(units, on="admin_code")
    within = last.groupby(["province_name", "age_band"])["population"].transform("sum")
    if within.eq(0).any():
        raise HealthBaselineError("a province has no registered population in an age band")
    last["share"] = last["population"] / within
    out = last[["admin_code", "province_name", "age_band", "share"]].merge(
        province, on=["province_name", "age_band"]
    )
    out["population"] = out["share"] * out["population"]
    out["source"] = f"province_projected_{HISTORICAL_YEARS[-1]}_share"
    return out[["admin_code", "year", "age_band", "population", "source"]]


def population_table(
    registered: pd.DataFrame,
    projected: pd.DataFrame,
    admin_units: pd.DataFrame,
    province: pd.DataFrame,
) -> tuple[pd.DataFrame, list[str]]:
    """Historical years, then projected years. Admin units KOSIS does not project by district
    are scaled by its province projection."""
    unprojected = sorted(set(admin_units["admin_code"]) - set(projected["admin_code"]))
    scaled = scaled_by_province(registered, unprojected, admin_units, province)
    table = pd.concat([registered, projected, scaled], ignore_index=True)
    _complete(table, admin_units, HISTORICAL_YEARS + PROJECTED_YEARS, "population")
    return table.sort_values(["admin_code", "year", "age_band"], ignore_index=True), unprojected


def mortality_table(
    path: Path, crosswalk: pd.DataFrame, admin_units: pd.DataFrame
) -> tuple[pd.DataFrame, dict[str, object]]:
    """All-cause deaths and rates per person. A city reported only by its non-autonomous gu (구)
    pools them."""
    table = _read(path, HISTORICAL_YEARS)
    rows, report = harmonize(table, "kostat", crosswalk, admin_units, value="deaths")
    rows["deaths"] = pd.to_numeric(rows["deaths"], errors="coerce")
    rate = pd.to_numeric(rows["mortality_rate_per_100k"], errors="coerce") / 100_000
    rows["persons"] = rows["deaths"] / rate.where(rate > 0)
    pooled = rows.groupby(["admin_code", "year", "age_band"]).agg(
        deaths=("deaths", "sum"),
        persons=("persons", "sum"),
        sources=("district_code", "nunique"),
        rate=("mortality_rate_per_100k", "first"),
    )
    single = pooled["sources"].eq(1)
    pooled["rate_per_person"] = (pooled["deaths"] / pooled["persons"]).where(~single)
    pooled.loc[single, "rate_per_person"] = pd.to_numeric(pooled.loc[single, "rate"]) / 100_000
    out = pooled.reset_index()
    if out["rate_per_person"].isna().any():
        bad = out.loc[out["rate_per_person"].isna(), ["admin_code", "year", "age_band"]]
        raise HealthBaselineError(
            f"mortality rates missing for {len(bad)} rows, e.g. {bad.head()}"
        )
    report["share_of_national_deaths_minus_one"] = _check_national(
        out.groupby("year")["deaths"].sum(), table, "deaths", "deaths"
    )
    out["endpoint"] = "all_cause"
    out = out[["admin_code", "year", "age_band", "endpoint", "deaths", "rate_per_person"]]
    _complete(out, admin_units, HISTORICAL_YEARS, "mortality")
    return out.sort_values(["admin_code", "year", "age_band"], ignore_index=True), report
