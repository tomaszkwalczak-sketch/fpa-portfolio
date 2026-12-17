"""CLD-07/08 precondition: the job image holds exactly what the two jobs need and nothing else (owner condition for making the
GHCR package public). No database and no Docker are needed: the test reads the Dockerfile and its ignore file, builds the very tree
the Dockerfile copies into a temporary folder, and imports both jobs from it.
"""

import re
import subprocess
import sys
from pathlib import Path

import helpers

DATABASE_DIR = Path(__file__).resolve().parent.parent
DOCKERFILE = DATABASE_DIR / "jobs" / "Dockerfile"
IGNOREFILE = DATABASE_DIR / "jobs" / "Dockerfile.dockerignore"
FORBIDDEN = re.compile(r"(^|/)(\.env[^/]*|tests?|migrations|legacy|out|derived|\.git[^/]*|\.venv|__pycache__)(/|$)|\.(csv|gz|bak|pem|key|pbix|pbip)$", re.I)


def copy_lines() -> list[tuple[list[str], str]]:
    return helpers.job_image_copy_lines()


def copied_files() -> list[str]:
    """Paths (relative to the repository root) that the Dockerfile copies."""
    return [source for sources, _ in copy_lines() for source in sources]


def test_the_image_copies_an_explicit_list_never_a_directory():
    sources = copied_files()
    assert sources, "the Dockerfile has COPY lines"
    for source in sources:
        assert "*" not in source and not source.endswith("/") and source != ".", f"COPY must name files, not '{source}'"
        assert (DATABASE_DIR.parent / source).is_file(), f"{source} does not exist"
    assert "ADD " not in DOCKERFILE.read_text(encoding="utf-8")


def test_nothing_forbidden_is_copied():
    for source in copied_files():
        assert not FORBIDDEN.search(source), f"{source} must not be in the image"
    allowed_dirs = {"database/jobs", "database/seed", "database/tools"}
    assert {str(Path(s).parent).replace("\\", "/") for s in copied_files()} <= allowed_dirs


def test_the_ignore_file_denies_everything_except_the_copied_files():
    lines = [ln.strip() for ln in IGNOREFILE.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")]
    assert lines[0] == "*", "deny by default"
    allowed = {ln[1:] for ln in lines if ln.startswith("!")}
    assert allowed == set(copied_files()), "the ignore file allows exactly the files the Dockerfile copies"


def test_both_jobs_import_from_the_copied_tree_alone(tmp_path):
    """Build the image's tree in a temp folder (only the COPY list) and import both jobs from it in a fresh interpreter."""
    app = helpers.stage_job_image(tmp_path)
    code = "import sys; sys.path.insert(0, 'jobs'); import rollforward, nightly_cleanup, jobcommon, azure_auth; print('imports ok')"
    result = subprocess.run([sys.executable, "-I", "-c", code.replace("sys.path.insert(0, 'jobs');", f"sys.path.insert(0, r'{app / 'jobs'}');")],
                            cwd=app, capture_output=True, text=True, check=False)
    assert result.returncode == 0 and "imports ok" in result.stdout, result.stderr[-800:]


def test_no_secret_or_password_is_baked_into_the_image_files():
    for source in copied_files():
        text = (DATABASE_DIR.parent / source).read_text(encoding="utf-8", errors="ignore")
        assert not re.search(r"(?i)(password|pwd)\s*=\s*['\"]?[A-Za-z0-9]{8,}", text), f"{source} looks like it holds a password"
        assert "AccountKey=" not in text and "SharedAccessSignature" not in text
