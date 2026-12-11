"""``nzk-health build``: KOSIS tables and 2021 districts in, APHIAM's health baseline out.

Every step reuses what is already in the workspace (``NZK_HEALTH_HOME``): raw KOSIS
responses and the boundary file. Only a missing KOSIS response needs ``KOSIS_API_KEY``.

Reads: the KOSIS tables (through ``scrape/kosis.py``) and the 2021 행정동 boundary file
(through ``admin_units/boundaries.py``).
Writes: the health baseline, by default in ``data/processed/health_baseline/``.
Decisions: none.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from nzk_health.admin_units import boundaries
from nzk_health.config.paths import HEALTH_BASELINE_DIR, KOSIS_INTERIM_DIR, KOSIS_RAW_DIR
from nzk_health.health_baseline import tables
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


def build(output_dir: Path = HEALTH_BASELINE_DIR, *, overwrite: bool = False) -> Path:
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
    mortality, mortality_report = tables.mortality_table(
        paths["age-mortality"], crosswalk, admin_units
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


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="nzk-health", description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("build", help="write the health baseline APHIAM reads")
    run.add_argument("--output-dir", type=Path, default=HEALTH_BASELINE_DIR)
    run.add_argument("--overwrite", action="store_true", help="download KOSIS tables again")
    args = parser.parse_args(argv)
    try:
        manifest = build(args.output_dir.resolve(), overwrite=args.overwrite)
    except kosis.KosisKeyError as error:
        parser.exit(1, f"nzk-health: {error}\n")
    print(f"health baseline written: {manifest}")


if __name__ == "__main__":
    main()
