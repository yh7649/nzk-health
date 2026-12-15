"""Download the four KOSIS tables the health baseline reads, and normalize each one.

The tables are resident population by single-year age (``DT_1B04006``), deaths and death
rates by five-year age (``DT_1B80A18``) and projected population by age (``DT_1BPB002E``),
all by district, and projected population by province and age (``DT_1BPB001``). KOSIS requires a free OpenAPI key, but only to download. Put it in
``KOSIS_API_KEY`` in the workspace's ``.env`` (or the environment). Tables already on disk are
reused without it. Raw annual JSON responses are kept as returned before the normalized CSV
files are built.

Reads: KOSIS OpenAPI responses, or the raw files already under ``data/raw/kosis/``.
Writes: ``data/raw/kosis/<table>/`` (one JSON per table and year),
``data/raw/kosis/metadata_selected_<hash>.json`` (each file's SHA-256, or ``metadata.json``
when all four tables run together) and ``data/interim/kosis/<table>/<table>.csv``.
Decisions: health-L2 (kosis-covariates-to-research), and applies health-M1
(baseline-mortality-rates-from-kosis) in ``aggregate_age_mortality``. ``DT_1BPB001`` serves
health-P3 (unprojected-admin-units-scaled-by-province).
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from typing import Any, Callable

from dotenv import load_dotenv
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from nzk_health.admin_units.boundaries import file_sha256
from nzk_health.config.paths import WORKSPACE_ROOT
from nzk_health.run.provenance import user_agent

API_URL = "https://kosis.kr/openapi/Param/statisticsParameterData.do"
OPENAPI_PAGE_URL = "https://kosis.kr/openapi/"
SINGLE_YEAR_AGE_BATCHES = (
    "0401+0402+0403+0404+0405",
    "0501+0502+0503+0504+0505",
    "0701+0702+0703+0704+0705",
    "1001+1002+1003+1004+1005",
    "1201+1202+1203+1204+1205",
    "1301+1302+1303+1304+1305",
    "1501+1502+1503+1504+1505",
    "1601+1602+1603+1604+1605",
    "1801+1802+1803+1804+1805",
    "1901+1902+1903+1904+1905",
    "2101+2102+2103+2104+2105",
    "2301+2302+2303+2304+2305",
    "2601+2602+2603+2604+2605",
    "2801+2802+2803+2804+2805",
    "3101+3102+3103+3104+3105",
    "3301+3302+3303+3304+3305",
    "3601+3602+3603+3604+3605+3801+3802+3803+3804+3805+"
    "4101+4102+4103+4104+4105+4301+4302+4303+4304+4305+440",
)


@dataclass(frozen=True)
class Dataset:
    """Configuration for one KOSIS statistical table."""

    key: str
    org_id: str
    table_id: str
    title: str
    period: str
    first_year: int
    item_id: str
    dimensions: tuple[str, ...]
    output_columns: tuple[str, ...]
    normalizer: Callable[[dict[str, Any]], dict[str, Any]]
    postprocessor: Callable[[list[dict[str, Any]]], list[dict[str, Any]]] | None = None
    last_year: int | None = None


def parse_integer(value: Any) -> int | None:
    """Parse KOSIS count strings while retaining suppressed/missing cells."""
    text = "" if value is None else str(value).strip().replace(",", "")
    if text in {"", "-", "--", "*", "...", "…", "NA", "N/A", "X", "x"}:
        return None
    try:
        return int(float(text))
    except ValueError as error:
        raise RuntimeError(f"Unexpected non-numeric KOSIS count: {value!r}") from error


def parse_number(value: Any) -> float | None:
    """Parse KOSIS numeric strings while retaining suppressed/missing cells."""
    text = "" if value is None else str(value).strip().replace(",", "")
    if text in {"", "-", "--", "*", "...", "…", "NA", "N/A", "X", "x"}:
        return None
    try:
        return float(text)
    except ValueError as error:
        raise RuntimeError(f"Unexpected non-numeric KOSIS value: {value!r}") from error


def clean_kosis_label(value: Any) -> str:
    """Remove KOSIS HTML break markup from labels."""
    return str(value or "").replace("＜br＞", " ").replace("<br>", " ").strip()


def geography_level(code: str, name: str = "") -> str:
    """Classify KOSIS administrative codes without discarding aggregates."""
    if code == "00":
        return "national"
    if name.startswith("세종"):
        return "district_equivalent"
    if len(code) == 2:
        return "province"
    return "district"


def age_band_from_single_year(age_label: str, *, terminal_age: int = 80) -> str | None:
    """Map KOSIS single-year age labels to standard five-year bands."""
    if age_label == "계":
        return None
    match = re.match(r"(\d+)세", age_label.replace(" ", ""))
    if not match:
        return None
    age = int(match.group(1))
    if age >= terminal_age:
        return f"{terminal_age}+"
    lower = age - (age % 5)
    return f"{lower}-{lower + 4}"


def age_band_from_group_label(age_label: str, *, terminal_age: int = 80) -> str | None:
    """Map KOSIS age-group labels to project five-year bands."""
    label = age_label.replace(" ", "")
    if label == "계" or "미상" in label:
        return None
    if "이상" in label:
        match = re.match(r"(\d+)세이상", label)
        if not match:
            return None
        age = int(match.group(1))
        return f"{terminal_age}+" if age >= terminal_age else f"{age}+"
    match = re.match(r"(\d+)-(\d+)세", label)
    if match:
        lower = int(match.group(1))
        if lower < 5:
            return "0-4"
        if lower >= terminal_age:
            return f"{terminal_age}+"
        return f"{lower}-{min(int(match.group(2)), terminal_age - 1)}"
    match = re.match(r"(\d+)세", label)
    if match:
        age = int(match.group(1))
        if age >= terminal_age:
            return f"{terminal_age}+"
        lower = age - (age % 5)
        return f"{lower}-{lower + 4}"
    return None


def sex_from_population_item(item_id: str, item_name: str) -> tuple[str, str]:
    """Convert DT_1B04006 item IDs into sex-category fields."""
    mapping = {
        "T2": ("0", "계"),
        "T3": ("1", "남자"),
        "T4": ("2", "여자"),
    }
    return mapping.get(item_id, (item_id, item_name))


def normalize_age_population(record: dict[str, Any]) -> dict[str, Any]:
    period = str(record["PRD_DE"])
    item_id = str(record["ITM_ID"])
    sex_code, sex = sex_from_population_item(item_id, str(record["ITM_NM"]))
    code = str(record["C1"])
    age = str(record["C2_NM"])
    row = {
        "district_code": code,
        "district_name": record["C1_NM"],
        "geography_level": geography_level(code, str(record["C1_NM"])),
        "year": int(period[:4]),
        "sex_code": sex_code,
        "sex": sex,
        "age_code": str(record["C2"]),
        "age": age,
        "age_band": age_band_from_single_year(age),
        "population": parse_integer(record.get("DT")),
        "unit": record.get("UNIT_NM", "명"),
    }
    if len(period) > 4:
        row["month"] = int(period[4:6])
    return row


# DT_1B80A18 publishes 80-84, 85-89 and 90세 이상 as well as their total, 80세 이상.
# Binning both would count every death over 80 twice.
MORTALITY_OVERLAPPING_TOTALS = {"80세이상"}


def mortality_age_band(age_label: str) -> str | None:
    if age_label.replace(" ", "") in MORTALITY_OVERLAPPING_TOTALS:
        return None
    return age_band_from_group_label(age_label)


def normalize_age_mortality(record: dict[str, Any]) -> dict[str, Any]:
    code = str(record["C3"])
    return {
        "district_code": code,
        "district_name": record["C3_NM"],
        "geography_level": geography_level(code, str(record["C3_NM"])),
        "year": int(str(record["PRD_DE"])[:4]),
        "sex_code": str(record["C1"]),
        "sex": record["C1_NM"],
        "age_code": str(record["C2"]),
        "age": record["C2_NM"],
        "age_band": mortality_age_band(str(record["C2_NM"])),
        "measure_code": str(record["ITM_ID"]),
        "measure": clean_kosis_label(record["ITM_NM"]),
        "value": parse_number(record.get("DT")),
        "unit": record.get("UNIT_NM", ""),
    }


def normalize_age_population_projection(record: dict[str, Any]) -> dict[str, Any]:
    code = str(record["C1"])
    age = clean_kosis_label(record["ITM_NM"])
    return {
        "district_code": code,
        "district_name": record["C1_NM"],
        "geography_level": geography_level(code, str(record["C1_NM"])),
        "year": int(str(record["PRD_DE"])[:4]),
        "sex_code": str(record["C2"]),
        "sex": record["C2_NM"],
        "age_code": str(record["ITM_ID"]),
        "age": age,
        "age_band": age_band_from_group_label(age),
        "population_projected": parse_integer(record.get("DT")),
        "unit": record.get("UNIT_NM", "명"),
    }


PROVINCE_PROJECTION_SEX_CODES = {"계": "0", "남자": "1", "여자": "2"}
# DT_1BPB001's code for the medium scenario (중위 추계, the base projection).
MEDIUM_SCENARIO = "1"
# Five-year groups ("85-89세") and open top groups ("100세 이상"). Single years and wider groups
# such as 15-64세 are left out, and the 계 row is kept as the total the bands must add up to.
FIVE_YEAR_LABEL = re.compile(r"(\d+)-(\d+)세|(\d+)세이상")


def _dimension(record: dict[str, Any], word: str) -> tuple[str, str] | None:
    """The code and label of the record's classification whose name contains ``word``."""
    for index in range(1, 9):
        if word in str(record.get(f"C{index}_OBJ_NM", "")):
            return str(record[f"C{index}"]), clean_kosis_label(record[f"C{index}_NM"])
    return None


def _age_group(label: str) -> tuple[int, bool] | None:
    """A five-year or open age group's lower bound and whether it is open, else None."""
    match = FIVE_YEAR_LABEL.fullmatch(label.replace(" ", ""))
    if not match:
        return None
    if match.group(3):
        return int(match.group(3)), True
    lower, upper = int(match.group(1)), int(match.group(2))
    return (lower, False) if lower % 5 == 0 and upper - lower == 4 else None


def normalize_province_population_projection(record: dict[str, Any]) -> dict[str, Any]:
    region = _dimension(record, "시도") or _dimension(record, "행정구역")
    sex = _dimension(record, "성별")
    age = _dimension(record, "연령") or (
        str(record["ITM_ID"]),
        clean_kosis_label(record["ITM_NM"]),
    )
    if region is None or sex is None:
        raise RuntimeError(
            "KOSIS province projection: no province or sex classification in "
            f"{sorted(key for key in record if key.endswith('_OBJ_NM'))}"
        )
    return {
        "province_code": region[0],
        "province_name": region[1],
        "year": int(str(record["PRD_DE"])[:4]),
        "sex_code": PROVINCE_PROJECTION_SEX_CODES.get(sex[1], sex[0]),
        "sex": sex[1],
        "age": age[1].replace(" ", ""),
        "population_projected": parse_integer(record.get("DT")),
        "unit": record.get("UNIT_NM", "명"),
    }


def aggregate_province_population_projection(
    rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Sum the five-year groups into the project's bands and check them against 계.

    An open group such as 80세 이상 is dropped when closed groups start at or above it, because
    those already count the same people."""
    closed_top: dict[tuple[Any, ...], int] = {}
    for row in rows:
        group = _age_group(row["age"])
        if group and not group[1]:
            key = (row["province_code"], row["year"], row["sex_code"])
            closed_top[key] = max(closed_top.get(key, -1), group[0])
    key_fields = ("province_code", "province_name", "year", "sex_code", "sex", "age_band", "unit")
    grouped: dict[tuple[Any, ...], dict[str, Any]] = {}
    totals: dict[tuple[Any, ...], int | None] = {}
    for row in rows:
        key = (row["province_code"], row["year"], row["sex_code"])
        if row["age"] == "계":
            totals[key] = row["population_projected"]
            continue
        group = _age_group(row["age"])
        if group is None or (group[1] and group[0] <= closed_top.get(key, -1)):
            continue
        banded = row | {"age_band": age_band_from_group_label(row["age"])}
        band_key = tuple(banded[field] for field in key_fields)
        if band_key not in grouped:
            grouped[band_key] = {field: banded[field] for field in key_fields} | {
                "population_projected": 0
            }
        target = grouped[band_key]
        if row["population_projected"] is None or target["population_projected"] is None:
            target["population_projected"] = None
        else:
            target["population_projected"] += row["population_projected"]
    sums: dict[tuple[Any, ...], int] = {}
    for target in grouped.values():
        key = (target["province_code"], target["year"], target["sex_code"])
        sums[key] = sums.get(key, 0) + (target["population_projected"] or 0)
    off = {key: (sums.get(key), total) for key, total in totals.items() if sums.get(key) != total}
    if not totals or off:
        raise RuntimeError(
            "KOSIS province projection: the five-year bands do not add up to 계 for "
            f"{len(off) if totals else 'every'} province-year-sex, e.g. {list(off.items())[:3]}"
        )
    return list(grouped.values())


def aggregate_age_population(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Aggregate single-year KOSIS resident population rows into five-year bands."""
    grouped: dict[tuple[Any, ...], dict[str, Any]] = {}
    key_fields = [
        "district_code",
        "district_name",
        "geography_level",
        "year",
        "sex_code",
        "sex",
        "age_band",
        "unit",
    ]
    if rows and "month" in rows[0]:
        key_fields.insert(4, "month")
    for row in rows:
        if row["age_band"] is None:
            continue
        key = tuple(row[field] for field in key_fields)
        if key not in grouped:
            grouped[key] = {field: row[field] for field in key_fields} | {"population": 0}
        target = grouped[key]
        if row["population"] is None or target["population"] is None:
            target["population"] = None
        else:
            target["population"] += row["population"]
    return list(grouped.values())


def aggregate_age_population_projection(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Aggregate projection age groups into project-standard bands with 80+ open end."""
    grouped: dict[tuple[Any, ...], dict[str, Any]] = {}
    key_fields = (
        "district_code",
        "district_name",
        "geography_level",
        "year",
        "sex_code",
        "sex",
        "age_band",
        "unit",
    )
    for row in rows:
        if row["age_band"] is None:
            continue
        key = tuple(row[field] for field in key_fields)
        if key not in grouped:
            grouped[key] = {field: row[field] for field in key_fields} | {
                "population_projected": 0
            }
        target = grouped[key]
        if row["population_projected"] is None or target["population_projected"] is None:
            target["population_projected"] = None
        else:
            target["population_projected"] += row["population_projected"]
    return list(grouped.values())


def aggregate_age_mortality(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Aggregate age-specific deaths and derive 0-4 or 80+ mortality rates."""
    grouped: dict[tuple[Any, ...], dict[str, Any]] = {}
    deaths_by_source_age = {
        (
            row["district_code"],
            row["year"],
            row["sex_code"],
            row["age_code"],
        ): row["value"]
        for row in rows
        if row["measure_code"] == "T2"
    }
    key_fields = (
        "district_code",
        "district_name",
        "geography_level",
        "year",
        "sex_code",
        "sex",
        "age_band",
    )
    for row in rows:
        if row["age_band"] is None:
            continue
        key = tuple(row[field] for field in key_fields)
        if key not in grouped:
            grouped[key] = {field: row[field] for field in key_fields} | {
                "deaths": 0,
                "mortality_rate_per_100k": None,
                "_rate_numerator": 0.0,
                "_rate_denominator": 0.0,
            }
        target = grouped[key]
        value = row["value"]
        if row["measure_code"] == "T2":
            if value is None or target["deaths"] is None:
                target["deaths"] = None
            else:
                target["deaths"] += int(value)
        elif row["measure_code"] == "T4" and value is not None:
            # KOSIS rates are per 100,000. Reconstruct a denominator for
            # aggregate 0-4 and 80+ bands from each published sub-band.
            deaths = deaths_by_source_age.get(
                (row["district_code"], row["year"], row["sex_code"], row["age_code"])
            )
            if deaths is not None and value > 0:
                target["_rate_numerator"] += deaths
                target["_rate_denominator"] += deaths / value * 100000
            elif deaths == 0:
                target["_rate_denominator"] += 0

    for target in grouped.values():
        denominator = target.pop("_rate_denominator")
        numerator = target.pop("_rate_numerator")
        if denominator > 0:
            target["mortality_rate_per_100k"] = numerator / denominator * 100000
        elif target["deaths"] == 0:
            target["mortality_rate_per_100k"] = 0.0
    return list(grouped.values())


DATASETS = {
    "age-population": Dataset(
        key="age-population",
        org_id="101",
        table_id="DT_1B04006",
        title="KOSIS annual resident population by district, sex, and single-year age",
        period="Y",
        first_year=2008,
        item_id="ALL",
        dimensions=("ALL", "ALL"),
        output_columns=(
            "district_code",
            "district_name",
            "geography_level",
            "year",
            "sex_code",
            "sex",
            "age_band",
            "population",
            "unit",
        ),
        normalizer=normalize_age_population,
        postprocessor=aggregate_age_population,
    ),
    "age-mortality": Dataset(
        key="age-mortality",
        org_id="101",
        table_id="DT_1B80A18",
        title="KOSIS annual deaths and death rates by district, sex, and five-year age",
        period="Y",
        first_year=1997,
        item_id="ALL",
        dimensions=("ALL", "ALL", "ALL"),
        output_columns=(
            "district_code",
            "district_name",
            "geography_level",
            "year",
            "sex_code",
            "sex",
            "age_band",
            "deaths",
            "mortality_rate_per_100k",
        ),
        normalizer=normalize_age_mortality,
        postprocessor=aggregate_age_mortality,
    ),
    "population-projection-age": Dataset(
        key="population-projection-age",
        org_id="101",
        table_id="DT_1BPB002E",
        title="KOSIS projected population by district, sex, and age group",
        period="Y",
        first_year=2022,
        last_year=2042,
        item_id="ALL",
        dimensions=("ALL", "ALL"),
        output_columns=(
            "district_code",
            "district_name",
            "geography_level",
            "year",
            "sex_code",
            "sex",
            "age_band",
            "population_projected",
            "unit",
        ),
        normalizer=normalize_age_population_projection,
        postprocessor=aggregate_age_population_projection,
    ),
    # The 2022-based province projection (장래인구추계 시도편, May 2024). It is read only for
    # the provinces DT_1BPB002E leaves out, health-P3 (unprojected-admin-units-scaled-by-province).
    # Its classifications are scenario, province, sex and age. Only the medium scenario
    # (중위 추계, KOSIS's base projection) is requested, which is the scenario whose provinces
    # the district projection adds up to.
    "population-projection-province": Dataset(
        key="population-projection-province",
        org_id="101",
        table_id="DT_1BPB001",
        title="KOSIS projected population by province, sex, and age group",
        period="Y",
        first_year=2022,
        last_year=2052,
        item_id="ALL",
        dimensions=(MEDIUM_SCENARIO, "ALL", "ALL", "ALL"),
        output_columns=(
            "province_code",
            "province_name",
            "year",
            "sex_code",
            "sex",
            "age_band",
            "population_projected",
            "unit",
        ),
        normalizer=normalize_province_population_projection,
        postprocessor=aggregate_province_population_projection,
    ),
}


def build_session() -> requests.Session:
    """Create a retrying KOSIS API session."""
    session = requests.Session()
    # KOSIS's web-application firewall closes connections for some bot-like
    # user-agent phrases. Keep a browser-compatible prefix while identifying
    # this academic project explicitly.
    session.headers.update(
        {"User-Agent": f"Mozilla/5.0 (compatible; {user_agent()}; academic research)"}
    )
    retry = Retry(
        total=5,
        connect=5,
        read=5,
        backoff_factor=1,
        status_forcelist={429, 500, 502, 503, 504},
        allowed_methods={"GET"},
    )
    session.mount("https://", HTTPAdapter(max_retries=retry))
    return session


def build_params(
    dataset: Dataset,
    year: int,
    api_key: str,
    *,
    start_period: str | None = None,
    end_period: str | None = None,
    dimensions: tuple[str, ...] | None = None,
    item_id: str | None = None,
) -> dict[str, str]:
    """Build a documented KOSIS parameter-query request."""
    default_start = str(year) if dataset.period == "Y" else f"{year}01"
    default_end = str(year) if dataset.period == "Y" else f"{year}12"
    params = {
        "method": "getList",
        "apiKey": api_key,
        "orgId": dataset.org_id,
        "tblId": dataset.table_id,
        "itmId": item_id or dataset.item_id,
        "prdSe": dataset.period,
        "startPrdDe": start_period or default_start,
        "endPrdDe": end_period or default_end,
        "format": "json",
        "jsonVD": "Y",
    }
    selected_dimensions = dataset.dimensions if dimensions is None else dimensions
    params.update({f"objL{index}": value for index, value in enumerate(selected_dimensions, 1)})
    return params


class KosisKeyError(RuntimeError):
    """KOSIS refused the API key."""


# KOSIS's error code for a key it does not accept (유효하지 않은 인증KEY입니다).
KEY_REJECTED = "11"


def validate_payload(payload: Any, dataset: Dataset, year: int) -> list[dict[str, Any]]:
    """Validate KOSIS errors and the fields needed for normalization."""
    if isinstance(payload, dict) and str(payload.get("err")) == KEY_REJECTED:
        raise KosisKeyError(
            "KOSIS rejected KOSIS_API_KEY: check it in .env "
            "(aphiam keys set KOSIS_API_KEY, or the workspace .env)"
        )
    if isinstance(payload, dict) and "err" in payload:
        raise RuntimeError(
            f"KOSIS error {payload.get('err')} for {dataset.key} {year}: "
            f"{payload.get('errMsg', 'unknown error')}"
        )
    if not isinstance(payload, list) or not payload:
        raise RuntimeError(f"KOSIS returned no rows for {dataset.key} {year}.")

    required = {"PRD_DE", "C1", "C1_NM", "DT"}
    if dataset.key == "age-population":
        required.update({"C2", "C2_NM", "ITM_ID", "ITM_NM"})
    if dataset.key == "age-mortality":
        required.update({"C2", "C2_NM", "C3", "C3_NM", "ITM_ID", "ITM_NM"})
    if dataset.key in {"population-projection-age", "population-projection-province"}:
        required.update({"C2", "C2_NM", "ITM_ID", "ITM_NM"})
    for record in payload:
        missing = required.difference(record)
        if missing:
            raise RuntimeError(
                f"KOSIS {dataset.key} response is missing fields: {sorted(missing)}"
            )
    return payload


def request_year(
    session: requests.Session,
    dataset: Dataset,
    year: int,
    api_key: str,
    timeout: int,
) -> tuple[list[dict[str, Any]], bytes]:
    """Download one table-year response in chunks below KOSIS's row cap."""

    def request_chunk(params: dict[str, str]) -> list[dict[str, Any]]:
        for attempt in range(1, 4):
            try:
                response = session.get(API_URL, params=params, timeout=timeout)
                response.raise_for_status()
                payload = response.json()
                break
            except (requests.RequestException, ValueError) as error:
                if attempt == 3:
                    raise RuntimeError(
                        f"KOSIS request failed for {dataset.key} {year}: "
                        f"{error.__class__.__name__}"
                    ) from None
        return validate_payload(payload, dataset, year)

    records: list[dict[str, Any]] = []
    try:
        if dataset.key == "age-population":
            for age_batch in SINGLE_YEAR_AGE_BATCHES:
                records.extend(
                    request_chunk(
                        build_params(
                            dataset,
                            year,
                            api_key,
                            dimensions=("ALL", age_batch),
                        )
                    )
                )
        elif dataset.key == "age-mortality":
            for sex_code in ("0", "1", "2"):
                records.extend(
                    request_chunk(
                        build_params(
                            dataset,
                            year,
                            api_key,
                            dimensions=(sex_code, "ALL", "ALL"),
                        )
                    )
                )
        else:
            records.extend(request_chunk(build_params(dataset, year, api_key)))
    except RuntimeError:
        raise

    raw_bytes = json.dumps(records, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return validate_payload(records, dataset, year), raw_bytes


def write_csv(path: Path, columns: tuple[str, ...], rows: list[dict[str, Any]]) -> None:
    """Write one normalized table with deterministic columns."""
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def scrape_dataset(
    session: requests.Session,
    dataset: Dataset,
    raw_root: Path,
    interim_root: Path,
    start_year: int,
    end_year: int,
    api_key: str | None,
    timeout: int,
    overwrite: bool,
) -> dict[str, Any]:
    """Download, preserve, and normalize one configured KOSIS dataset."""
    effective_start = max(start_year, dataset.first_year)
    effective_end = min(end_year, dataset.last_year) if dataset.last_year else end_year
    if effective_start > effective_end:
        raise RuntimeError(
            f"No requested years overlap available coverage for {dataset.key}: "
            f"{dataset.first_year}-{dataset.last_year or 'present'}."
        )
    dataset_name = dataset.key.replace("-", "_")
    raw_dir = raw_root / dataset_name
    interim_dir = interim_root / dataset_name
    raw_dir.mkdir(parents=True, exist_ok=True)
    interim_dir.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    files: list[dict[str, Any]] = []

    for year in range(effective_start, effective_end + 1):
        raw_path = raw_dir / f"{dataset.table_id}_{year}.json"
        if raw_path.exists() and not overwrite:
            raw_bytes = raw_path.read_bytes()
            payload = validate_payload(json.loads(raw_bytes), dataset, year)
            status = "reused"
        else:
            api_key = api_key or resolve_api_key()
            payload, raw_bytes = request_year(session, dataset, year, api_key, timeout)
            raw_path.write_bytes(raw_bytes)
            status = "downloaded"

        normalized = [dataset.normalizer(record) for record in payload]
        if dataset.postprocessor:
            normalized = dataset.postprocessor(normalized)
        rows.extend(normalized)
        files.append(
            {
                "year": year,
                "raw_file": str(raw_path.relative_to(raw_root)),
                "raw_rows": len(payload),
                "raw_sha256": sha256(raw_bytes).hexdigest(),
                "status": status,
            }
        )
        print(f"{dataset.key} {year}: {len(payload)} rows ({status})")

    csv_path = interim_dir / f"{dataset_name}.csv"
    write_csv(csv_path, dataset.output_columns, rows)
    return {
        "key": dataset.key,
        "title": dataset.title,
        "table_id": dataset.table_id,
        "period": dataset.period,
        "coverage": [effective_start, effective_end],
        "normalized_file": str(csv_path.relative_to(interim_root)),
        "normalized_rows": len(rows),
        "normalized_sha256": file_sha256(csv_path),
        "files": files,
    }


def resolve_api_key() -> str:
    load_dotenv(WORKSPACE_ROOT / ".env")
    api_key = os.getenv("KOSIS_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(
            "KOSIS_API_KEY is missing. Request a free key at the KOSIS OpenAPI site "
            f"({OPENAPI_PAGE_URL}) and add it to {WORKSPACE_ROOT / '.env'} or the environment."
        )
    return api_key


def scrape(
    raw_dir: Path,
    interim_dir: Path,
    start_year: int,
    end_year: int,
    dataset_keys: list[str],
    timeout: int,
    overwrite: bool,
    api_key: str | None = None,
) -> list[dict[str, Any]]:
    """Collect the selected KOSIS tables and write a metadata file with their SHA-256."""
    if start_year > end_year:
        raise ValueError("start_year must not be after end_year.")
    selected = list(DATASETS) if not dataset_keys or "all" in dataset_keys else dataset_keys
    unknown = sorted(set(selected).difference(DATASETS))
    if unknown:
        raise ValueError(f"Unknown KOSIS health dataset(s): {', '.join(unknown)}")

    raw_dir.mkdir(parents=True, exist_ok=True)
    interim_dir.mkdir(parents=True, exist_ok=True)
    session = build_session()
    results = [
        scrape_dataset(
            session,
            DATASETS[dataset_key],
            raw_dir,
            interim_dir,
            start_year,
            end_year,
            api_key,
            timeout,
            overwrite,
        )
        for dataset_key in selected
    ]

    metadata = {
        "dataset": "KOSIS population and mortality tables for nzk-health",
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "api_url": API_URL,
        "openapi_page_url": OPENAPI_PAGE_URL,
        "raw_root": "data/raw/kosis",
        "interim_root": "data/interim/kosis",
        "requested_coverage": [start_year, end_year],
        "geographic_basis": "Published administrative area; mortality is by residence.",
        "analysis_notes": [
            "National and province aggregates are retained and labeled in geography_level.",
        ],
        "datasets": results,
    }
    metadata_name = "metadata.json"
    if selected != list(DATASETS):
        selection_hash = sha256(",".join(selected).encode("utf-8")).hexdigest()[:12]
        metadata_name = f"metadata_selected_{selection_hash}.json"
        metadata["selection"] = selected
    (raw_dir / metadata_name).write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return results
