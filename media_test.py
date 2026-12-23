"""Simulated screen + synthetic Web Audio. Never requests real devices."""

import asyncio, os
from playwright.async_api import async_playwright, expect
from browser import Bridge

MOCK = """
// A fresh test page supplies MediaStreams instead of asking for permissions.
navigator.mediaDevices.getDisplayMedia=async()=>{
 const c=document.createElement('canvas'); c.width=1200;c.height=750;
 const ctx=c.getContext('2d');
 setInterval(()=>ctx.drawImage(document.getElementById('surface'),100,210,768,208),35);
 return c.captureStream(25)
};
navigator.mediaDevices.getUserMedia=async()=>{
 const a=new AudioContext(), dest=a.createMediaStreamDestination();
 await a.resume();
 const data=new Int16Array(await (await fetch('/pcm/change')).arrayBuffer());
 const sample=a.createBuffer(1,data.length,16000);
 sample.getChannelData(0).set(Float32Array.from(data,x=>x/32768));
 const src=a.createBufferSource();src.buffer=sample;src.connect(dest);
 src.start(a.currentTime+1);
 return dest.stream;
};
"""


async def run():
    bridge = Bridge()
    async with await bridge.start(), async_playwright() as pw:
        chrome = await pw.chromium.launch(
            executable_path=os.getenv("PULSE_CHROMIUM"), args=["--disable-gpu"]
        )
        context = await chrome.new_context(viewport=dict(width=1200, height=790))
        await context.add_init_script(MOCK)
        page = await context.new_page()
        page.on("pageerror", lambda e: print("ERROR", str(e)))
        page.on("console", lambda m: print("console", m.text[:130]))
        page.set_default_timeout(7000)
        try:
            await page.goto(bridge.url)
            await expect(page.locator("#ocr")).not_to_have_text("0")
            await page.click("#share")
            await expect(page.locator("#source")).to_contain_text("Shared view")
            await page.wait_for_timeout(900)
            await page.click("#move")
            await expect(page.locator("#ocr")).to_have_text("2")
            await page.click("#arm")
            await expect(page.locator("#permission")).to_have_text("Actions enabled")
            await page.click("#mic")
            await expect(page.locator("#receipt")).to_have_text(
                "1 confirmed switches", timeout=8000
            )
            assert await page.inner_text("#title") == "Notes"
            await page.click("#stop")
            print(
                "PASS simulated screen crop + Web Audio through AudioWorklet and Endpointer"
            )
        except Exception:
            print((await page.inner_text("body"))[:1000])
            raise
        finally:
            await chrome.close()


if __name__ == "__main__":
    asyncio.run(run())
