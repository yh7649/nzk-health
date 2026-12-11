# health_baseline: population, baseline mortality rates and the files APHIAM reads

## What this step does

Builds population and all-cause baseline mortality rates by admin unit, age band and year.
It writes them, with the admin units and the Korean CRFs, as the health baseline
(`aphiam/health-baseline/1`). APHIAM uses the population only for shares of GCAM's national
population, and the baseline mortality rates as y0 in its health impact function.

Population runs to the last year of KOSIS's district projection, 2042. This package does not
extend it. APHIAM is to carry population on with GCAM's (aphiam-H7), and until that is in
APHIAM's code it holds 2042's shares (aphiam-H6). Baseline mortality rates are registered
through 2024. After that they follow Korea's death rates in the UN's World
Population Prospects 2024 up to the end year the build asks for, 2100 by default.

## Reads

- The normalized KOSIS tables in `data/interim/kosis/`.
- The admin units and the crosswalk from `admin_units/`.
- `reference/korean_crfs.csv`, copied as `crfs.csv`.
- `reference/wpp2024_korea_death_rates.csv`, Korea's WPP 2024 death rates by year and age
  band. `wpp.py` can remake it from the two UN files in `data/raw/wpp/`.

## Writes

`manifest.json`, `admin_units.geojson`, `population.csv`, `mortality.csv` and `crfs.csv` in
the output folder. `docs/health_baseline.md` describes each file. `wpp.py`'s `download` writes
the two WPP 2024 files to `data/raw/wpp/`, only when `nzk-health wpp-rates` runs.

## How the files fit together

1. `tables.py`: `registered_population` and `projected_population` assign each KOSIS table's
   rows to admin units and check them against the national total. `province_projection` reads
   KOSIS's province projection, and `scaled_by_province` uses it for the admin units KOSIS
   does not project by district. `population_table` joins the three. `mortality_table` turns
   deaths and KOSIS's rates into rates per person. `scaled_by_wpp` carries each admin unit and
   age band's 2024 rate on to the end year with the change in Korea's WPP 2024 rate.
2. `wpp.py`: `read_rates` reads the packaged table of Korea's WPP 2024 death rates.
   `download` and `korea_death_rates` remake it from the UN's files: a band's rate is the
   deaths of every WPP age inside it over their mid-year population.
3. `output.py`: `write_health_baseline` writes the four files and the manifest, with the
   producer stamp from `run/provenance.py`, the harmonization report and the citations.

## Decisions

| Decision | Status | Where in the code |
| --- | --- | --- |
| health-A4 (national-total-within-half-percent) | decided | `tables.py`: `NATIONAL_TOLERANCE` |
| health-P1 (population-years-2015-to-2042) | decided | `tables.py`: `HISTORICAL_YEARS`, `PROJECTED_YEARS` |
| health-P2 (registered-population-at-year-end) | decided | `tables.py`: `registered_population` |
| health-P3 (unprojected-admin-units-scaled-by-province) | decided | `tables.py`: `scaled_by_province`, `province_projection` |
| health-P4 (population-source-registered) | decided | `tables.py`: `registered_population`, `population_table` |
| health-P5 (five-year-age-bands-both-sexes) | decided | `tables.py`: `AGE_BANDS` |
| health-M1 (baseline-mortality-rates-from-kosis) | decided | `tables.py`: `mortality_table` |
| health-M2 (single-year-mortality-rates) | decided | `tables.py`: `mortality_table` |
| health-M3 (mortality-after-2024-follows-wpp) | decided | `tables.py`: `scaled_by_wpp`, `END_YEAR`, and `wpp.py` |

`output.py` copies the Korean CRFs, whose decisions have their home in `reference/`.

## Start reading at

`population_table`, `mortality_table` and `scaled_by_wpp` in `tables.py`.
