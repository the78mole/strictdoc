"""
Reads the changes of the static editor from the text of a GitHub issue and
writes a Markdown report about the applied changes.

The static editor submits a review as a GitHub issue. The issue text contains
a marker line, followed by a fenced code block with the changes. The info
string of the code block names the encoding: "json" for plain JSON, or
"gzip-base64" for a review that is too long for an issue as plain JSON.

Anyone who can create an issue controls this text and the values in the
report. The report therefore writes all these values as code spans. GitHub
does not process a mention, a link, or a closing keyword in a code span.

@relation(SDOC-SRS-221, scope=file)
"""

import base64
import binascii
import re
import zlib
from typing import List

from strictdoc.features.static_editing.apply_changes import (
    OPERATION_CREATE_NODE,
    OPERATION_DELETE_NODE,
    ChangeResult,
    ChangesFileError,
    ChangeStatus,
)

REVIEW_ISSUE_MARKER = "<!-- strictdoc-static-editing-changes -->"

# Protects the command against a small issue that decompresses to a huge text.
MAX_DECOMPRESSED_SIZE = 50 * 1024 * 1024

# GitHub accepts up to 65536 characters in the description of a pull request.
# The report has up to five sections. The limits leave space for the text that
# the workflow adds.
MAX_REPORT_ENTRIES = 100
MAX_REPORT_SECTION_LENGTH = 12000
MAX_REPORT_VALUE_LENGTH = 150

_CHANGES_BLOCK_PATTERN = re.compile(
    r"^" + re.escape(REVIEW_ISSUE_MARKER) + r"[ \t]*$"
    r".*?^```(?P<encoding>json|gzip-base64)[ \t]*\n"
    r"(?P<content>.*?)\n```[ \t]*$",
    re.DOTALL | re.MULTILINE,
)


def extract_changes_from_review_issue(issue_text: str) -> str:
    """
    Return the JSON text of the changes in the issue text.
    """
    match = _CHANGES_BLOCK_PATTERN.search(issue_text.replace("\r\n", "\n"))
    if match is None:
        msg = "The issue text contains no changes of the static editor."
        raise ChangesFileError(msg)
    content = match.group("content")
    if match.group("encoding") == "json":
        return content
    try:
        compressed_content = base64.b64decode(
            "".join(content.split()), validate=True
        )
        # The value 31 selects the gzip format.
        decompressor = zlib.decompressobj(wbits=31)
        decompressed_content = decompressor.decompress(
            compressed_content, MAX_DECOMPRESSED_SIZE
        )
        if not decompressor.eof:
            msg = "The compressed changes are incomplete or too large."
            raise ChangesFileError(msg)
        return decompressed_content.decode("utf-8")
    except (binascii.Error, zlib.error, UnicodeDecodeError) as exception_:
        msg = f"Cannot decompress the changes: {exception_}."
        raise ChangesFileError(msg) from exception_


def create_review_report(results: List[ChangeResult]) -> str:
    """
    Create a Markdown list of the changed, new, and deleted nodes, and of the
    changes that were not applied.
    """
    applied = [
        result_ for result_ in results if result_.status == ChangeStatus.APPLIED
    ]
    sections = [
        (
            "Changed",
            [
                result_
                for result_ in applied
                if result_.operation
                not in (OPERATION_CREATE_NODE, OPERATION_DELETE_NODE)
            ],
        ),
        (
            "New",
            [
                result_
                for result_ in applied
                if result_.operation == OPERATION_CREATE_NODE
            ],
        ),
        (
            "Deleted",
            [
                result_
                for result_ in applied
                if result_.operation == OPERATION_DELETE_NODE
            ],
        ),
        (
            "Already in the documents",
            [
                result_
                for result_ in results
                if result_.status == ChangeStatus.ALREADY_APPLIED
            ],
        ),
        (
            "Not applied",
            [
                result_
                for result_ in results
                if result_.status in (ChangeStatus.CONFLICT, ChangeStatus.ERROR)
            ],
        ),
    ]
    lines: List[str] = []
    for heading_, section_results_ in sections:
        if len(section_results_) == 0:
            continue
        lines.extend([f"### {heading_}", ""])
        section_length = 0
        listed_entries = 0
        for result_ in section_results_[:MAX_REPORT_ENTRIES]:
            label = result_.node_label.removeprefix("new node ")
            if result_.node_title is not None and len(result_.node_title) > 0:
                label += f": {result_.node_title}"
            entry_lines = [f"- {_code_span(label)}"]
            if result_.status in (ChangeStatus.CONFLICT, ChangeStatus.ERROR):
                entry_lines.extend(
                    f"  - {result_.status.value}: {_code_span(message_)}"
                    for message_ in result_.messages
                )
            section_length += sum(len(line_) + 1 for line_ in entry_lines)
            if section_length > MAX_REPORT_SECTION_LENGTH:
                break
            lines.extend(entry_lines)
            listed_entries += 1
        remaining = len(section_results_) - listed_entries
        if remaining > 0:
            lines.append(f"- and {remaining} more")
        lines.append("")
    if len(lines) == 0:
        return "The review contains no changes.\n"
    return "\n".join(lines)


def _code_span(text: str) -> str:
    text = " ".join(text.split()).replace("`", "'")
    if len(text) > MAX_REPORT_VALUE_LENGTH:
        text = text[: MAX_REPORT_VALUE_LENGTH - 1] + "…"
    return f"`{text}`"
