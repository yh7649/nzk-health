# reference: the Korean CRFs and their evidence

## What this step does

Holds the tables the package ships. They are tracked inputs, which code reads and never
writes. Both tables are about the Korean CRFs, the region's own sensitivity CRFs that APHIAM
runs beside its primary CRF.

## Reads

Nothing. The values are transcribed from the papers each row cites.

## Writes

Nothing. `health_baseline/output.py` copies `korean_crfs.csv` into the health baseline as
`crfs.csv`.

## How the files fit together

| Table | One row per | Columns | Source |
|---|---|---|---|
| `korean_crfs.csv` | Korean CRF (4) | APHIAM's CRF columns: `crf_id`, `endpoint`, `specification_role`, `exposure_metric`, hazard ratio and β per µg/m³ with their 95% CI, `valid_age_min`, `counterfactual_ugm3`, `status`, the evidence ID behind each parameter, `source_url`, `notes` | Byun et al. 2024, Kim et al. 2020, Lim et al. 2020, Kim et al. 2025 (Table 2) and Hoek et al. 2013 |
| `korean_crf_evidence.csv` | Piece of evidence (12) | `evidence_id`, `source_title`, `source_url`, `publication_date`, `accessed_date`, `evidence` | The same papers |

Each `evidence_id_*` column of `korean_crfs.csv` names a row of `korean_crf_evidence.csv`.
Every value is a published number from the cited papers except the HRAPIE row's β 95% CI
(0.00399032 and 0.00803968, and the hazard-ratio CI built from them). Kim et al. 2025's Table 2
gives no bounds, and these bounds are not Hoek et al. 2013's 4.1-8.4% taken on the log scale
(0.004018 and 0.008066). They are a normal approximation derived from that interval,
0.006015 ± 1.96 × 0.001033, where 0.001033 is (ln 1.084 − ln 1.041) / 3.92 / 10, its standard
error on the log scale, rounded. No published source for them has been found.

## Decisions

| Decision | Status | Where in the code |
| --- | --- | --- |
| health-C1 (korean-crfs-sensitivity-only) | decided | `korean_crfs.csv`: `specification_role`, `notes` |
| health-C2 (hoek-hrapie-crf-id) | decided | `korean_crfs.csv` and `korean_crf_evidence.csv`: IDs |
| health-C3 (korean-crfs-counterfactual-zero) | decided | `korean_crfs.csv`: `counterfactual_ugm3` |
| health-C4 (korean-crf-age-conventions) | decided | `korean_crfs.csv`: `valid_age_min` |
| health-C5 (hrapie-endpoint-all-cause) | decided | `korean_crfs.csv`: `endpoint` of the HRAPIE row |

## Start reading at

`korean_crfs.csv`, then the evidence rows its IDs name.
