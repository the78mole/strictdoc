"""
The quick choice buttons of the static editor work in the single-file export.

@relation(SDOC-SRS-218, scope=file)
"""

import os

from tests.end2end.e2e_case import E2ECase
from tests.end2end.html_single.html_single_test_exporter import (
    HTMLSingleTestExporter,
)

path_to_this_test_file_folder = os.path.dirname(os.path.abspath(__file__))

SELECTOR_FRAME = "iframe.strictdoc-html-single-frame"
SELECTOR_CHANGE_COUNT = '[data-testid="static-editing-change-count"]'
SELECTOR_PREVIEW = '[data-testid="static-editing-preview"]'


def _quick_choice(field: str, option: str) -> str:
    return f'[data-testid="node-quick-choice-{field}-{option}"]'


class Test(E2ECase):
    def enter_page(self) -> None:
        # The loader replaces the iframe on every navigation.
        self.switch_to_default_content()
        self.switch_to_frame(SELECTOR_FRAME)

    def test(self) -> None:
        with HTMLSingleTestExporter(
            input_path=path_to_this_test_file_folder
        ) as exporter:
            self.open(exporter.get_file_uri("Single_file_test.html"))
            self.enter_page()
            self.click('a[href*="input.sdoc.html"]')
            self.enter_page()
            self.assert_text("System X shall do Y.")

            self.assert_element_not_present(_quick_choice("STATUS", "Draft"))
            self.click(_quick_choice("STATUS", "Active"))
            self.assert_text("1 local change", SELECTOR_CHANGE_COUNT)
            self.assert_text("Active", SELECTOR_PREVIEW)
            self.assert_element(_quick_choice("STATUS", "Draft"))

            # The change survives a reload of the file.
            self.switch_to_default_content()
            self.refresh()
            self.enter_page()
            self.assert_text("1 local change", SELECTOR_CHANGE_COUNT)
            self.assert_element_not_present(_quick_choice("STATUS", "Active"))
