"""The jobs' targets (import.md §I6, §I7a, §I7e): ci_commit, DRY_RUN everywhere the jobs call, the workflow."""

import subprocess
from pathlib import Path

import yaml

TOP = Path(__file__).resolve().parents[2]
MAKEFILE = TOP / "import" / "makefile"


def make_n(*args) -> str:
    out = subprocess.run(["make", "-n", "--no-print-directory", "-f", str(MAKEFILE), *args], cwd=TOP,
                         capture_output=True, text=True, check=True)
    return out.stdout


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


def test_ci_commit_commits_only_its_kinds_and_pushes(tmp_path):
    remote, work = tmp_path / "remote.git", tmp_path / "work"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(remote))
    git(tmp_path, "clone", "-q", str(remote), str(work))
    git(work, "config", "user.email", "t@example.org")
    git(work, "config", "user.name", "t")
    for kind in ("urlinfos", "archiveinfos"):
        (work / "import" / "infos" / kind).mkdir(parents=True)
        (work / "import" / "infos" / kind / "2026.jsonl").write_text('{"record_key": "k"}\n')
    git(work, "add", "-A")
    git(work, "commit", "-q", "-m", "start")
    git(work, "push", "-q", "-u", "origin", "main")
    for kind in ("urlinfos", "archiveinfos"):
        (work / "import" / "infos" / kind / "2026.jsonl").write_text('{"record_key": "k", "x": 1}\n')
    run = subprocess.run(["make", "-s", "-f", str(MAKEFILE), "ci_commit", "KINDS=urlinfos hfinfos", "MSG=infos: test"],
                         cwd=work, capture_output=True, text=True)
    assert run.returncode == 0, run.stdout + run.stderr
    assert git(remote, "log", "-1", "--format=%s", "main") == "infos: test"
    assert git(remote, "show", "--name-only", "--format=", "main") == "import/infos/urlinfos/2026.jsonl"
    assert "archiveinfos" in git(work, "status", "--short")  # another job's kind: left as it is
    again = subprocess.run(["make", "-s", "-f", str(MAKEFILE), "ci_commit", "KINDS=urlinfos"], cwd=work,
                           capture_output=True, text=True)
    assert "nothing to commit" in again.stdout
    dry = subprocess.run(["make", "-s", "-f", str(MAKEFILE), "ci_commit", "KINDS=archiveinfos", "DRY_RUN=1"], cwd=work,
                         capture_output=True, text=True)
    assert "dry run" in dry.stdout and git(remote, "log", "-1", "--format=%s", "main") == "infos: test"


def test_push_hf_uploads_nothing_in_a_dry_run():
    lines = make_n("push_hf", "DRY_RUN=1").splitlines()
    uploads = [line for line in lines if "hf upload" in line]
    assert len(uploads) == 3 and all(line.startswith("if true;") for line in uploads)
    assert not any("--remove-pushed" in line for line in lines)
    assert all(line.startswith("if false;") for line in make_n("push_hf").splitlines() if "hf upload" in line)


def test_archive_targets_honour_dry_run_and_the_window():
    daily = make_n("daily_archive", "DRY_RUN=1")
    assert "push_archive --days 30" in daily.replace("  ", " ") and "--dry-run" in daily
    assert "--list-needed" not in daily  # nothing brought from the dataset in a dry run
    weekly = make_n("weekly_archive", "DRY_RUN=1")
    assert "archive_metadata" in weekly and weekly.count("--dry-run") >= 2


def test_daily_and_weekly_end_with_push_hf_never_wayback_or_archive():
    for target in ("daily", "weekly"):
        recipe = [l for l in MAKEFILE.read_text().split(f"\n{target}:\n", 1)[1].split("\n\n", 1)[0].splitlines()]
        text = " ".join(recipe)
        assert "push_hf" in text and "publish" not in text and "push_wayback" not in text and "archive" not in text


def test_the_workflow_is_the_skeleton():
    wf = yaml.safe_load((TOP / ".github" / "workflows" / "mahcabdec.yml").read_text())
    fetch = wf["jobs"]["fetch"]
    assert fetch["concurrency"] == {"group": "mahcabdec-fetch", "cancel-in-progress": False}
    assert fetch["timeout-minutes"] < 360
    steps = " ".join(str(s.get("run", "")) for s in fetch["steps"])
    assert "make import" in steps and "make $MODE" in steps and 'KINDS="urlinfos downloadinfos pdfinfos hfinfos"' in steps
    text = (TOP / ".github" / "workflows" / "mahcabdec.yml").read_text()
    assert "'47 3 * * 6,0'" in text and '"47 3 * * 6,0"' in text  # the weekly string the same in MODE
    assert ' 0 * * ' not in text.replace("47 ", "")  # no cron at minute 0
