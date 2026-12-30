"""Exercise the complete offline page in Chromium. Playwright is a dev dependency."""

import codecs
import json
import os
import tempfile
import unittest
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from leasebrief import MAX_BYTES, as_text, summarize
from tools.build_offline import ROOT, build

EXAMPLE = (ROOT / "examples/office.txt").read_text(encoding="utf-8")
CAPTURE = """Windows IP Configuration
   Host Name . . . . : PRIVATE-PC
Ethernet adapter PRIVATE-ADAPTER:
   Description . . . : <em>PRIVATE</em>
   DHCP Enabled. . . : Yes
   IPv4 Address. . . : 169.254.5.8(Preferred)
   DNS Servers . . . : 192.0.2.1 (Unencrypted)
                       fe80::53%6 (Unencrypted)
"""
REPORT = summarize(CAPTURE)
TEXT = as_text(REPORT)
JSON = json.dumps(REPORT, indent=2)


class BrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.file = Path(temp.name) / "leasebrief-offline.html"
        cls.file.write_text(build(), encoding="utf-8", newline="\n")
        pw = sync_playwright().start()
        cls.addClassCleanup(pw.stop)
        cls.browser = pw.chromium.launch(executable_path=os.getenv("CHROME_BIN"))
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        context = self.browser.new_context(offline=True, accept_downloads=True)
        self.addCleanup(context.close)
        self.page = context.new_page()
        self.page.set_default_timeout(5000)
        self.errors, self.requests = [], []
        self.page.on("pageerror", lambda err: self.errors.append(str(err)))
        self.page.on("request", lambda req: self.requests.append(req.url))
        if os.getenv("LEASEBRIEF_IN_MEMORY"):
            self.page.set_content(self.file.read_text(encoding="utf-8"))
        else:
            self.page.goto(self.file.as_uri())
        self.input = self.page.locator("#capture")
        expect(self.page.locator("#summarize")).to_be_disabled()

    def tearDown(self):
        self.assertFalse(self.errors)
        unexpected = [url for url in self.requests if url != self.file.as_uri()]
        self.assertFalse(unexpected, unexpected)

    def assert_cleared(self):
        expect(self.input).to_have_value("")
        expect(self.page.locator("#file")).to_have_value("")
        self.assertNotIn("PRIVATE", self.page.locator("body").inner_text())

    def open_file(self, data):
        self.page.locator("#file").set_input_files(
            {"name": "PRIVATE.txt", "mimeType": "text/plain", "buffer": data}
        )

    def check_save(self, filename, content):
        with self.page.expect_download() as event:
            self.page.locator("#save").click()
        download = event.value
        self.assertEqual(download.suggested_filename, filename)
        self.assertEqual(download.path().read_text(encoding="utf-8"), content + "\n")

    def test_tentative_address_does_not_prompt_for_a_lease(self):
        self.input.fill(CAPTURE.replace("(Preferred)", "(Tentative)"))
        self.page.locator("#summarize").click()
        self.assert_cleared()
        overview = self.page.locator("#overview")
        expect(overview).to_contain_text("Tentative")
        expect(overview).not_to_contain_text("Check the lease")
        expect(overview).not_to_contain_text("169.254")

    def test_paste_review_copy_and_save(self):
        self.page.evaluate("""Object.defineProperty(navigator, 'clipboard', {
          value: {writeText: async text => { window.copied = text; }}
        })""")
        self.page.locator("#copy-command").click()
        self.assertEqual(self.page.evaluate("window.copied"), "ipconfig /all")
        self.input.fill(CAPTURE)
        self.input.press("Control+Enter")
        expect(self.page.locator("#cleared")).to_be_visible()
        self.assert_cleared()
        expect(self.page.locator("#overview")).to_contain_text("IPv4, IPv6")
        expect(self.page.locator("#sample-tag")).to_be_hidden()
        for view, expected, filename in (
            ("text", TEXT, "leasebrief.txt"),
            ("json", JSON, "leasebrief.json"),
        ):
            self.page.locator(f'[data-view="{view}"]').click()
            self.assertEqual(self.page.locator("#raw-report").text_content(), expected)
            self.page.locator("#copy-report").click()
            self.assertEqual(self.page.evaluate("window.copied"), expected)
            self.check_save(filename, expected)
        self.page.locator("#new").click()
        expect(self.input).to_be_focused()
        expect(self.page.locator("#output-actions")).to_be_hidden()
        self.assertEqual(self.page.locator("#raw-report").text_content(), "")
        self.assertEqual(self.page.locator("#overview").text_content(), "")

    def test_files_and_clipboard_fallback(self):
        self.page.evaluate("Object.defineProperty(navigator, 'clipboard', {value: undefined})")
        for data in (
            CAPTURE.encode(),
            CAPTURE.encode("utf-8-sig"),
            CAPTURE.encode("utf-16"),
            codecs.BOM_UTF16_BE + CAPTURE.encode("utf-16-be"),
        ):
            self.open_file(data)
            expect(self.page.locator("#cleared")).to_be_visible()
            self.assert_cleared()
            self.page.locator("#copy-report").click()
            expect(self.page.locator("#announce")).to_contain_text("selected")
            self.assertEqual(self.page.evaluate("getSelection().toString()"), TEXT)
            self.page.locator("#new").click()

    def test_malformed_and_oversized(self):
        self.input.fill("PRIVATE: not a capture")
        self.page.locator("#summarize").click()
        expect(self.page.locator("#error")).to_contain_text("English")
        self.assert_cleared()
        self.open_file(CAPTURE.encode() + b"x" * MAX_BYTES)
        expect(self.page.locator("#error")).to_contain_text("1 MiB")
        self.assert_cleared()
        self.input.fill("é" * (MAX_BYTES // 2 + 1))
        expect(self.page.locator("#error")).to_be_visible()
        self.assert_cleared()
        self.open_file(CAPTURE.encode().ljust(MAX_BYTES))
        expect(self.page.locator("#cleared")).to_be_visible()
        self.assert_cleared()
        self.open_file(b"PRIVATE")
        expect(self.page.locator("#error")).to_contain_text("English")
        expect(self.page.locator("#output-actions")).to_be_hidden()
        self.assert_cleared()

    def test_example_is_separate_and_pagehide_clears_input(self):
        self.page.locator("#preview").click()
        expect(self.input).not_to_be_editable()
        expect(self.page.locator("#sample-tag")).to_be_visible()
        expect(self.page.locator(".record")).to_have_count(3)
        expect(self.page.locator("#overview")).to_contain_text("Adapter 3 (disconnected)")
        self.check_save("leasebrief-example.txt", as_text(summarize(EXAMPLE)))
        self.page.locator("#try-own").click()
        expect(self.input).to_be_editable()
        self.assert_cleared()
        self.input.fill(CAPTURE)
        self.page.evaluate("window.dispatchEvent(new Event('pagehide'))")
        self.assert_cleared()
        self.page.locator("#help").click()
        expect(self.page.get_by_role("dialog")).to_be_visible()
        self.page.keyboard.press("Escape")
        expect(self.page.get_by_role("dialog")).to_be_hidden()

    def test_scope_applies_to_review_preview_clipboard_and_download(self):
        self.page.evaluate("""Object.defineProperty(navigator, 'clipboard', {
          value: {writeText: async text => { window.copied = text; }}
        })""")
        self.input.fill(EXAMPLE + CAPTURE)
        self.page.locator("#summarize").click()
        scope = self.page.get_by_label("Adapters to include")
        scope.select_option(label="Adapter 2")
        self.assert_cleared()
        expect(self.page.locator(".record")).to_have_count(1)
        expect(self.page.locator("#overview")).to_contain_text("Adapter 2")
        selected = summarize(EXAMPLE)[1:2]
        self.page.locator("#copy-report").click()
        self.assertEqual(self.page.evaluate("window.copied"), as_text(selected))
        self.page.locator('[data-view="json"]').click()
        self.assertEqual(json.loads(self.page.locator("#raw-report").text_content()), selected)
        self.check_save("leasebrief.json", json.dumps(selected, indent=2))
        scope.select_option(label="Adapter 3")
        self.assertEqual(
            json.loads(self.page.locator("#raw-report").text_content()), summarize(EXAMPLE)[2:]
        )
        scope.select_option(label="All 4 adapters")
        self.assertEqual(
            json.loads(self.page.locator("#raw-report").text_content()),
            summarize(EXAMPLE + CAPTURE),
        )
        self.page.locator("#new").click()
        expect(scope).to_be_hidden()
        self.open_file(CAPTURE.encode())
        expect(scope).to_be_hidden()
        expect(self.page.locator("#overview")).to_contain_text("Adapter 1")

    def test_narrow_screens_and_complete_large_export(self):
        for width in (320, 390, 810, 900, 1366):
            self.page.set_viewport_size({"width": width, "height": 740})
            self.page.locator("#example" if width <= 810 else "#preview").click()
            for view in ("review", "json", "text"):
                self.page.locator(f'[data-view="{view}"]').click()
                self.assertLessEqual(
                    self.page.evaluate("document.documentElement.scrollWidth"), width
                )
            self.page.locator("#try-own").click()
        self.open_file((CAPTURE * 55).encode())
        expect(self.page.locator(".record")).to_have_count(50)
        expect(self.page.locator("#overview")).to_contain_text("50 of 55")
        self.page.locator('[data-view="json"]').click()
        self.assertEqual(
            json.loads(self.page.locator("#raw-report").text_content()),
            summarize(CAPTURE * 55),
        )
        self.page.get_by_label("Adapters to include").select_option(label="Adapter 55")
        self.assertEqual(
            json.loads(self.page.locator("#raw-report").text_content()),
            summarize(CAPTURE * 55)[-1:],
        )


if __name__ == "__main__":
    unittest.main()
