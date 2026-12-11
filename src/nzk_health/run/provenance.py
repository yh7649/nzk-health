"""Which nzk-health wrote an output: its version and the commit it was installed from.

Every output manifest carries this as ``producer``, so APHIAM can record and check the
package release a run used. A git install records its commit in pip's ``direct_url.json``.
For an editable install, git is asked in the install's own checkout.

Reads: the installed package's metadata and, for an editable install, its git checkout.
Writes: nothing (``health_baseline/output.py`` puts the record in the manifest, and the
downloads send ``user_agent``).
Decisions: none.
"""

from __future__ import annotations

from importlib import metadata
import json
from pathlib import Path
import subprocess
from urllib.parse import unquote, urlparse

DISTRIBUTION = "nzk-health"


def _git(checkout: Path, *args: str) -> str | None:
    try:
        result = subprocess.run(
            ["git", "-C", str(checkout), *args], capture_output=True, text=True, check=True
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return result.stdout.strip()


def producer() -> dict[str, object]:
    """Package, version, commit, whether the checkout had uncommitted changes, and source."""
    record: dict[str, object] = {
        "package": DISTRIBUTION,
        "version": None,
        "commit": None,
        "uncommitted_changes": None,
        "source": None,
    }
    try:
        distribution = metadata.distribution(DISTRIBUTION)
    except metadata.PackageNotFoundError:
        return record
    record["version"] = distribution.version
    direct = distribution.read_text("direct_url.json")
    if not direct:
        return record
    info = json.loads(direct)
    record["source"] = info.get("url")
    commit = info.get("vcs_info", {}).get("commit_id")
    if commit:
        record["commit"] = commit
        record["uncommitted_changes"] = False
    elif info.get("dir_info", {}).get("editable") and str(info.get("url", "")).startswith("file:"):
        checkout = Path(unquote(urlparse(info["url"]).path))
        record["commit"] = _git(checkout, "rev-parse", "HEAD")
        status = _git(checkout, "status", "--porcelain", "--untracked-files=no")
        record["uncommitted_changes"] = None if status is None else bool(status)
    return record


def user_agent() -> str:
    """``nzk-health/<version>`` for download requests, or ``nzk-health/dev`` uninstalled."""
    try:
        version = metadata.version(DISTRIBUTION)
    except metadata.PackageNotFoundError:
        version = "dev"
    return f"{DISTRIBUTION}/{version}"
