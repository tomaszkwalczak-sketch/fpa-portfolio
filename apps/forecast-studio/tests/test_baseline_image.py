"""The baseline job image holds exactly what the job needs and nothing else (owner condition for making the GHCR package public).

No Docker is needed: the test reads the Dockerfile and its ignore file, builds the very tree the Dockerfile copies into a temporary
folder, and imports the job from it in a fresh interpreter. The real image is built and inspected by deploy-baseline.yml.
"""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
FOLDER = ROOT / "apps" / "forecast-studio" / "jobs" / "baseline"
DOCKERFILE = FOLDER / "Dockerfile"
IGNOREFILE = FOLDER / "Dockerfile.dockerignore"
FORBIDDEN = re.compile(
    r"(^|/)(\.env[^/]*|tests?|migrations|legacy|out|derived|\.git[^/]*|\.venv|__pycache__)(/|$)|\.(csv|gz|bak|pem|key|pbix|pbip)$", re.I
)


def copy_lines() -> list[tuple[list[str], str]]:
    text = DOCKERFILE.read_text(encoding="utf-8").replace("\\n", " ")
    out = []
    for line in text.splitlines():
        if line.startswith("COPY "):
            parts = line.split()[1:]
            out.append((parts[:-1], parts[-1]))
    return out


def copied_files() -> list[str]:
    return [s for sources, _ in copy_lines() for s in sources]


def test_the_image_copies_an_explicit_list_never_a_directory():
    sources = copied_files()
    assert len(sources) == 7, sources  # requirements.txt, 3 job files, jobcommon, migrate, azure_auth
    for s in sources:
        assert "*" not in s and not s.endswith("/") and s != ".", s
        assert (ROOT / s).is_file(), f"{s} does not exist"
    assert "ADD " not in DOCKERFILE.read_text(encoding="utf-8")


def test_nothing_forbidden_is_copied_and_only_known_folders_are_used():
    for s in copied_files():
        assert not FORBIDDEN.search(s), s
    assert {str(Path(s).parent).replace("\\", "/") for s in copied_files()} == {
        "apps/forecast-studio/jobs/baseline",
        "database/jobs",
        "database/tools",
    }


def test_the_ignore_file_denies_everything_except_the_copied_files():
    lines = [ln.strip() for ln in IGNOREFILE.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")]
    assert lines[0] == "*"
    assert {ln[1:] for ln in lines if ln.startswith("!")} == set(copied_files())


def test_the_job_imports_from_the_copied_tree_alone(tmp_path):
    """Stage /app/jobs and /app/tools exactly as the Dockerfile copies them, then import the job with only that tree on the path."""
    for sources, destination in copy_lines():  # a relative destination is relative to WORKDIR /app/jobs
        path = Path(destination) if destination.startswith("/") else Path("/app/jobs") / destination
        folder = tmp_path.joinpath(*path.parts[1:])
        if not destination.endswith("/"):  # a single file with its new name
            folder.parent.mkdir(parents=True, exist_ok=True)
            folder.write_bytes((ROOT / sources[0]).read_bytes())
            continue
        folder.mkdir(parents=True, exist_ok=True)
        for source in sources:
            (folder / Path(source).name).write_bytes((ROOT / source).read_bytes())
    jobs = tmp_path / "app" / "jobs"
    code = (
        f"import sys; sys.path.insert(0, r'{jobs}'); import baseline_job, baselinelib, jobcommon, migrate, azure_auth; print('imports ok')"
    )
    result = subprocess.run([sys.executable, "-I", "-c", code], cwd=tmp_path, capture_output=True, text=True, check=False)
    assert result.returncode == 0 and "imports ok" in result.stdout, result.stderr[-800:]
    assert (tmp_path / "app" / "tools" / "migrate.py").is_file()
    assert (jobs / "requirements.txt").is_file()


def test_requirements_are_all_pinned_exactly():
    lines = [
        ln.strip() for ln in (FOLDER / "requirements.txt").read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")
    ]
    assert "statsforecast==2.1.1" in lines and "pyodbc==5.5.0" in lines
    assert all(re.fullmatch(r"[A-Za-z0-9_.-]+==[0-9][0-9A-Za-z.]*", ln) for ln in lines), lines


def test_no_secret_or_password_is_baked_into_the_image_files():
    for s in copied_files():
        text = (ROOT / s).read_text(encoding="utf-8", errors="ignore")
        assert not re.search(r"(?i)(password|pwd)\s*=\s*['\"]?[A-Za-z0-9]{8,}", text), s
        assert "AccountKey=" not in text and "SharedAccessSignature" not in text


def test_the_api_image_lists_baseline_py_and_still_holds_no_statistics_library():
    api = ROOT / "apps" / "forecast-studio" / "api"
    assert "api/app/baseline.py" in (api / "Dockerfile").read_text(encoding="utf-8")
    assert "!apps/forecast-studio/api/app/baseline.py" in (api / "Dockerfile.dockerignore").read_text(encoding="utf-8")
    assert "statsforecast" not in (api / "requirements.txt").read_text(encoding="utf-8")
