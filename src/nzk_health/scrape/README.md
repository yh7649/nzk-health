# scrape: the four KOSIS tables

## What this step does

Downloads the four KOSIS tables the health baseline reads and normalizes each one into a
CSV with the same columns every year. Three are by district: resident population by
single-year age (`DT_1B04006`), deaths and death rates by five-year age (`DT_1B80A18`) and
projected population by age (`DT_1BPB002E`). The fourth is projected population by province
and age (`DT_1BPB001`), for the provinces the district projection leaves out. Raw responses stay exactly as KOSIS
returned them, so a rebuild needs no API key.

## Reads

The KOSIS OpenAPI (with `KOSIS_API_KEY` from the workspace's `.env`), or the raw files
already in `data/raw/kosis/`.

## Writes

- `data/raw/kosis/<table>/<table id>_<year>.json`: one raw response per table and year.
- `data/raw/kosis/metadata_selected_<hash>.json`: each raw file's SHA-256 and whether it was
  downloaded or reused.
- `data/interim/kosis/<table>/<table>.csv`: the normalized table.

## How the files fit together

`kosis.py` is the whole step. `DATASETS` defines the four tables. `request_year` downloads
one table-year in chunks small enough for KOSIS. The `normalize_*` functions turn each record
into a row, and the `aggregate_*` functions bin ages into five-year bands. `scrape_dataset`
runs one table over its years, and `scrape` runs the selected tables and writes the metadata.

## Decisions

| Decision | Status | Where in the code |
| --- | --- | --- |
| health-L2 (kosis-covariates-to-research) | decided | `kosis.py`: `DATASETS` |

`aggregate_age_mortality` applies health-M1 (baseline-mortality-rates-from-kosis): it rebuilds
the 0-4 and 80+ rates from KOSIS's sub-bands. `aggregate_province_population_projection`
serves health-P3 (unprojected-admin-units-scaled-by-province). It checks that the five-year
bands add up to KOSIS's own total for each province and year.

## Start reading at

`DATASETS` in `kosis.py`, then `scrape_dataset`.
