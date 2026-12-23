"""Measure the browser path or record a fixture-only walkthrough."""

import asyncio, csv, os, sys, subprocess, tempfile, wave
from pathlib import Path
from io import BytesIO
from PIL import Image, ImageDraw, ImageFont
from playwright.async_api import async_playwright, expect
from browser import Bridge
from pulse import read, TARGETS
from bench import onset


async def marks(page, name):
    return await page.evaluate(
        "(n)=>performance.getEntriesByName(n).map(e=>e.startTime)", name
    )


async def bench(page):
    rows = []
    await page.click("#arm")
    await expect(page.locator("#permission")).to_have_text("Actions enabled")
    for i, name in enumerate(TARGETS * 3):
        if i % 3 == 2:
            await page.click("#move")
            await page.wait_for_timeout(250)
        await page.click(f"[data-name={name}]")
        await expect(page.locator("#receipt")).to_have_text(f"{i+1} confirmed switches")
        assert (await page.inner_text("#title")).lower() == name
        start, end, change = [
            (await marks(page, k))[-1]
            for k in ("fixture-start", "fixture-end", "view-change")
        ]
        rows.append(
            [i, name, change - start, change - start - onset(name), change - end]
        )
    with open("browser-results.csv", "w", newline="") as f:
        csv.writer(f, lineterminator="\n").writerows(
            [["index", "target", "clip_ms", "onset_ms", "post_block_ms"], *rows]
        )
    print("Browser receipt checks passed", len(rows))


async def video(page):
    fps = 10
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 23)
    except OSError:
        font = ImageFont.truetype("arial.ttf", 23)
    caption = (
        "01   |   Start read-only. Synthetic speech runs through local recognition."
    )
    loop = asyncio.get_running_loop()
    base = await page.evaluate("performance.now()")
    start = loop.time()

    async def show():
        nonlocal caption
        await asyncio.sleep(1.4)
        await page.click("[data-name=inbox]")
        await expect(page.locator("#status")).to_have_text("Read only")
        await asyncio.sleep(1.5)
        caption = "02   |   Explicitly allow navigation inside this demo tab."
        await page.click("#arm")
        await expect(page.locator("#permission")).to_have_text("Actions enabled")
        await asyncio.sleep(1)
        await page.click("[data-name=tasks]")
        await expect(page.locator("#receipt")).to_have_text("1 confirmed switches")
        await asyncio.sleep(1.7)
        caption = (
            "03   |   Change the instruction and move the controls while speaking."
        )
        await page.click("[data-name=change]")
        await asyncio.sleep(0.8)
        await page.click("#move")
        await expect(page.locator("#receipt")).to_have_text("2 confirmed switches")
        assert await page.inner_text("#title") == "Notes"
        await asyncio.sleep(2)
        caption = "04   |   Cancel leaves Notes open. Revoke permission and stop."
        await page.click("[data-name=cancel]")
        await expect(page.locator("#words")).to_have_text("cancel")
        await asyncio.sleep(1.6)
        await page.click("#arm")
        await asyncio.sleep(1)
        await page.click("#stop")
        await asyncio.sleep(1.8)

    task = asyncio.create_task(show())
    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)
        n = 0
        while not task.done():
            frame = Image.open(BytesIO(await page.screenshot())).convert("RGB")
            out = Image.new("RGB", (1200, 852), "#12253a")
            out.paste(frame)
            d = ImageDraw.Draw(out)
            d.text((32, 805), caption, font=font, fill="#b4f8e2")
            while n <= round((loop.time() - start) * fps):
                out.save(folder / f"{n:04}.png", compress_level=1)
                n += 1
            await asyncio.sleep(max(0, start + n / fps - loop.time()))
        await task
        pcm = bytearray(round(n / fps * 32000))
        times = await marks(page, "fixture-start")
        assert len(times) == 4
        for t, name in zip(times, ("inbox", "tasks", "change", "cancel")):
            offset = round((t - base) * 16) * 2
            audio = b"".join(read(name))
            pcm[offset : offset + len(audio)] = audio
        with wave.open(str(folder / "audio.wav"), "wb") as f:
            f.setparams((1, 2, 16000, 0, "NONE", ""))
            f.writeframes(pcm)
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-loglevel",
                "error",
                "-framerate",
                str(fps),
                "-i",
                str(folder / "%04d.png"),
                "-i",
                str(folder / "audio.wav"),
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-movflags",
                "+faststart",
                "browser-demo.mp4",
            ],
            check=True,
        )
        print(n / fps, "seconds", [(t - base) / 1000 for t in times])


async def run():
    bridge = Bridge()
    async with await bridge.start(), async_playwright() as pw:
        browser = await pw.chromium.launch(
            executable_path=os.getenv("PULSE_CHROMIUM"), args=["--disable-gpu"]
        )
        page = await browser.new_page(viewport=dict(width=1200, height=790))
        page.set_default_timeout(7000)
        try:
            await page.goto(bridge.url)
            await expect(page.locator("#ocr")).not_to_have_text("0")
            if "--record" in sys.argv:
                await video(page)
            else:
                await bench(page)
        finally:
            await browser.close()


if __name__ == "__main__":
    asyncio.run(run())
