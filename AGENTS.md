# nzk-health Agent Instructions

A task in this repository is complete only when it follows these conventions.

- Always run `make format`, `make lint`, and `make test` before finishing.
- Do not hardcode absolute or machine-specific paths. Downloads and generated
  tables go under the workspace root from `nzk_health.config.paths`, and the caller
  sets that root with `NZK_HEALTH_HOME`. Reference tables ship in
  `src/nzk_health/reference/`.
- Never alter a downloaded KOSIS response or the boundary file. Boundary
  harmonization happens on the normalized tables, and every rule that moves a
  district is in `admin_units/districts.py` with the reason beside it.
- Join districts only through the crosswalk in `admin_units/boundaries.py`, because KOSTAT
  and MOIS codes reuse the same five digits for different districts.
- Keep `KOSIS_API_KEY` out of Git, logs, error messages, and metadata.
- Anything under `data/` is downloaded or generated and stays untracked.
- APHIAM reads the health baseline (`aphiam/health-baseline/1`, see
  `docs/health_baseline.md`). Renaming a required column, or changing its type, unit, or
  meaning, breaks APHIAM. For such a change, bump the schema version, update
  `docs/health_baseline.md` and coordinate with APHIAM. Adding optional columns or files
  does not break it.
- Exposure, population totals and the health impact function belong in APHIAM.
  Keep InMAP and GCAM code out of this package.
- Delete superseded scripts and outputs rather than leaving them behind (Git keeps the
  history), and say so in the summary.
- Keep the docs in step with the structure. A new or moved module updates its folder
  README and the README layout table, and a schema change goes in
  `docs/health_baseline.md`. `tests/test_docs_layout.py` checks the folder READMEs, the
  module headers and the decision log.
- **Terminology.** Use the terms in APHIAM's `docs/glossary.md` (the shared
  glossary, with BibTeX in `docs/glossary.bib`), and cite its source for a term at
  first use. New terms go to APHIAM by pull request.

## Layout

- **Top level by type:** `src/`, `tests/`, `docs/` and these loose files only: `README.md`,
  `LICENSE`, `CITATION.cff`, `pyproject.toml`, `Makefile`, `AGENTS.md`, `.gitignore`, `.env.example`. Inside
  packages, `__init__.py` may also sit loose.
- **Code by step,** one folder each in `src/nzk_health/`: `run/` (the `nzk-health build`
  command and the producer stamp), `scrape/` (the KOSIS tables), `admin_units/` (the admin
  units and boundary harmonization), `health_baseline/` (population, baseline mortality rates
  and the files APHIAM reads), `config/` (paths) and `reference/` (the packaged tables).
- **Tests:** one flat `tests/` folder, each file named `test_<step>_<module>.py`.
  `test_docs_layout.py` checks the repository itself. `conftest.py` holds the shared
  builders.
- **Docs:** `docs/health_baseline.md` (the APHIAM interface), `docs/data_provenance.md`,
  `docs/decisions.csv` and `docs/roadmap.md` (open work).
- **Names** are lowercase snake_case, say what is inside, and carry no version, "new", "old"
  or "final".

## Who writes what

- Agents write code, code comments and module headers. Every module starts with a docstring:
  one line on what it does, then `Reads:`, `Writes:` and `Decisions:` (IDs and short names,
  or `none`).
- Every package folder and `reference/` has a `README.md` with these headings, in this order:
  What this step does, Reads, Writes, How the files fit together, Decisions, Start reading at.
- Every non-code file (READMEs, `docs/`, `decisions.csv` sentences) is interim until the
  project owner rewrites it in his own words. Once he has, agents suggest changes rather than
  edit it.
- The project owner decides modeling choices. Lay out the options with their numbers, and
  never record a decision in his name.

## Decisions

- Every modeling choice is a row of `docs/decisions.csv`: `decided`, `open` or `withdrawn`,
  with its home folder and the code that implements it. The columns are nzk-emissions'.
- IDs are `health-`, a topic letter (A admin units and boundary harmonization, P population,
  M baseline mortality rates, C Korean CRFs, L layout and logs) and the next number in that
  topic, for example `health-P4`. Other repositories cite them with the prefix.
- The README of a decision's home folder lists it in its Decisions table (ID, short name,
  status, where in the code). Code cites it as `ID (short-name)`, for example
  `health-A3 (boundary-harmonization-rules)`.
- A rule the code already applies has status `open` until the project owner confirms it.
