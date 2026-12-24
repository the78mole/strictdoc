"""
Runs the shell scripts of the GitHub Actions workflow from the user guide.

The scripts work on a local Git repository. A fake gh command records the calls.

@relation(SDOC-SRS-221, scope=file)
"""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

import pytest
import yaml

STRICTDOC_ROOT_PATH = Path(__file__).resolve().parents[5]

pytestmark = pytest.mark.skipif(
    os.name == "nt"
    or any(shutil.which(tool_) is None for tool_ in ("bash", "git", "jq")),
    reason="Requires bash, git, and jq.",
)

DOCUMENT = """\
[DOCUMENT]
TITLE: Document

[REQUIREMENT]
UID: REQ-1
TITLE: First requirement

[REQUIREMENT]
UID: REQ-2
TITLE: Second requirement
"""

FAKE_GH = """\
#!/usr/bin/env bash
printf '%s\\n' "$*" >> "$FAKE_GH_LOG"
while [ $# -gt 0 ]; do
  if [ "$1" = "--body-file" ]; then cat "$2" >> "$FAKE_GH_LOG"; fi
  case "$1" in
    */permission) echo "$FAKE_PERMISSION" ;;
    create) [ "$FAKE_PR_FAILS" = 1 ] && exit 1; echo "https://pr" ;;
    list) printf '%s' "$FAKE_OPEN_PR" ;;
  esac
  shift
done
exit 0
"""


def _load_scripts() -> Tuple[str, str]:
    user_guide = (
        STRICTDOC_ROOT_PATH / "docs" / "strictdoc_01_user_guide.sdoc"
    ).read_text(encoding="utf8")
    match = re.search(
        r"\n\n(    name: Requirement review\n.*?)\n\n(?=\S)",
        user_guide,
        re.DOTALL,
    )
    assert match is not None
    workflow = yaml.safe_load(
        "\n".join(line_[4:] for line_ in match.group(1).split("\n"))
    )
    steps = workflow["jobs"]["apply-review"]["steps"]
    # The issue text must not become a part of a script.
    for step_ in steps:
        assert "${{" not in step_.get("run", "")
    return steps[0]["run"], steps[-1]["run"]


def _update_title(uid: str, old_value: str, new_value: str) -> Dict[str, Any]:
    return {
        "op": "update_node",
        "document_path": "input.sdoc",
        "node": {"uid": uid, "mid": None},
        "node_type": "REQUIREMENT",
        "base_hash": "sha256:0",
        "fields": [
            {
                "name": "TITLE",
                "index": 0,
                "old_value": old_value,
                "new_value": new_value,
            }
        ],
    }


class WorkflowRunner:
    def __init__(self, path: Path) -> None:
        self.repository = path / "repository"
        self.origin = path / "origin.git"
        self.log = path / "gh.log"
        self.log.touch()
        bin_path = path / "bin"
        runner_temp = path / "runner_temp"
        for path_ in (self.repository, bin_path, runner_temp):
            path_.mkdir()
        fake_gh = bin_path / "gh"
        fake_gh.write_text(FAKE_GH, encoding="utf8")
        fake_gh.chmod(0o755)
        fake_strictdoc = bin_path / "strictdoc"
        fake_strictdoc.write_text(
            f'#!/usr/bin/env bash\nexec "{sys.executable}" '
            f'"{STRICTDOC_ROOT_PATH}/strictdoc/cli/main.py" "$@"\n',
            encoding="utf8",
        )
        fake_strictdoc.chmod(0o755)
        (self.repository / "input.sdoc").write_text(DOCUMENT, encoding="utf8")
        self.environment = {
            **os.environ,
            "PATH": f"{bin_path}{os.pathsep}{os.environ['PATH']}",
            "PYTHONPATH": str(STRICTDOC_ROOT_PATH),
            "FAKE_GH_LOG": str(self.log),
            "FAKE_PERMISSION": "write",
            "FAKE_OPEN_PR": "",
            "FAKE_PR_FAILS": "0",
            "GIT_AUTHOR_NAME": "Test",
            "GIT_AUTHOR_EMAIL": "test@example.com",
            "GIT_COMMITTER_NAME": "Test",
            "GIT_COMMITTER_EMAIL": "test@example.com",
            "GITHUB_OUTPUT": str(path / "output"),
            "GITHUB_EVENT_PATH": str(path / "event.json"),
            "RUNNER_TEMP": str(runner_temp),
            "GH_REPO": "owner/name",
            "ISSUE": "12",
            "BASE": "main",
            "BRANCH": "requirement-review/issue-12",
            "SENDER": "reviewer",
            "STRICTDOC_INPUT": ".",
            "RUN_URL": "https://run",
        }
        self.git("init", "--quiet", "--bare", str(self.origin))
        self.git("init", "--quiet", "--initial-branch=main")
        self.git("remote", "add", "origin", str(self.origin))
        self.git("add", ".")
        self.git("commit", "--quiet", "-m", "Initial commit")

    def git(self, *arguments: str) -> str:
        return subprocess.run(
            ["git", *arguments],
            cwd=self.repository,
            env=self.environment,
            check=True,
            capture_output=True,
            text=True,
        ).stdout

    def run_script(self, script: str) -> int:
        # GitHub Actions runs a script with "bash -e".
        return subprocess.run(
            ["bash", "-e", "-c", script],
            cwd=self.repository,
            env=self.environment,
            check=False,
        ).returncode

    def write_issue(self, changes: List[Dict[str, Any]]) -> None:
        content = json.dumps(
            {
                "schema": "strictdoc-static-editing-changes",
                "version": 1,
                "changes": changes,
            }
        )
        body = (
            "<!-- strictdoc-static-editing-changes -->\n"
            f"```json\n{content}\n```\n"
        )
        Path(self.environment["GITHUB_EVENT_PATH"]).write_text(
            json.dumps({"issue": {"body": body}}), encoding="utf8"
        )

    def read_log(self) -> str:
        return self.log.read_text(encoding="utf8")

    def is_applied(self) -> bool:
        path_to_output = Path(self.environment["GITHUB_OUTPUT"])
        return path_to_output.exists() and "apply=true" in (
            path_to_output.read_text(encoding="utf8")
        )


@pytest.fixture
def runner(tmp_path: Path) -> WorkflowRunner:
    return WorkflowRunner(tmp_path)


def test_01_sender_with_write_access(runner: WorkflowRunner) -> None:
    check_script, _ = _load_scripts()
    assert runner.run_script(check_script) == 0
    assert runner.is_applied()
    assert "issue comment" not in runner.read_log()


def test_02_sender_without_write_access(runner: WorkflowRunner) -> None:
    check_script, _ = _load_scripts()
    runner.environment["FAKE_PERMISSION"] = "read"
    assert runner.run_script(check_script) == 0
    assert not runner.is_applied()
    assert "add the label `apply-review`" in runner.read_log()


def test_03_open_pull_request_exists(runner: WorkflowRunner) -> None:
    check_script, _ = _load_scripts()
    runner.environment["FAKE_OPEN_PR"] = "https://pr"
    assert runner.run_script(check_script) == 0
    assert not runner.is_applied()
    assert "exists already: https://pr" in runner.read_log()


def test_04_complete_review(runner: WorkflowRunner) -> None:
    _, apply_script = _load_scripts()
    runner.write_issue(
        [_update_title("REQ-1", "First requirement", "$(touch pwned) `id`")]
    )
    assert runner.run_script(apply_script) == 0
    log = runner.read_log()
    assert (
        "pr create --base main --head requirement-review/issue-12 "
        "--title Requirement review (#12)"
    ) in log
    assert "Closes #12\n\n### Changed\n\n- `REQ-1: $(touch pwned) 'id'`" in log
    assert "issue comment" not in log
    # The commit contains only the changed document.
    assert not (runner.repository / "pwned").exists()
    assert runner.git(
        "diff", "--name-only", "main", "origin/requirement-review/issue-12"
    ).split() == ["input.sdoc"]


def test_05_review_with_conflict(runner: WorkflowRunner) -> None:
    _, apply_script = _load_scripts()
    runner.write_issue(
        [
            _update_title("REQ-1", "First requirement", "New title"),
            _update_title("REQ-2", "Old title", "New title"),
        ]
    )
    assert runner.run_script(apply_script) == 0
    log = runner.read_log()
    assert "Closes" not in log
    assert "Part of #12. Some changes were not applied." in log
    assert "issue comment 12" in log
    assert "### Not applied\n\n- `REQ-2" in log


def test_06_review_without_effect(runner: WorkflowRunner) -> None:
    _, apply_script = _load_scripts()
    runner.write_issue([_update_title("REQ-2", "Old title", "New title")])
    assert runner.run_script(apply_script) == 0
    log = runner.read_log()
    assert "pr create" not in log
    assert "The review changes no document." in log


def test_07_invalid_review(runner: WorkflowRunner) -> None:
    _, apply_script = _load_scripts()
    Path(runner.environment["GITHUB_EVENT_PATH"]).write_text(
        json.dumps({"issue": {"body": "No changes"}}), encoding="utf8"
    )
    assert runner.run_script(apply_script) == 1
    assert "cannot apply the review: https://run" in runner.read_log()


def test_08_pull_request_is_not_allowed(runner: WorkflowRunner) -> None:
    _, apply_script = _load_scripts()
    runner.write_issue(
        [_update_title("REQ-1", "First requirement", "New title")]
    )
    runner.environment["FAKE_PR_FAILS"] = "1"
    assert runner.run_script(apply_script) == 1
    assert "has not created the pull request" in runner.read_log()
