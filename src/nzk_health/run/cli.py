"""``nzk-health build``: KOSIS tables and 2021 districts in, APHIAM's health baseline out.

Every step reuses what is already in the workspace (``NZK_HEALTH_HOME``): raw KOSIS
responses and the boundary file. Only a missing KOSIS response needs ``KOSIS_API_KEY``.
``nzk-health wpp-rates`` remakes the packaged table of Korea's WPP 2024 death rates from the
UN's files, for review before it is copied into ``reference/`` by hand.

Reads: the KOSIS tables (through ``scrape/kosis.py``), the 2021 행정동 boundary file
(through ``admin_units/boundaries.py``) and Korea's WPP 2024 death rates (through
``health_baseline/wpp.py``).
Writes: the health baseline, by default in ``data/processed/health_baseline/``, and for
``wpp-rates`` the death rate table, by default in ``data/processed/``.
Decisions: none.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from nzk_health.admin_units import boundaries
from nzk_health.config.paths import (
    DATA_DIR,
    HEALTH_BASELINE_DIR,
    KOSIS_INTERIM_DIR,
    KOSIS_RAW_DIR,
)
from nzk_health.health_baseline import tables, wpp
from nzk_health.health_baseline.output import write_health_baseline
from nzk_health.scrape import kosis

# KOSIS dataset → the years the health baseline reads from it.
TABLES = {
    "age-population": tables.HISTORICAL_YEARS,
    "age-mortality": tables.HISTORICAL_YEARS,
    "population-projection-age": tables.PROJECTED_YEARS,
    "population-projection-province": tables.PROJECTED_YEARS,
}


def fetch(*, overwrite: bool = False, timeout: int = 60) -> dict[str, Path]:
    """Download what is missing and normalize each table. Return the normalized CSVs."""
    paths = {}
    for key, years in TABLES.items():
        kosis.scrape(
            raw_dir=KOSIS_RAW_DIR,
            interim_dir=KOSIS_INTERIM_DIR,
            start_year=years[0],
            end_year=years[-1],
            dataset_keys=[key],
            timeout=timeout,
            overwrite=overwrite,
        )
        name = key.replace("-", "_")
        paths[key] = KOSIS_INTERIM_DIR / name / f"{name}.csv"
    return paths


def build(
    output_dir: Path = HEALTH_BASELINE_DIR,
    *,
    overwrite: bool = False,
    end_year: int = tables.END_YEAR,
) -> Path:
    """Write the health baseline, with baseline mortality rates through ``end_year``."""
    paths = fetch(overwrite=overwrite)
    dong = boundaries.read_dong(boundaries.download())
    admin_units = boundaries.admin_units(dong)
    crosswalk = boundaries.crosswalk(dong)

    registered, registered_report = tables.registered_population(
        paths["age-population"], crosswalk, admin_units
    )
    projected, projected_report = tables.projected_population(
        paths["population-projection-age"], crosswalk, admin_units
    )
    province = tables.province_projection(paths["population-projection-province"])
    population, unprojected = tables.population_table(registered, projected, admin_units, province)
    registered_mortality, mortality_report = tables.mortality_table(
        paths["age-mortality"], crosswalk, admin_units
    )
    mortality = pd.concat(
        [
            registered_mortality,
            tables.scaled_by_wpp(registered_mortality, wpp.read_rates(), end_year),
        ],
        ignore_index=True,
    )
    report = {
        "registered_population": registered_report,
        "projected_population": projected_report,
        "admin_units_without_projection": unprojected,
        "mortality": mortality_report,
    }
    return write_health_baseline(
        output_dir,
        admin_units=admin_units,
        population=population,
        mortality=mortality,
        report=report,
    )


def wpp_rates(output: Path = DATA_DIR / "processed" / wpp.RATES.name) -> Path:
    """Download the two pinned WPP 2024 files if missing and write Korea's death rates."""
    paths = wpp.download()
    table = wpp.korea_death_rates(paths["deaths"], paths["population"])
    output.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(output, index=False)
    return output


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="nzk-health", description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("build", help="write the health baseline APHIAM reads")
    run.add_argument("--output-dir", type=Path, default=HEALTH_BASELINE_DIR)
    run.add_argument("--overwrite", action="store_true", help="download KOSIS tables again")
    run.add_argument(
        "--end-year",
        type=int,
        default=tables.END_YEAR,
        help=f"last year of baseline mortality rates (default {tables.END_YEAR})",
    )
    rates = commands.add_parser(
        "wpp-rates", help="remake Korea's WPP 2024 death rates for review (not the build)"
    )
    rates.add_argument("--output", type=Path, default=DATA_DIR / "processed" / wpp.RATES.name)
    args = parser.parse_args(argv)
    if args.command == "wpp-rates":
        try:
            written = wpp_rates(args.output.resolve())
        except wpp.WppError as error:
            parser.exit(1, f"nzk-health: {error}\n")
        print(f"WPP 2024 death rates written: {written}. Review, then copy to {wpp.RATES}")
        return
    last = int(wpp.read_rates()["year"].max())
    if not tables.HISTORICAL_YEARS[-1] <= args.end_year <= last:
        parser.error(f"--end-year must be from {tables.HISTORICAL_YEARS[-1]} to {last}")
    try:
        manifest = build(
            args.output_dir.resolve(), overwrite=args.overwrite, end_year=args.end_year
        )
    except kosis.KosisKeyError as error:
        parser.exit(1, f"nzk-health: {error}\n")
    print(f"health baseline written: {manifest}")


if __name__ == "__main__":
    main()
