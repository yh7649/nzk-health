# nzk-health

nzk-health builds South Korea's health baseline for APHIAM. It takes population and
all-cause baseline mortality rates by district and five-year age band from public KOSIS
tables, and adds the district boundaries. APHIAM combines the baseline with InMAP's fine
particulate matter (PM2.5) to estimate the deaths attributable to each GCAM scenario's
emissions.

## Quick start

```bash
cd nzk-health
make install            # Python 3.11+, creates .venv
cp .env.example .env    # add KOSIS_API_KEY (free, https://kosis.kr/openapi/)
make build
```

`make build` downloads whichever KOSIS tables and boundary file are missing (about 1.5 GB of
raw KOSIS responses the first time). It then harmonizes every year's data onto the 2021
districts (boundary harmonization) and writes the health baseline to
`data/processed/health_baseline/`. A rebuild reuses everything on disk and needs no API key.
`make help` lists every target.

## What it produces

`aphiam/health-baseline/1`: a `manifest.json` and four files.

| File | Contents |
|---|---|
| `admin_units.geojson` | 229 districts (`admin_level: district`, parent level `province`): `admin_id` (`KOR-<KOSTAT code>`), `admin_name`, `admin_code`, `province_id`, `province_name`, WGS84 polygons |
| `population.csv` | `admin_id, year, age_band, population, source`: resident registration 2015–2024, KOSIS projection 2025–2042. APHIAM is to carry population past 2042 with GCAM's (aphiam-H7) and holds 2042's shares until then (aphiam-H6) |
| `mortality.csv` | `admin_id, year, age_band, endpoint, rate_per_person, deaths, source`: all-cause baseline mortality rates, registered 2015–2024, then each 2024 rate scaled by Korea's WPP 2024 death rate for its age band, 2025–2100 |
| `crfs.csv` | Korean concentration-response functions (CRFs), all sensitivity CRFs for APHIAM: three from Korean cohort studies (Byun et al. 2024, Kim et al. 2020, Lim et al. 2020) and the WHO HRAPIE / Hoek et al. 2013 coefficient, as Kim et al. 2025 use it |

[`docs/health_baseline.md`](docs/health_baseline.md) says what APHIAM may rely on and how
the boundary harmonization works. [`docs/data_provenance.md`](docs/data_provenance.md) lists
the sources and their terms.

## Changes in 0.3.0

- Baseline mortality rates now run to 2100. After 2024, each admin unit and age band keeps its
  2024 rate times the change in Korea's death rate for that band in the UN's World Population
  Prospects 2024, medium variant (health-M3 (mortality-after-2024-follows-wpp)). 0.2.0 stopped
  at 2024, and APHIAM held 2024's rates for every later year.
- `nzk-health build --end-year` sets the last year of the rates (2100 by default and at most).
- `mortality.csv` has an optional `source` column: `registered`, or
  `wpp2024_scaled_2024_rate` for the scaled years, which have no `deaths`.
- The package ships Korea's WPP 2024 death rates by year and age band
  (`reference/wpp2024_korea_death_rates.csv`). `nzk-health wpp-rates` remakes them from the
  UN's files.
- The projected population years follow the coverage of KOSIS's district projection, stated
  once in `scrape/kosis.py`. Population still ends in 2042. APHIAM is to carry it on with
  GCAM's population (aphiam-H7), and until that is in APHIAM's code it holds 2042's shares
  (aphiam-H6).

No required column changed its name, type, unit or meaning, so the schema stays
`aphiam/health-baseline/1`.

## Using it from APHIAM

APHIAM's region config names this package as Korea's health data package and runs its
`build` command in a workspace APHIAM chooses:

```yaml
providers:
  health:
    package: nzk-health
    source: git+https://github.com/yh7649/nzk-health.git@<full 40-character commit>
    commit: <the same commit>
    command: [nzk-health, build, --output-dir, "{output_dir}"]
    home_env: NZK_HEALTH_HOME
    schema: aphiam/health-baseline/1
```

APHIAM reads only the manifest and the files it names. Exposure (the population-weighted
mean concentration of the InMAP cells in each district), GCAM's population totals and the
health impact function stay in APHIAM.

## Layout

| Path | Role |
|---|---|
| `src/nzk_health/run/` | `nzk-health build` (`cli.py`) and the producer stamp every manifest carries (`provenance.py`) |
| `src/nzk_health/scrape/` | The KOSIS collector for the four tables the health baseline reads (`kosis.py`) |
| `src/nzk_health/admin_units/` | The pinned 2021 행정동 map, its KOSTAT/MOIS code crosswalk and the 229 admin units (`boundaries.py`), and the assignment of every KOSIS row of any year to them (`districts.py`) |
| `src/nzk_health/health_baseline/` | Population and baseline mortality rates by admin unit, age band and year (`tables.py`), Korea's WPP 2024 death rates (`wpp.py`), and the files APHIAM reads (`output.py`) |
| `src/nzk_health/config/` | Where the reference tables and the workspace are (`paths.py`) |
| `src/nzk_health/reference/` | The Korean CRFs and their evidence, and Korea's WPP 2024 death rates |
| `docs/` | The health baseline for APHIAM (`health_baseline.md`), data provenance (`data_provenance.md`), the decision log (`decisions.csv`) and open work (`roadmap.md`) |
| `tests/` | `make test`, one file per module (`test_<step>_<module>.py`) |

Each folder in `src/nzk_health/` has a README that says what it reads, what it writes and
which decisions it applies.

Downloads and generated files go under a workspace root and stay untracked. The root is the
current directory unless `NZK_HEALTH_HOME` names another.

## Licenses

The code and the project's own documentation are under the MIT license ([`LICENSE`](LICENSE)).
The MIT license does not cover third-party data. The packaged reference tables
(`src/nzk_health/reference/`) carry values taken from published papers and from the UN's
World Population Prospects 2024:

| Table | Third-party content | Source | License or attribution |
|---|---|---|---|
| `korean_crfs.csv` and `korean_crf_evidence.csv` | Hazard ratios and β per µg/m³ with their 95% CIs, age ranges and counterfactuals of four Korean CRFs | Byun et al. 2024, Kim et al. 2020, Lim et al. 2020, Kim et al. 2025 (Table 2) and Hoek et al. 2013. Each row gives its `source_url` | Published facts, cited. The HRAPIE row's β 95% CI is not a published number. It is a normal approximation derived from Hoek et al. (2013)'s 95% interval (4.1-8.4% per 10 µg/m³): 0.006015 ± 1.96 × 0.001033, where 0.001033 is that interval's standard error on the log scale (see `src/nzk_health/reference/README.md`) |
| `wpp2024_korea_death_rates.csv` | Korea's deaths, mid-year population and death rate by year (2024 to 2100) and age band | United Nations, Department of Economic and Social Affairs, Population Division (2024). World Population Prospects 2024, Online Edition (medium variant) | CC BY 3.0 IGO. Changed from the UN's files: Korea only, WPP's ages summed into this package's age bands, and deaths divided by population |

The data the build downloads are not packaged. Both sources allow redistribution with credit.

- **KOSIS** (Statistics Korea, 국가데이터처). Its usage guide
  (https://kosis.kr/serviceInfo/useGuide.do) lets anyone use, reuse and redistribute KOSIS
  statistics, commercially or not, as long as the source is stated and the figures are not
  changed or distorted. The source names the producing agency, the survey, the compilation
  date, the date retrieved, the table title and its URL. `data/raw/kosis/metadata*.json`
  records the date retrieved.
- **vuski/admdongkor** `ver20211001`, CC BY 4.0, from Statistics Korea SGIS boundaries under
  KOGL Type 1. Its `LICENSE-DATA` (section 3) asks users to keep this notice: "This data is derived from administrative-dong boundaries released by Statistics Korea SGIS (https://sgis.kostat.go.kr) under KOGL Type 1, modified by vuski/admdongkor (https://github.com/vuski/admdongkor), distributed under CC BY 4.0."

The health baseline is built from both and from the packaged WPP 2024 table, so credit KOSIS,
admdongkor and the UN's World Population Prospects 2024 when you publish it.

## Development

`make check` formats, lints and runs the tests. [`AGENTS.md`](AGENTS.md) holds the
repository's conventions. The KOSIS collector was extracted from APHIAM at commit `4b7fbe7`.
