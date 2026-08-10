import asyncio

from playwright.async_api import async_playwright


async def main() -> None:
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        page = await browser.new_page(viewport={"width": 1440, "height": 900})
        await page.goto("http://127.0.0.1:5173", wait_until="networkidle")
        await page.get_by_label("Target URL").fill("https://browser.example")
        await page.get_by_role("button", name="Create mission & queue preview").click()
        await page.wait_for_selector("text=Live SSE")
        await page.wait_for_function("document.body.innerText.includes('proof.materialized')")
        body = await page.locator("body").inner_text()
        assert "Live SSE · live" in body
        assert "proof.materialized" in body
        assert "retrieval.completed" in body
        print("browser SSE E2E passed")
        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
