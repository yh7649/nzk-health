"""Korea's death rates by age band and year, from the UN's World Population Prospects 2024.

health-M3 scales each admin unit's last registered baseline mortality rate by the change in
Korea's national death rate in its age band. WPP 2024's medium variant gives Korea's deaths by
single age (2024 to 2100) and its mid-year population by five-year age group. A band's death
rate is the deaths of every WPP age inside it over their population, so the 80+ rate follows
the share of people over 85 as it grows, as KOSIS's own 80+ rate would.

The build reads the small derived table packaged in ``reference/``, not the two downloads
(about 78 MB). ``nzk-health wpp-rates`` downloads the pinned files and writes the table again,
and a maintainer copies it into ``reference/`` by hand after review.

Reads: ``reference/wpp2024_korea_death_rates.csv`` (``read_rates``), or the two pinned WPP
2024 CSV files in ``data/raw/wpp/`` (``korea_death_rates``).
Writes: ``data/raw/wpp/`` (the downloads only).
Decisions: health-M3 (mortality-after-2024-follows-wpp).
"""

from __future__ import annotations

from pathlib import Path
import shutil
from urllib.error import URLError
from urllib.request import Request, urlopen

import pandas as pd

from nzk_health.admin_units.boundaries import file_sha256
from nzk_health.config.paths import REFERENCE_DIR, WPP_RAW_DIR
from nzk_health.health_baseline.tables import AGE_BANDS
from nzk_health.run.provenance import user_agent

# The UN Population Division's CSV downloads (https://population.un.org/wpp/downloads,
# Standard Projections, CSV format). Pinned by SHA-256, read 2026-12-11.
BASE_URL = "https://population.un.org/wpp/assets/Excel%20Files/1_Indicator%20(Standard)/CSV_FILES/"
FILES = {
    "deaths": (
        "WPP2024_DeathsBySingleAgeSex_Medium_2024-2100.csv.gz",
        "c66a441c5688f168511f9b776b8f6ea8e6092bbb0999203d96e34d93e8eb0efe",
    ),
    "population": (
        "WPP2024_PopulationByAge5GroupSex_Medium.csv.gz",
        "a04d7d1486a5eb2832cc812d599448f0a71e8ac9e1e7e6fa4066673d6a2487cd",
    ),
}
LICENSE = "CC BY 3.0 IGO (United Nations, World Population Prospects 2024)"
COUNTRY = "KOR"
# Rows of a WPP world file read at a time (see _korea).
CHUNK_ROWS = 200_000
RATES = REFERENCE_DIR / "wpp2024_korea_death_rates.csv"
COLUMNS = ("year", "age_band", "deaths", "population", "rate_per_person")


class WppError(ValueError):
    """A WPP file is missing, not the pinned one, or does not cover every year and age band."""


def download(raw_dir: Path = WPP_RAW_DIR) -> dict[str, Path]:
    """The two pinned WPP 2024 files, downloaded once and checked against their SHA-256."""
    paths = {}
    for key, (filename, expected) in FILES.items():
        path = raw_dir / filename
        if not path.exists():
            raw_dir.mkdir(parents=True, exist_ok=True)
            partial = path.with_name(path.name + ".part")
            request = Request(
                BASE_URL + filename, headers={"User-Agent": f"{user_agent()} (academic research)"}
            )
            try:
                with urlopen(request, timeout=300) as response, partial.open("wb") as output:
                    shutil.copyfileobj(response, output, length=1024 * 1024)
            except (URLError, TimeoutError) as error:
                partial.unlink(missing_ok=True)
                raise WppError(
                    f"could not download {BASE_URL + filename} ({error}). If the UN moved it, "
                    f"put the file in {raw_dir} by hand: its SHA-256 must be {expected}"
                ) from error
            partial.replace(path)
        actual = file_sha256(path)
        if actual != expected:
            raise WppError(f"{path} has SHA-256 {actual}, not the pinned {expected}")
        paths[key] = path
    return paths


def _band(age_start: pd.Series) -> pd.Series:
    """The package's five-year band of a WPP age (single year or group), 80 and over as 80+."""
    low = (age_start.clip(upper=80) // 5 * 5).astype(int)
    return low.map(lambda value: "80+" if value == 80 else f"{value}-{value + 4}")


def _korea(path: Path, value: str) -> pd.DataFrame:
    columns = ["ISO3_code", "Variant", "Time", "AgeGrpStart", value]
    # Read the world file CHUNK_ROWS rows at a time and keep only Korea's rows. Reading the
    # deaths file's 4.3 million rows at once took 3.7 GB of memory, and this takes 0.2 GB.
    # The with block closes the file even if a chunk fails to parse.
    with pd.read_csv(
        path, usecols=columns, dtype={"ISO3_code": str}, chunksize=CHUNK_ROWS
    ) as chunks:
        table = pd.concat(chunk.loc[chunk["ISO3_code"].eq(COUNTRY)] for chunk in chunks)
    if table.empty:
        raise WppError(f"{path.name} has no rows for {COUNTRY}")
    if not table["Variant"].eq("Medium").all():
        raise WppError(f"{path.name} is not the medium variant")
    return table.assign(age_band=_band(table["AgeGrpStart"]), year=table["Time"].astype(int))


def korea_death_rates(deaths_path: Path, population_path: Path) -> pd.DataFrame:
    """Korea's deaths, mid-year population and death rate by year and age band.

    WPP gives both in thousands. The table gives persons, and the rate is per person per year.
    """
    deaths = _korea(deaths_path, "DeathTotal")
    population = _korea(population_path, "PopTotal")
    population = population.loc[population["year"].isin(deaths["year"].unique())]
    keys = ["year", "age_band"]
    table = (
        deaths.groupby(keys)["DeathTotal"]
        .sum()
        .to_frame("deaths")
        .join(population.groupby(keys)["PopTotal"].sum().rename("population"), how="outer")
    )
    table = (table * 1000).round().reset_index()
    table["rate_per_person"] = table["deaths"] / table["population"]
    table = check_rates(table)
    return table.astype({"deaths": "int64", "population": "int64"})


def check_rates(table: pd.DataFrame) -> pd.DataFrame:
    """Refuse a table that skips a year or band, or whose rates are not between 0 and 1."""
    missing = [column for column in COLUMNS if column not in table.columns]
    if missing:
        raise WppError(f"the WPP death rate table lacks {missing}")
    years = range(int(table["year"].min()), int(table["year"].max()) + 1)
    expected = pd.MultiIndex.from_product([years, AGE_BANDS], names=["year", "age_band"])
    present = pd.MultiIndex.from_frame(table[["year", "age_band"]])
    if len(expected.difference(present)) or present.duplicated().any():
        raise WppError("the WPP death rate table does not have each year and band once")
    rate = table["rate_per_person"]
    if rate.isna().any() or not ((rate > 0) & (rate < 1)).all():
        raise WppError("WPP death rates must be deaths per person per year, between 0 and 1")
    table = table.assign(age_band=pd.Categorical(table["age_band"], AGE_BANDS, ordered=True))
    table = table.sort_values(["year", "age_band"], ignore_index=True)
    return table.assign(age_band=table["age_band"].astype(str))[list(COLUMNS)]


def read_rates(path: Path = RATES) -> pd.DataFrame:
    """The packaged table of Korea's WPP 2024 death rates by year and age band."""
    return check_rates(pd.read_csv(path))
