"""Assign KOSIS district rows of any year to the 2021 admin units (boundary harmonization).

KOSIS tables report districts as they were each year, in two code systems (see
``boundaries``), and KOSIS revises codes over time. :func:`assign_admin_units` tries these
for each row, in order:

1. A district whose code moved or whose name changed, or that KOSIS codes with other than
   five digits (:data:`MOVED`).
2. The 2021 crosswalk, after undoing the MOIS province renumbering KOSIS applies to every
   year (강원 42 → 51 in 2023, 전북 45 → 52 in 2024).
3. A non-autonomous gu (구) of a city, onto its city.
4. The same district name in the same province. This covers KOSTAT's 2024 renumbering of
   every county (gun, 군), such as 담양군 36310 → 36510.

A row may stay unassigned only if it is empty, since KOSIS keeps abolished districts as rows
of zeros, or if it is one of the whole-province or whole-city rows in :data:`AGGREGATE_ROWS`.
:func:`harmonize` refuses a non-empty unassigned row, a non-empty row whose code is not five
digits and is not listed, and two different districts landing on one admin unit. It keeps a
city's own row over the rows of its gu.

Reads: the normalized KOSIS rows, the crosswalk and the admin units from ``boundaries.py``.
Writes: nothing (returns the assigned rows and a report for the manifest).
Decisions: health-A3 (boundary-harmonization-rules).
"""

from __future__ import annotations

import pandas as pd

from nzk_health.admin_units.boundaries import admin_code_of

# (system, code) → admin unit, for districts the 2021 crosswalk cannot reach by code or name.
MOVED = {
    ("kostat", "23030"): "23090",  # 인천 남구, renamed 미추홀구 in 2018
    ("mois", "28170"): "23090",
    ("kostat", "22520"): "37310",  # 군위군, moved from 경상북도 to 대구 in 2023
    ("mois", "27720"): "37310",
    # DT_1BPB002E codes 광주's five gu with seven digits, its whole-city code 1224 followed by
    # the gu's own three. Their names match the 2021 admin units 24010 to 24050.
    ("kostat", "1224010"): "24010",  # 동구
    ("kostat", "1224020"): "24020",  # 서구
    ("kostat", "1224030"): "24030",  # 남구
    ("kostat", "1224040"): "24040",  # 북구
    ("kostat", "1224050"): "24050",  # 광산구
}

# (system, code) of rows that total a whole province or city at the district level. Each one
# is dropped, because the admin units it totals come in their own rows. The build of
# 2026-12-11 checked that each equals those rows in every year and age band.
AGGREGATE_ROWS = {
    ("mois", "36"): "세종 in DT_1B04006, equal to its district row 36110",
    ("kostat", "29"): "세종 in DT_1B80A18, equal to its district row 29010",
    ("kostat", "1224"): "광주 in DT_1BPB002E, equal to the sum of its gu 1224010 to 1224050",
}

# KOSIS reports MOIS codes in today's provinces for every year, but the 2021 map has the old
# ones.
MOIS_PROVINCE_RENUMBERED = {"51": "42", "52": "45"}

# MOIS province → KOSTAT province, for matching by name.
MOIS_TO_KOSTAT_PROVINCE = {
    "11": "11", "26": "21", "27": "22", "28": "23", "29": "24", "30": "25", "31": "26",
    "36": "29", "41": "31", "42": "32", "43": "33", "44": "34", "45": "35", "46": "36",
    "47": "37", "48": "38", "50": "39",
}  # fmt: skip


class HarmonizationError(ValueError):
    """A KOSIS row with data has no admin unit, or two districts land on one admin unit."""


def _normalize(system: str, code: str) -> str:
    if system == "mois" and code[:2] in MOIS_PROVINCE_RENUMBERED:
        return MOIS_PROVINCE_RENUMBERED[code[:2]] + code[2:]
    return code


def _province(system: str, code: str) -> str | None:
    return code[:2] if system == "kostat" else MOIS_TO_KOSTAT_PROVINCE.get(code[:2])


def assign_admin_units(
    districts: pd.DataFrame, system: str, crosswalk: pd.DataFrame, admin_units: pd.DataFrame
) -> pd.DataFrame:
    """Add ``admin_code``, ``assigned_by`` and ``city_gu`` to unique district rows."""
    system_rows = crosswalk.loc[crosswalk["system"] == system].set_index("code")
    known = system_rows["admin_code"].to_dict()
    gu = system_rows["city_gu"].to_dict()
    by_name = {
        (province, name): code
        for code, province, name in zip(
            admin_units["admin_code"], admin_units["province_code"], admin_units["admin_name"]
        )
    }
    assigned = []
    for code, name in zip(districts["district_code"], districts["district_name"]):
        normalized = _normalize(system, code)
        admin_code, how, city_gu = None, None, False
        if (system, code) in MOVED:
            admin_code, how = MOVED[(system, code)], "moved"
        elif normalized in known:
            admin_code, how, city_gu = known[normalized], "code", gu[normalized]
        elif admin_code_of(normalized) in known and not normalized.endswith("0"):
            admin_code, how, city_gu = known[admin_code_of(normalized)], "city_of_gu", True
        else:
            key = (_province(system, code), str(name).replace(" ", ""))
            if key in by_name:
                admin_code, how = by_name[key], "name"
        assigned.append((admin_code, how, city_gu))
    out = districts.copy()
    out["admin_code"] = [admin_code for admin_code, _, _ in assigned]
    out["assigned_by"] = [how for _, how, _ in assigned]
    out["city_gu"] = [city_gu for _, _, city_gu in assigned]
    return out


def harmonize(
    table: pd.DataFrame,
    system: str,
    crosswalk: pd.DataFrame,
    admin_units: pd.DataFrame,
    *,
    value: str,
) -> tuple[pd.DataFrame, dict[str, object]]:
    """Rows of ``table`` (one KOSIS geography × year × age) assigned to admin units.

    ``value`` is the column whose emptiness marks an abolished district. Returns the rows
    with ``admin_code`` and the source ``district_code`` they came from, and a report of what was
    dropped and how each district was assigned.
    """
    rows = table.loc[table["geography_level"].isin(["district", "district_equivalent"])].drop(
        columns="unit", errors="ignore"
    )
    aggregate = rows["district_code"].isin(
        [code for listed, code in AGGREGATE_ROWS if listed == system]
    )
    aggregates = sorted(rows.loc[aggregate, "district_code"].unique())
    rows = rows.loc[~aggregate]
    # A district-year is filled if any of its values is not blank or zero. dropna=False keeps
    # rows with a blank code or year in a group of their own, so a blank-code row with data
    # reaches the five-digit check below instead of being dropped as abolished.
    amount = pd.to_numeric(rows[value], errors="coerce").fillna(0).abs()
    filled = (
        amount.groupby([rows["district_code"], rows["year"]], dropna=False).transform("sum") > 0
    )
    empty = rows.loc[~filled, ["district_code", "year"]].drop_duplicates()
    rows = rows.loc[filled]
    odd = rows.loc[
        (rows["district_code"].str.len() != 5)
        & ~rows["district_code"].map(lambda code: (system, code) in MOVED),
        ["district_code", "district_name"],
    ].drop_duplicates()
    if len(odd):
        raise HarmonizationError(
            f"{system} rows with data whose code is not five digits and is not in MOVED or "
            f"AGGREGATE_ROWS: {odd.values.tolist()}"
        )
    districts = rows[["district_code", "district_name"]].drop_duplicates()
    assigned = assign_admin_units(districts, system, crosswalk, admin_units)
    unassigned = assigned.loc[assigned["admin_code"].isna()]
    if not unassigned.empty:
        raise HarmonizationError(
            f"{system} districts with data and no 2021 admin unit: "
            f"{unassigned[['district_code', 'district_name']].values.tolist()}"
        )
    rows = rows.merge(assigned, on=["district_code", "district_name"], how="left")

    # A city reported whole wins over the rows of its gu in the same year.
    sources = rows.groupby(["admin_code", "year"])["district_code"].agg(lambda c: sorted(set(c)))
    has_whole = rows.loc[~rows["city_gu"]].groupby(["admin_code", "year"]).size()
    keep = ~rows["city_gu"] | ~rows.set_index(["admin_code", "year"]).index.isin(has_whole.index)
    rows = rows.loc[keep]
    crowded = rows.loc[~rows["city_gu"]].groupby(["admin_code", "year"])["district_code"].nunique()
    if (crowded > 1).any():
        raise HarmonizationError(
            f"two {system} districts with data land on one admin unit: "
            f"{sources[crowded[crowded > 1].index].to_dict()}"
        )
    from_gu = rows.loc[rows["city_gu"], ["admin_code", "year"]].drop_duplicates()
    report = {
        "abolished_district_years_dropped": len(empty),
        "aggregate_rows_dropped": aggregates,
        "districts_assigned_by": assigned["assigned_by"].value_counts().sort_index().to_dict(),
        "admin_unit_years_summed_from_gu": sorted(
            f"{code}:{year}" for code, year in zip(from_gu["admin_code"], from_gu["year"])
        ),
    }
    return rows.drop(columns=["assigned_by", "city_gu"]), report
