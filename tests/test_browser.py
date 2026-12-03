import os
import re
import socket
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

import pytest

from test_integration import eventually

playwright = pytest.importorskip("playwright.sync_api")


@contextmanager
def launched_browser_app(tmp_path, *options):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    host = subprocess.Popen(
        [sys.executable, "-m", "autodialer.launcher", "--data-dir", str(tmp_path),
         "--fixture-transcripts", "--no-browser", "--port", str(port), *options],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
    try:
        line = host.stdout.readline()

        url = f"http://127.0.0.1:{port}/"

        def is_ready():
            try:
                with urlopen(url, timeout=1) as response:
                    return response.status == 200
            except URLError:
                return False

        eventually(is_ready, timeout=15)
        yield url, line
    finally:
        host.terminate()
        host.communicate(timeout=10)


@pytest.fixture
def browser_host(tmp_path):
    with launched_browser_app(tmp_path, "--lan") as (url, line):
        code = re.search(r"#code=([\w-]+)", line).group(1)
        yield url, code


def test_pilot_view_from_android_uses_fixed_review_options(tmp_path):
    with launched_browser_app(tmp_path, "--pilot-host", "pilot.example.ts.net") as (url, _):
        with playwright.sync_playwright() as engine:
            browser = engine.chromium.launch(executable_path=os.getenv("AUTODIALER_TEST_CHROMIUM"))
            page = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True,
                                    has_touch=True, accept_downloads=True)
            page.goto(url)
            playwright.expect(page.get_by_role("heading", name="Verification jobs")).to_be_visible()
            playwright.expect(page.locator("#import-open")).to_be_hidden()
            playwright.expect(page.locator('[data-view="workflow"]')).to_be_hidden()
            page.get_by_role("button", name="Manual sandbox test").click()
            voice = page.get_by_role("link", name="Open Google Voice in browser")
            playwright.expect(voice).to_have_attribute("href", "https://voice.google.com/")
            playwright.expect(voice).to_have_attribute("rel", "noopener noreferrer")
            page.context.route("https://voice.google.com/**", lambda route: route.fulfill(body="Voice test page"))
            with page.context.expect_page() as opened_tab:
                voice.click()
            voice_tab = opened_tab.value
            playwright.expect(voice_tab.get_by_text("Voice test page")).to_be_visible()
            assert voice_tab.url == "https://voice.google.com/"
            voice_tab.close()
            page.get_by_label("Observed result").select_option("Expected prompt heard")
            page.get_by_label("Elapsed time in seconds (optional)").fill("47")
            page.get_by_role("button", name="Save result").click()
            playwright.expect(page.get_by_text("Manual result saved in the audit log.")).to_be_visible()
            page.get_by_role("button", name="Audit log").click()
            playwright.expect(page.get_by_text("Expected prompt heard · 47 s")).to_be_visible()
            page.get_by_role("button", name="Jobs", exact=True).click()
            page.locator("#demo").click()
            page.get_by_role("button", name="Review", exact=True).click()
            playwright.expect(page.locator("#review-audio")).to_be_visible()
            playwright.expect(page.get_by_label("Review note")).to_be_hidden()
            page.get_by_role("combobox", name="Final result").select_option("Unable to verify")
            page.get_by_role("button", name="Save review").click()
            playwright.expect(page.get_by_text("Review saved.", exact=True)).to_be_visible()
            with page.expect_download() as event:
                page.get_by_role("button", name="Export", exact=True).click()
            export = tmp_path / "pilot.csv"
            event.value.save_as(export)
            assert "Unable to verify" in export.read_text(encoding="utf-8-sig")


def test_android_viewport_pairs_and_completes_a_demo(browser_host, tmp_path):
    url, code = browser_host
    with playwright.sync_playwright() as engine:
        browser = engine.chromium.launch(executable_path=os.getenv("AUTODIALER_TEST_CHROMIUM"))
        page = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True,
                                has_touch=True, accept_downloads=True)
        page_errors = []
        page.on("pageerror", lambda error: page_errors.append(str(error)))
        page.goto(url)
        page.get_by_label("Session access code").fill(code)
        page.get_by_role("button", name="Connect", exact=True).click()
        playwright.expect(page.get_by_role("heading", name="Verification jobs")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth === window.innerWidth")
        page.locator("#demo").click()
        page.get_by_role("button", name="Review", exact=True).click()
        playwright.expect(page.locator("#review-audio")).to_be_visible()
        page.get_by_label("Final result").fill("Manually verified")
        page.get_by_label("Review note").fill("Checked from the mobile workflow.")
        page.get_by_role("button", name="Save review").click()
        playwright.expect(page.get_by_text("Review saved.", exact=True)).to_be_visible()
        with page.expect_download() as event:
            page.get_by_role("button", name="Export", exact=True).click()
        assert event.value.suggested_filename == "autodialer-1.csv"
        export_path = tmp_path / "export.csv"
        event.value.save_as(export_path)
        assert "Checked from the mobile workflow." in export_path.read_text(encoding="utf-8-sig")
        reads = []

        def hold_workflow(route):
            if route.request.method == "GET":
                reads.append(route)
            else:
                route.continue_()

        page.route("**/api/workflow", hold_workflow)
        with page.expect_request(lambda request: request.url.endswith("/api/workflow")):
            page.get_by_role("button", name="Workflow", exact=True).click()
        playwright.expect(page.get_by_text("Loading workflow…")).to_be_visible()
        playwright.expect(page.get_by_label("Keys to press")).to_be_hidden()
        page.get_by_role("button", name="Jobs", exact=True).click()
        page.get_by_role("button", name="Workflow", exact=True).click()
        assert len(reads) == 1
        reads[0].continue_()
        playwright.expect(page.get_by_label("Keys to press")).to_have_value("12")
        page.get_by_label("Workflow name").fill("Updated Android workflow")
        page.get_by_label("Keys to press").fill("5")
        page.get_by_role("button", name="Save workflow").click()
        playwright.expect(page.get_by_text("Workflow saved for future imports.")).to_be_visible()
        page.get_by_role("button", name="Jobs", exact=True).click()
        page.get_by_role("button", name="Import destinations", exact=True).click()
        page.get_by_label("Destination file").set_input_files({
            "name": "test.txt", "mimeType": "text/plain", "buffer": b"+12025550111\n",
        })
        page.get_by_role("button", name="Import file").click()
        page.get_by_role("button", name="Resume", exact=True).click()
        playwright.expect(page.get_by_text("The configured digits did not reach verification.")).to_be_visible()
        page.get_by_role("button", name="Audit log").click()
        playwright.expect(page.get_by_text("Review saved", exact=True)).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth === window.innerWidth")
        assert not page_errors


@pytest.fixture
def standalone_demo(tmp_path):
    script = Path(__file__).resolve().parents[1] / "packaging" / "build_android_demo.py"
    demo = tmp_path / "demo.html"
    subprocess.run([sys.executable, str(script), "--output", str(demo)], check=True)
    return demo


@pytest.mark.parametrize("scripts_enabled", [True, False], ids=["browser", "scripts-disabled"])
def test_standalone_android_demo_runs_offline(standalone_demo, tmp_path, scripts_enabled):
    with playwright.sync_playwright() as engine:
        executable = os.getenv("AUTODIALER_TEST_CHROMIUM")
        browser = engine.chromium.launch(executable_path=executable)
        page = browser.new_page(viewport={"width": 390, "height": 844}, offline=True,
                                is_mobile=True, has_touch=True, accept_downloads=True,
                                java_script_enabled=scripts_enabled)
        if executable:
            # The system-managed Chromium may block navigation to all local files.
            page.set_content(standalone_demo.read_text(encoding="utf-8"))
        else:
            page.goto(standalone_demo.as_uri())
        playwright.expect(page.locator("#results")).to_be_hidden()
        page.get_by_text("Run demo", exact=True).click()
        playwright.expect(page.locator("#results")).to_be_visible()
        assert page.locator(".record").count() == 3
        playwright.expect(page.get_by_text("Needs review", exact=True)).to_be_visible()
        page.get_by_text("Review", exact=True).click()
        playwright.expect(page.locator("audio")).to_be_visible()
        if scripts_enabled:
            page.locator("audio").evaluate("(audio) => audio.load()")
            page.wait_for_function("document.querySelector('audio').duration > 0")
            page.get_by_label("Final result").fill("Synthetic review")
            page.get_by_role("button", name="Save review").click()
            playwright.expect(page.get_by_text("Review saved.")).to_be_visible()
        else:
            playwright.expect(page.get_by_label("Final result")).to_be_hidden()
        page.get_by_text("View CSV", exact=True).click()
        playwright.expect(page.locator("#export-text")).to_contain_text("destination,transcript,label,review_note")
        with page.expect_download() as event:
            page.get_by_role("link", name="Export CSV").click()
        export_path = tmp_path / "walkthrough.csv"
        event.value.save_as(export_path)
        csv = export_path.read_text(encoding="utf-8-sig")
        assert "+12025550103" in csv
        assert ("Synthetic review" in csv) == scripts_enabled
        assert page.evaluate("document.documentElement.scrollWidth === window.innerWidth")
