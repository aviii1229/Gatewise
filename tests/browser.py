"""Run manually against a disposable demo instance only."""

import os

from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    b = pw.chromium.launch(
        executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"),
        args=["--no-sandbox"],
    )
    p = b.new_page(viewport={"width": 1366, "height": 900})
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.on("console", lambda e: errors.append(e.text) if e.type == "error" else None)
    p.set_default_timeout(5000)
    p.goto("http://127.0.0.1:3011/")
    p.wait_for_selector(".demo")
    click = lambda k: p.locator('[data-go="' + k + '"]').first.click()

    def close():
        click("close")

    def submit():
        p.locator("dialog form .primary").click()
        p.wait_for_selector("dialog", state="hidden")

    click("settings")
    submit()
    click("inside")
    assert p.locator("tbody tr").count() == 11
    p.locator("input[name=id]").fill("0019")
    assert p.locator("tbody tr").count() == 1
    click("person:PERSON-0019")
    p.locator("dialog [data-go^=edit]").click()
    submit()
    click("Overview")
    click("expand:0")
    close()
    click("Cameras")
    click("configure")
    p.locator("input[type=range]").first.fill("60")
    submit()
    click("simulate")
    p.wait_for_selector("#score h3")
    p.locator("video").evaluate("v=>v.currentTime=9.5")
    p.wait_for_timeout(500)
    assert "4 entries" in p.locator("#score").inner_text()
    close()
    click("Alerts")
    p.locator("button.issue").first.click()
    submit()
    click("export")
    with p.expect_download() as pdf:
        p.locator("dialog a").first.click()
    assert pdf.value.path().read_bytes().startswith(b"%PDF")
    close()
    click("Reports")
    click("end")
    p.locator("dialog .danger").click()
    p.wait_for_selector(".report")
    assert p.locator(".report").count() == 2
    click("shift")
    click("demo")
    p.wait_for_selector(".metrics")
    for w in [360, 390, 768, 1024, 1440]:
        p.set_viewport_size({"width": w, "height": 850})
        for page in ["People", "Activity", "Reports", "Cameras", "Overview"]:
            click(page)
            assert p.evaluate("document.documentElement.scrollWidth") == w, (page, w)
    assert not errors, errors
    print("Browser workflow and 25 page-width checks passed")
