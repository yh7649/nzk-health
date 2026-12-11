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
| `population.csv` | `admin_id, year, age_band, population, source`: resident registration 2015–2024, KOSIS projection 2025–2042. APHIAM carries population past 2042 with GCAM's |
| `mortality.csv` | `admin_id, year, age_band, endpoint, rate_per_person, deaths, source`: all-cause baseline mortality rates, registered 2015–2024, then each 2024 rate scaled by Korea's WPP 2024 death rate for its age band, 2025–2100 |
| `crfs.csv` | Korean concentration-response functions (CRFs), all sensitivity CRFs for APHIAM: three from Korean cohort studies (Byun et al. 2024, Kim et al. 2020, Lim et al. 2020) and the WHO HRAPIE / Hoek et al. 2013 coefficient, as Kim et al. 2025 use it |

[`docs/health_baseline.md`](docs/health_baseline.md) says what APHIAM may rely on and how
the boundary harmonization works. [`docs/data_provenance.md`](docs/data_provenance.md) lists
the sources and their terms.

## Changes in 0.2.0

- KOSIS publishes no district projection for 전라남도 or 세종. From 2025 their 23 admin units
  now follow KOSIS's province projection (`DT_1BPB001`, medium scenario), each with its 2024
  share of its province by age band (health-P3 (unprojected-admin-units-scaled-by-province)).
  0.1.0 held their 2024 population.
- Earlier versions held 광주's five gu at 2024 by mistake. KOSIS projects them under
  seven-digit codes, which the build dropped. 0.2.0 reads them, and any other row with data
  whose code is not five digits and is not listed now stops the build (health-A3
  (boundary-harmonization-rules)).
- `population.csv`'s `source` values are `registered`, `projected` and
  `province_projected_2024_share`. The HRAPIE CRF's ID is `hoek_2013_hrapie_all_cause`.
- A KOSIS API key that KOSIS rejects now gives a message that says to check it in `.env`,
  instead of a traceback.
- The repository has a `CITATION.cff` and a Licenses section below.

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
