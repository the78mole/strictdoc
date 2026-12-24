"""
@relation(SDOC-SRS-220, SDOC-SRS-221, scope=file)
"""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, List

from tests.end2end.e2e_case import E2ECase
from tests.end2end.exporter import SDocTestHTMLExporter

path_to_this_test_file_folder = Path(__file__).resolve().parent

SELECTOR_SUBMIT = '[data-testid="static-editing-submit-action"]'
SELECTOR_SETTINGS = '[data-testid="static-editing-settings-action"]'
SELECTOR_TOKEN = '[data-testid="static-editing-token"]'  # noqa: S105
SELECTOR_ERROR = '[data-testid="static-editing-submission-error"]'
SELECTOR_SUBMISSION = '[data-testid="static-editing-submission"]'


class Test(E2ECase):
    def answer_github_requests(self, status: int, answer: Any) -> None:
        """
        Replace fetch(), so that the test does not contact GitHub.
        """
        self.execute_script(
            "window.testRequests = [];"
            "window.fetch = (url, options) => {"
            "  window.testRequests.push({ url, ...options });"
            f"  return Promise.resolve(new Response("
            f"    {json.dumps(json.dumps(answer))}, {{ status: {status} }}));"
            "};"
        )

    def get_github_requests(self) -> List[Any]:
        return self.execute_script("return window.testRequests;")

    def edit_statement(self, text: str) -> None:
        self.hover('[data-testid="node-requirement"]')
        self.click('[data-testid="node-static-edit-action"]')
        self.update_text('[data-testid="form-field-STATEMENT"]', text)
        self.click('[data-testid="form-submit-action"]')
        self.assert_element('[data-testid="static-editing-preview"]')

    def apply_issue(self, body: str) -> str:
        """
        Apply the issue text to a copy of the input and return the report.
        """
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir) / "input"
            shutil.copytree(
                path_to_this_test_file_folder / "input", project_dir
            )
            path_to_issue = Path(temp_dir) / "issue.md"
            path_to_issue.write_text(body, encoding="utf8")
            path_to_report = Path(temp_dir) / "report.md"
            completed = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "strictdoc.cli.main",
                    "apply-changes",
                    str(project_dir),
                    str(path_to_issue),
                    "--report",
                    str(path_to_report),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            assert completed.returncode == 0, completed.stdout
            return path_to_report.read_text(encoding="utf8")

    def test(self) -> None:
        with SDocTestHTMLExporter(
            input_path=str(path_to_this_test_file_folder)
        ) as exporter:
            self.open(
                exporter.get_output_path_as_uri()
                + "10_submit_review/input/input.sdoc.html"
            )
            self.edit_statement("System X shall do Y within 10 ms.")

            # The submit button appears only after the user stores a token.
            self.assert_element('[data-testid="static-editing-export-action"]')
            self.assert_element_not_present(SELECTOR_SUBMIT)
            self.click(SELECTOR_SETTINGS)
            token_url = self.get_attribute(
                '[data-testid="static-editing-token-link"]', "href"
            )
            assert "target_name=example-owner" in token_url, token_url
            assert "issues=write" in token_url, token_url
            self.type(SELECTOR_TOKEN, "test-token")
            self.click('[data-testid="static-editing-token-save-action"]')
            self.assert_element_not_visible(SELECTOR_TOKEN)
            self.assert_element(SELECTOR_SUBMIT)

            # The token survives a reload. The settings do not show it.
            self.refresh()
            self.assert_element(SELECTOR_SUBMIT)
            self.click(SELECTOR_SETTINGS)
            assert self.get_attribute(SELECTOR_TOKEN, "value") == ""
            self.click(SELECTOR_SETTINGS)

            # An error of GitHub keeps the changes.
            self.answer_github_requests(401, {})
            self.click(SELECTOR_SUBMIT)
            self.assert_text("does not accept the token", SELECTOR_ERROR)
            self.assert_element('[data-testid="static-editing-preview"]')

            # Submit the review.
            self.answer_github_requests(201, {"number": 12})
            self.click(SELECTOR_SUBMIT)
            self.assert_text("Submitted as issue #12", SELECTOR_SUBMISSION)
            self.assert_element_not_present(SELECTOR_ERROR)
            assert self.get_attribute(f"{SELECTOR_SUBMISSION} a", "href") == (
                "https://github.com/example-owner/example-project/issues/12"
            )
            requests = self.get_github_requests()
            assert len(requests) == 1
            assert requests[0]["url"] == (
                "https://api.github.com/repos/example-owner/example-project"
                "/issues"
            )
            assert requests[0]["method"] == "POST"
            assert (
                requests[0]["headers"]["Authorization"] == "Bearer test-token"
            )
            issue = json.loads(requests[0]["body"])
            assert issue["title"] == "Requirement review"
            assert issue["body"].startswith(
                "### Changed\n\n- `REQ-1: Parent requirement`\n"
            ), issue["body"]
            assert "```json\n" in issue["body"]
            assert "test-token" not in issue["body"]
            assert self.apply_issue(issue["body"]) == (
                "### Changed\n\n- `REQ-1: Parent requirement`\n"
            )

            # The user cannot submit the same changes twice, also after a
            # reload.
            self.refresh()
            self.assert_text("Submitted as issue #12", SELECTOR_SUBMISSION)
            assert not self.find_element(SELECTOR_SUBMIT).is_enabled()

            # Another tab has submitted the changes or removed the token, but
            # this tab still shows an enabled button.
            submission_key = self.execute_script(
                "return Object.keys(localStorage).find((key) =>"
                " key.startsWith('strictdoc-static-editing-submission-'));"
            )
            submission = self.get_local_storage_item(submission_key)
            self.remove_local_storage_item(submission_key)
            self.refresh()
            self.assert_element(f"{SELECTOR_SUBMIT}:not([disabled])")
            self.answer_github_requests(201, {"number": 99})
            self.set_local_storage_item(submission_key, submission)
            self.click(SELECTOR_SUBMIT)
            self.assert_text("Submitted as issue #12", SELECTOR_SUBMISSION)
            assert self.get_github_requests() == []

            token_key = (
                "strictdoc-static-editing-github-token-"  # noqa: S105
                "example-owner/example-project"
            )
            self.remove_local_storage_item(submission_key)
            self.refresh()
            self.click(SELECTOR_SETTINGS)
            self.type(SELECTOR_TOKEN, "test-token")
            self.click('[data-testid="static-editing-token-save-action"]')
            self.assert_element(f"{SELECTOR_SUBMIT}:not([disabled])")
            self.answer_github_requests(201, {"number": 99})
            self.remove_local_storage_item(token_key)
            self.click(SELECTOR_SUBMIT)
            self.assert_element_not_present(SELECTOR_SUBMIT)
            assert self.get_github_requests() == []
            self.set_local_storage_item(token_key, "test-token")
            self.refresh()

            # A long review is compressed. The test sets the hidden input of the
            # field, because typing the text takes too long.
            self.hover('[data-testid="node-requirement"]')
            self.click('[data-testid="node-static-edit-action"]')
            self.assert_element('[data-testid="form-field-STATEMENT"]')
            long_text = "\n".join(f"Line {i_} äöü €." for i_ in range(8000))
            self.execute_script(
                "document.querySelector('[data-testid=\"form-field-STATEMENT\"]')"
                ".parentElement.querySelector('input[type=\"hidden\"]')"
                f".value = {json.dumps(long_text)};"
            )
            self.click('[data-testid="form-submit-action"]')
            self.assert_text_not_visible("Submitted as", "body")
            assert self.find_element(SELECTOR_SUBMIT).is_enabled()
            self.answer_github_requests(201, {"number": 13})
            self.click(SELECTOR_SUBMIT)
            self.assert_text("Submitted as issue #13", SELECTOR_SUBMISSION)
            issue = json.loads(self.get_github_requests()[0]["body"])
            assert "```gzip-base64\n" in issue["body"]
            assert len(issue["body"]) <= 65000
            assert self.apply_issue(issue["body"]) == (
                "### Changed\n\n- `REQ-1: Parent requirement`\n"
            )

            # Without a token, the submit button disappears.
            self.click(SELECTOR_SETTINGS)
            self.click('[data-testid="static-editing-token-remove-action"]')
            self.assert_element_not_present(SELECTOR_SUBMIT)
            self.assert_element('[data-testid="static-editing-export-action"]')
