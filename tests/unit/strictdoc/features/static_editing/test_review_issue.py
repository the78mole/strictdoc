"""
@relation(SDOC-SRS-221, scope=file)
"""

import base64
import gzip
import json
from pathlib import Path

import pytest

from strictdoc.features.static_editing import review_issue
from strictdoc.features.static_editing.apply_changes import (
    ChangeResult,
    ChangesFileError,
    ChangeStatus,
    load_changes_file,
)
from strictdoc.features.static_editing.review_issue import (
    REVIEW_ISSUE_MARKER,
    create_review_report,
    extract_changes_from_review_issue,
)


def _issue(encoding: str, content: str) -> str:
    return (
        "### Changed\n\n- `REQ-1: Title`\n\n"
        f"{REVIEW_ISSUE_MARKER}\n"
        "<details><summary>Changes for StrictDoc</summary>\n\n"
        f"```{encoding}\n{content}\n```\n\n</details>\n"
    )


def _compress(text: str) -> str:
    return base64.b64encode(gzip.compress(text.encode("utf-8"))).decode()


def test_01_plain_json() -> None:
    changes = json.dumps({"value": "```json\n```\nä"}, indent=2)
    assert extract_changes_from_review_issue(_issue("json", changes)) == (
        changes
    )


def test_02_windows_line_endings() -> None:
    issue_text = _issue("json", "{\n}").replace("\n", "\r\n")
    assert extract_changes_from_review_issue(issue_text) == "{\n}"


def test_03_compressed_json() -> None:
    issue_text = _issue("gzip-base64", _compress('{"value": "ä"}'))
    assert extract_changes_from_review_issue(issue_text) == '{"value": "ä"}'


def test_04_no_changes() -> None:
    with pytest.raises(ChangesFileError, match="contains no changes"):
        extract_changes_from_review_issue("```json\n{}\n```\n")


@pytest.mark.parametrize(
    "content", ["not base64!", "bm90IGd6aXA=", _compress("{}")[:16]]
)
def test_05_invalid_compressed_content(content: str) -> None:
    with pytest.raises(ChangesFileError):
        extract_changes_from_review_issue(_issue("gzip-base64", content))


def test_06_too_large_content(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(review_issue, "MAX_DECOMPRESSED_SIZE", 100)
    with pytest.raises(ChangesFileError, match="too large"):
        extract_changes_from_review_issue(
            _issue("gzip-base64", _compress("a" * 101))
        )


def test_07_load_changes_file(tmp_path: Path) -> None:
    changes = {
        "schema": "strictdoc-static-editing-changes",
        "version": 1,
        "changes": [{"op": "update_node"}],
    }
    path_to_issue = tmp_path / "issue.md"
    path_to_issue.write_text(
        _issue("json", json.dumps(changes)), encoding="utf8"
    )
    assert load_changes_file(str(path_to_issue)) == [{"op": "update_node"}]


def test_08_report_does_not_contain_active_markdown() -> None:
    result = ChangeResult(
        document_path="input.sdoc",
        node_label="REQ-1",
        status=ChangeStatus.CONFLICT,
        messages=["` @user\ncloses #1"],
        operation="update_node",
        node_title="",
    )
    assert create_review_report([result]) == (
        "### Not applied\n\n- `REQ-1`\n  - conflict: `' @user closes #1`\n"
    )


def test_09_report_shortens_long_lists_and_values() -> None:
    results = [
        ChangeResult(
            document_path="input.sdoc",
            node_label=f"REQ-{index_}",
            status=ChangeStatus.APPLIED,
            operation="update_node",
            node_title="A" * 1000,
        )
        for index_ in range(105)
    ]
    report = create_review_report(results)
    listed_entries = report.count("- `REQ-")
    assert 50 < listed_entries < 100
    assert f"- and {105 - listed_entries} more\n" in report
    assert max(len(line_) for line_ in report.split("\n")) < 160

    for result_ in results:
        result_.node_title = "Title"
    assert "- and 5 more\n" in create_review_report(results)


def test_11_report_fits_into_a_pull_request() -> None:
    results = [
        ChangeResult(
            document_path="input.sdoc",
            node_label="A" * 1000,
            status=status_,
            messages=["B" * 1000, "C" * 1000],
            operation=operation_,
        )
        for status_, operation_ in (
            (ChangeStatus.APPLIED, "update_node"),
            (ChangeStatus.APPLIED, "create_node"),
            (ChangeStatus.APPLIED, "delete_node"),
            (ChangeStatus.ALREADY_APPLIED, "update_node"),
            (ChangeStatus.CONFLICT, "update_node"),
        )
        for _ in range(100)
    ]
    report = create_review_report(results)
    assert report.count("### ") == 5
    assert len(report) < 61000


def test_10_report_without_changes() -> None:
    assert create_review_report([]) == "The review contains no changes.\n"
