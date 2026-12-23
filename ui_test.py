"""Test our own ephemeral app in a new browser context. No real devices."""

import asyncio
import os
from playwright.async_api import async_playwright, expect
from browser import Bridge


async def run():
    bridge = Bridge()
    async with await bridge.start(), async_playwright() as pw:
        chrome = await pw.chromium.launch(
            executable_path=os.getenv("PULSE_CHROMIUM"), args=["--disable-gpu"]
        )
        context = await chrome.new_context(viewport=dict(width=1200, height=790))
        page = await context.new_page()
        page.on("pageerror", lambda e: print("ERROR", str(e)))
        page.on("console", lambda m: print("console", m.text[:130]))
        page.set_default_timeout(5500)
        try:
            await page.goto(bridge.url)
            await expect(page.locator("#ocr")).not_to_have_text("0")
            await page.click("[data-name=inbox]")
            await expect(page.locator("#status")).to_have_text("Read only")
            assert await page.inner_text("#title") == "Choose a section"
            await page.click("#arm")
            await expect(page.locator("#permission")).to_have_text("Actions enabled")
            await page.click("[data-name=change]")
            await page.wait_for_timeout(600)
            await page.click("#move")
            await expect(page.locator("#receipt")).to_have_text("1 confirmed switches")
            assert await page.inner_text("#title") == "Notes"
            await page.wait_for_timeout(500)
            await page.click("[data-name=cancel]")
            await expect(page.locator("#words")).to_have_text("cancel")
            await page.wait_for_timeout(550)
            assert await page.inner_text("#title") == "Notes"
            await page.click("#arm")
            await expect(page.locator("#permission")).to_have_text("Read only")
            await page.keyboard.press("Escape")
            assert await page.inner_text("#permission") == "Stopped"
            print(
                "PASS",
                chrome.version,
                "read-only, consent, correction, rotation, receipt, cancel, revoke, stop",
            )
        except Exception:
            print((await page.inner_text("body"))[:1000])
            raise
        finally:
            await chrome.close()


if __name__ == "__main__":
    asyncio.run(run())
