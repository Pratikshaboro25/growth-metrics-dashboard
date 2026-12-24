"""Browser tests for the static dashboard (Playwright). Serves the repo root on a free local port."""

import functools
import http.server
import json
import socketserver
import threading
from pathlib import Path

import pytest

pw = pytest.importorskip("playwright.sync_api")

ROOT = Path(__file__).resolve().parents[2]
SUMMARY = json.loads((ROOT / "data" / "processed" / "summary.json").read_text())
TABS = ["overview", "activation", "retention", "channels", "experiment", "planner"]
CHROME = Path("/usr/bin/google-chrome")


@pytest.fixture(scope="module")
def base_url():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
    handler.log_message = lambda *a, **k: None
    with socketserver.TCPServer(("127.0.0.1", 0), handler) as httpd:
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        yield f"http://127.0.0.1:{httpd.server_address[1]}/dashboard/"
        httpd.shutdown()


@pytest.fixture(scope="module")
def browser():
    with pw.sync_playwright() as p:
        kw = {"executable_path": str(CHROME)} if CHROME.exists() else {}
        try:
            b = p.chromium.launch(**kw)
        except Exception as e:  # pragma: no cover
            pytest.skip(f"no browser available: {e}")
        yield b
        b.close()


@pytest.fixture
def page(browser, base_url):
    ctx = browser.new_context(viewport={"width": 1280, "height": 900}, accept_downloads=True)
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    pg.goto(base_url)
    pg.wait_for_selector("#tab-overview .card")
    yield pg
    ctx.close()
    assert not errors, errors


def open_tab(pg, tab):
    pg.click(f'.tabs button[data-tab="{tab}"]')
    pg.wait_for_selector(f"#tab-{tab} .card")


def test_every_section_renders_with_charts(page):
    for tab in TABS:
        open_tab(page, tab)
        assert page.locator(f"#tab-{tab}").is_visible()
        assert page.locator("[data-panel]:not([hidden])").count() == 1
        for c in page.locator(f"#tab-{tab} canvas").all():
            assert c.evaluate("el => el.width > 0 && el.height > 0")
        assert page.url.endswith("#" + tab)


def test_kpis_match_pipeline_summary(page):
    k = SUMMARY["kpis_all"]
    assert page.locator('[data-kpi="installs"] .value').inner_text() == f"{k['installs']:,}"
    assert page.locator('[data-kpi="activation"] .value').inner_text() == f"{k['activation_rate'] * 100:.1f}%"
    assert page.locator('[data-kpi="d7"] .value').inner_text() == f"{k['d7'] * 100:.1f}%"


def test_channel_filter_changes_numbers_and_funnel(page):
    before = page.locator('[data-kpi="installs"] .value').inner_text()
    page.select_option("#f-channel", "Friend referral")
    after = page.locator('[data-kpi="installs"] .value').inner_text()
    assert before != after
    ref = next(c for c in SUMMARY["channels"] if c["channel"] == "Friend referral")
    assert after == f"{ref['installs']:,}"
    open_tab(page, "activation")
    assert page.locator('[data-kpi="act"] .value').inner_text() == f"{ref['activation_rate'] * 100:.1f}%"
    assert "Friend referral" in page.locator("#tab-activation h2.section-title").inner_text()


def test_date_range_filter(page):
    full = page.locator('[data-test="period-dau"]').inner_text()
    page.fill("#f-from", "2026-09-01")
    page.dispatch_event("#f-from", "change")
    assert page.locator('[data-test="period-dau"]').inner_text() != full
    # Reversed range is corrected rather than breaking the charts.
    page.fill("#f-to", "2026-08-01")
    page.dispatch_event("#f-to", "change")
    assert page.input_value("#f-from") <= page.input_value("#f-to")


def test_filters_disabled_where_they_do_not_apply(page):
    open_tab(page, "channels")
    assert page.is_disabled("#f-channel") and page.is_disabled("#f-from")
    open_tab(page, "retention")
    assert page.is_enabled("#f-channel") and page.is_disabled("#f-from")


def test_cohort_table_leaves_unobservable_cells_blank(page):
    open_tab(page, "retention")
    last_row = page.locator("#cohort-table tbody tr").last
    assert last_row.locator("td.na").count() == 12  # most recent cohort: nothing observable yet


def test_experiment_section_matches_pipeline(page):
    open_tab(page, "experiment")
    ex = SUMMARY["experiment"]
    assert page.locator('[data-test="decision"]').inner_text() == ex["decision"]["decision"]
    lift = ex["primary"]["diff"] * 100
    assert page.locator('[data-kpi="lift"] .value').inner_text() == f"{'+' if lift >= 0 else '−'}{abs(lift):.1f} pp"
    text = page.inner_text("#tab-experiment")
    assert "SRM check" in text and "No significant harm detected" in text and "Not harmed" not in text
    assert "pre-registered" not in text.lower()
    assert "simulated" in page.inner_text("#tab-experiment").lower()


def test_planner_defaults_and_reactivity(page):
    open_tab(page, "planner")
    ex = SUMMARY["experiment"]["power_check"]
    n0 = int(page.locator('[data-test="n-per-group"]').inner_text().replace(",", ""))
    assert n0 == ex["n_needed_at_observed_baseline"]  # browser calculator agrees with the Python pipeline
    page.fill("#p-mde", "2.5")
    n1 = int(page.locator('[data-test="n-per-group"]').inner_text().replace(",", ""))
    assert n1 > 3.5 * n0
    d_full = int(page.locator('[data-test="days"]').inner_text().replace(",", ""))
    total = int(page.locator('[data-test="total-days"]').inner_text().replace(",", ""))
    assert total == d_full + 14   # enrolment + 14-day guardrail window
    page.fill("#p-alloc", "50")
    d_half = int(page.locator('[data-test="days"]').inner_text().replace(",", ""))
    assert abs(d_half - 2 * d_full) <= 1


@pytest.mark.parametrize("field,value,msg", [("#p-baseline", "0", "Baseline"), ("#p-baseline", "98", "Baseline + MDE"),
                                            ("#p-mde", "-1", "MDE"), ("#p-daily", "0", "Daily"), ("#p-alloc", "150", "allocation"),
                                            ("#p-baseline", "", "numbers")])
def test_planner_invalid_inputs_show_error(page, field, value, msg):
    open_tab(page, "planner")
    page.fill(field, value)
    err = page.locator("#p-error").inner_text()
    assert msg.lower() in err.lower()
    assert page.locator("#p-out .kpi").count() == 0


@pytest.mark.parametrize("tab,button,header", [
    ("overview", "#dl-daily", "date,installs,dau"), ("activation", "#dl-funnel", "stage,users"),
    ("retention", "#dl-cohort", "install_week,users,week_0"), ("channels", "#dl-channels", "channel,installs"),
    ("experiment", "#dl-exp", "metric,n_control"), ("planner", "#dl-plan", "mde_pp,n_per_group,enrolment_days,days_to_primary_result")])
def test_csv_exports(page, tmp_path, tab, button, header):
    open_tab(page, tab)
    with page.expect_download() as dl:
        page.click(button)
    path = tmp_path / dl.value.suggested_filename
    dl.value.save_as(path)
    text = path.read_text(encoding="utf-8")
    assert text.startswith(header)
    assert len(text.splitlines()) > 2


@pytest.mark.parametrize("width", [390, 768])
def test_mobile_layout_has_no_horizontal_overflow(browser, base_url, width):
    ctx = browser.new_context(viewport={"width": width, "height": 844}, is_mobile=width < 500, has_touch=width < 500)
    pg = ctx.new_page()
    pg.goto(base_url)
    for tab in TABS:
        pg.goto(f"{base_url}#{tab}")
        pg.wait_for_selector(f"#tab-{tab} .card")
        overflow = pg.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
        assert overflow <= 1, f"{tab} overflows by {overflow}px at {width}px"
    boxes = pg.eval_on_selector_all(".tabs button", "els => els.map(e => { const r = e.getBoundingClientRect(); return [r.left, r.right]; })")
    for (_l1, r1), (l2, _) in zip(boxes, boxes[1:], strict=False):
        assert r1 <= l2 + 0.5, "tab labels overlap"
    ctx.close()
