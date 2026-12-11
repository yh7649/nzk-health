"""Check that the folder READMEs, module headers and decision log agree.

- Every package folder and reference/ has a README.md with the same headings, in order.
- Every module has a header with ``Reads:``, ``Writes:`` and ``Decisions:``.
- Every row of docs/decisions.csv is well formed and points at a folder and code that exist.
- Each folder README's Decisions table lists exactly the decisions whose home is that folder.
- Every decision cited as ``ID (short-name)`` anywhere exists, with that short name.

When code moves or a decision changes, these tests fail until the docs follow.
"""

from __future__ import annotations

import ast
import csv
from datetime import date
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "src" / "nzk_health"
DECISIONS = ROOT / "docs" / "decisions.csv"
COLUMNS = [
    "id",
    "short_name",
    "decision",
    "status",
    "date",
    "decided_by_and_notes",
    "folder",
    "code",
    "in_code",
    "tables",
]
# The letter is the topic, in this order: admin units and boundary harmonization, population,
# baseline mortality rates, Korean CRFs, layout and logs.
TOPICS = "APMCL"
STATUSES = {"decided", "open", "withdrawn"}
NOT_IN_CODE = "none (not in the code)"
README_HEADINGS = [
    "What this step does",
    "Reads",
    "Writes",
    "How the files fit together",
    "Decisions",
    "Start reading at",
]
# A decision cited in prose or code: an ID, a space and its short name in parentheses.
CITATION = re.compile(r"\b(health-[A-Z][1-9]\d*) \(([a-z][a-z0-9]*(?:-[a-z0-9]+)+)\)")


def _rows() -> list[dict[str, str]]:
    with DECISIONS.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        assert reader.fieldnames == COLUMNS, f"{DECISIONS}: columns differ from {COLUMNS}"
        return list(reader)


def _readme_folders() -> list[Path]:
    """The step folders (every package folder below the root) and reference/."""
    folders = {path.parent for path in PACKAGE.rglob("__init__.py")} - {PACKAGE}
    return sorted(folders | {PACKAGE / "reference"})


def _relative(path: Path) -> str:
    return str(path.relative_to(ROOT))


def _section(text: str, heading: str) -> str:
    """The text under ``## heading``, up to the next heading of that level."""
    _, _, rest = text.partition(f"\n## {heading}\n")
    return rest.split("\n## ", 1)[0]


def _defines(path: Path, name: str) -> bool:
    """Whether the module at ``path`` defines ``name`` (a function, class or constant)."""
    pattern = rf"^(def|class) {re.escape(name)}\b|^{re.escape(name)}(: [^=]+)? ="
    return re.search(pattern, path.read_text(encoding="utf-8"), re.M) is not None


def test_every_step_folder_has_a_readme_with_the_template_headings() -> None:
    for folder in _readme_folders():
        readme = folder / "README.md"
        assert readme.is_file(), f"{_relative(folder)} has no README.md"
        headings = re.findall(r"^## (.+)$", readme.read_text(encoding="utf-8"), re.M)
        assert headings == README_HEADINGS, f"{_relative(readme)}: headings {headings}"


def test_every_module_has_a_reads_writes_decisions_header() -> None:
    for module in sorted(PACKAGE.rglob("*.py")):
        if module.name == "__init__.py":
            continue
        docstring = ast.get_docstring(ast.parse(module.read_text(encoding="utf-8"))) or ""
        missing = [key for key in ("Reads:", "Writes:", "Decisions:") if key not in docstring]
        assert not missing, f"{_relative(module)}: module docstring lacks {missing}"


def test_decision_ids_and_short_names_are_unique_and_ordered() -> None:
    ids = [row["id"].removeprefix("health-") for row in _rows()]
    assert all(re.fullmatch(rf"[{TOPICS}][1-9]\d*", i) for i in ids), ids
    keys = [(TOPICS.index(i[0]), int(i[1:])) for i in ids]
    assert keys == sorted(keys), "decisions.csv: rows are not in topic and number order"
    for topic in {i[0] for i in ids}:
        numbers = [int(i[1:]) for i in ids if i[0] == topic]
        assert numbers == list(range(1, len(numbers) + 1)), f"decisions.csv: gap in {topic}"
    names = [row["short_name"] for row in _rows()]
    assert len(set(names)) == len(names), "decisions.csv: a short name is used twice"
    bad = [n for n in names if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", n)]
    assert not bad, f"decisions.csv: short names must be lowercase-with-hyphens: {bad}"


def test_every_decision_is_complete_and_points_at_what_exists() -> None:
    for row in _rows():
        assert row["status"] in STATUSES, f"{row['id']}: status {row['status']!r}"
        date.fromisoformat(row["date"])
        for column in ("decision", "decided_by_and_notes", "folder", "code", "in_code"):
            assert row[column].strip(), f"{row['id']}: {column} is empty"
        assert (ROOT / row["folder"]).is_dir(), f"{row['id']}: no folder {row['folder']}"
        for table in filter(None, row["tables"].split("; ")):
            assert (PACKAGE / "reference" / table).is_file(), f"{row['id']}: no table {table}"
        if row["code"] == NOT_IN_CODE:
            continue
        for reference in row["code"].split("; "):
            module, _, names = reference.partition(": ")
            path = PACKAGE / module
            assert path.is_file(), f"{row['id']}: {module} does not exist"
            for name in names.split(", "):
                assert _defines(path, name), f"{row['id']}: {module} does not define {name}"


def test_each_readme_decisions_table_lists_exactly_its_folders_decisions() -> None:
    rows = _rows()
    status = {row["id"]: row["status"] for row in rows}
    for folder in _readme_folders():
        readme = folder / "README.md"
        section = _section(readme.read_text(encoding="utf-8"), "Decisions")
        table = [line for line in section.splitlines() if line.startswith("|")]
        listed = {m.group(1) for line in table for m in CITATION.finditer(line)}
        home = f"{_relative(folder)}/"
        homed = {row["id"] for row in rows if row["folder"] == home}
        assert listed == homed, f"{_relative(readme)}: lists {sorted(listed)}, not {sorted(homed)}"
        for line in table:
            for match in CITATION.finditer(line):
                assert f"| {status[match.group(1)]} |" in line, (
                    f"{_relative(readme)}: {match.group(1)} is {status[match.group(1)]}"
                )


def test_every_cited_decision_exists_with_its_short_name() -> None:
    names = {row["id"]: row["short_name"] for row in _rows()}
    files = [
        *PACKAGE.rglob("*.py"),
        *PACKAGE.rglob("README.md"),
        *(ROOT / "docs").rglob("*.md"),
        ROOT / "README.md",
        ROOT / "AGENTS.md",
    ]
    for path in sorted(files):
        # Line breaks inside a citation count as spaces.
        flat = re.sub(r"\s*\n\s*(#\s*)?", " ", path.read_text(encoding="utf-8"))
        for decision, short_name in CITATION.findall(flat):
            assert names.get(decision) == short_name, (
                f"{_relative(path)}: cites {decision} ({short_name}), but decisions.csv has "
                f"{decision} ({names.get(decision)})"
            )
