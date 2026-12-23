"""Shared Tk and walkthrough framebuffer."""

import queue
import subprocess
import threading
import time
import wave

from PIL import Image, ImageDraw, ImageFont
from pulse import clock, read, microphone, TARGETS, POINTS


def render(b, caption):
    with b.lock:
        image = Image.new("RGB", (960, 600), "#091325")
        pen = ImageDraw.Draw(image)

        def label(x, y, text, size=23, color="#f0f6ff"):
            try:
                font = ImageFont.truetype("DejaVuSans.ttf", size)
            except OSError:
                font = ImageFont.load_default(size)
            pen.text((x, y), text, fill=color, font=font)

        label(
            35,
            18,
            "PULSE    /    " + getattr(b, "source", "APP FRAMEBUFFER"),
            18,
            "#61dfc6",
        )
        label(35, 60, caption, 26)
        label(
            35,
            108,
            f"Frames   {b.captures}       Dropped   {b.dropped}       OCR runs   {b.calls}       Stale / blocked   {b.rejects}",
            18,
            "#b7cde8",
        )
        image.paste(b.image, (0, 145))
        if b.selected:
            x = POINTS[b.order.index(b.selected)]
            pen.rounded_rectangle((x - 110, 406, x + 110, 412), 3, fill="#61dfc6")
        label(35, 434, "SPEECH", 17, "#61dfc6")
        label(180, 429, b.words or "...", 24)
        label(35, 477, "ACTION", 17, "#61dfc6")
        label(180, 472, b.status, 24)
        pen.rounded_rectangle((32, 524, 928, 580), 12, fill="#163248")
        detail = {
            "inbox": "Inbox   /   2 unread demo messages",
            "notes": "Notes   /   Project outline and meeting notes",
            "tasks": "Tasks   /   Review pull request and run tests",
        }
        label(
            50,
            538,
            detail.get(b.selected, "Workspace   /   Open a section by voice"),
            21,
        )
        return image


def feed(pipe, name):
    deadline = clock()
    for chunk in read(name):
        deadline += len(chunk) / 32000
        time.sleep(max(0, deadline - clock()))
        pipe.audio.put(chunk)
    pipe.audio.put(None)


def record(b, pipe):
    b.source = "APP FRAMEBUFFER   /   SYNTHETIC VOICE   /   NO HARDWARE"
    original = b.execute
    detect = b.detect

    def delayed(image):
        time.sleep(0.50)
        return detect(image)

    def moved(plan):
        b.execute = original
        b.rotate()
        original(plan)

    scenes = [
        (0, "01    Local OCR reads the three labels in the board image.", None),
        (2, None, "inbox"),
        (6, "02    Move the UI before the click. Reject and retry.", "race"),
        (8, None, "tasks"),
        (12, "03    Stall OCR for 500 ms. Keep only the latest frame.", "stall"),
        (15, "04    Listen through the correction. Open only Notes.", None),
        (16, None, "change"),
        (21, "05    Cancel keeps the last section open.", None),
        (22, None, "cancel"),
    ]
    pcm = bytearray(26 * 32000)
    with subprocess.Popen(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            "960x600",
            "-r",
            "15",
            "-i",
            "-",
            "-pix_fmt",
            "yuv420p",
            "silent.mp4",
        ],
        stdin=subprocess.PIPE,
    ) as video:
        start = clock()
        for i in range(26 * 15):
            time.sleep(max(0, start + i / 15 - clock()))
            while scenes and scenes[0][0] <= i / 15:
                _, title, action = scenes.pop(0)
                if title:
                    caption = title
                if not action:
                    continue
                if action == "race":
                    b.execute = moved
                elif action == "stall":
                    b.detect = delayed
                    b.rotate()
                else:
                    data = b"".join(read(action))
                    offset = round(i / 15 * 16000) * 2
                    pcm[offset : offset + len(data)] = data
                    threading.Thread(target=feed, args=(pipe, action)).start()
            video.stdin.write(render(b, caption).tobytes())
        video.stdin.close()
    if (
        b.rejects < 1
        or b.calls < 3
        or b.selected != "notes"
        or not b.status.startswith("Cancelled")
    ):
        raise RuntimeError("Walkthrough did not reach expected states")
    with wave.open("track.wav", "wb") as track:
        track.setparams((1, 2, 16000, 0, "NONE", ""))
        track.writeframes(pcm)
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-i",
            "silent.mp4",
            "-i",
            "track.wav",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-movflags",
            "faststart",
            "walkthrough.mp4",
        ],
        check=True,
    )


def run(b, pipe, args):
    if args.record:
        return record(b, pipe)
    import tkinter as tk
    from PIL import ImageTk

    root = tk.Tk()
    root.title("Pulse")
    panel = tk.Label(root, bd=0, highlightthickness=0, padx=0, pady=0)
    panel.pack()
    root.resizable(False, False)
    worker = None
    errors = queue.Queue()
    desktop = None
    if args.desktop:
        from desktop import Desktop, XPanel

        root.update_idletasks()
        desktop = Desktop(b, pipe, XPanel(root, panel))
        b.source = "X11 DEMO REGION   /   ESC TO STOP"
    else:
        b.source = "APP FRAMEBUFFER"
    b.source += "   /   MIC REQUESTED" if args.mic else "   /   SYNTHETIC VOICE"

    def launch(fn, *params):
        nonlocal worker
        if pipe.stop.is_set() or (desktop and not desktop.armed):
            return
        if worker and worker.is_alive():
            return

        def task():
            try:
                fn(*params)
            except Exception as e:
                errors.put(str(e))

        worker = threading.Thread(target=task, daemon=True)
        worker.start()

    caption = (
        "Say “open inbox”, “open tasks” or “cancel”."
        if args.mic
        else "Play a sample below. Move labels to test fresh targeting."
    )
    if not args.mic:
        for key in [*TARGETS, "change", "cancel"]:
            tk.Button(
                root, text=key.title(), command=lambda k=key: launch(feed, pipe, k)
            ).pack(side="left")
    elif not desktop:
        launch(microphone, pipe)
    tk.Button(root, text="Move labels", command=b.rotate).pack(side="right")

    def stop(event=None):
        if desktop:
            desktop.stop()
        else:
            b.cancel()

    root.bind("<Escape>", stop)

    def arm():
        nonlocal caption
        try:
            desktop.arm()
            arm_button.configure(state="disabled")
            caption = (
                "Armed   /   Say “open notes”"
                if args.mic
                else "Armed   /   Play a sample below"
            )
            if args.mic:
                launch(microphone, pipe)
        except Exception as exc:
            stop()
            caption = str(exc)[:55]

    if desktop:
        caption = "Keep the board visible. Arm to allow capture and clicks."
        arm_button = tk.Button(root, text="Arm X11 capture + clicks", command=arm)
        arm_button.pack(side="right")
        tk.Button(root, text="Stop", command=stop).pack(side="right")
        root.bind(
            "<FocusOut>",
            lambda e: (
                stop() if desktop.armed and root.focus_displayof() is None else None
            ),
        )

    def refresh():
        nonlocal caption
        if not errors.empty():
            stop()
            caption = "Input stopped: " + errors.get()[:45]
        panel.photo = ImageTk.PhotoImage(render(b, caption))
        panel.configure(image=panel.photo)
        if desktop and desktop.armed:
            root.update_idletasks()
            try:
                desktop.capture()
            except Exception as exc:
                stop()
                caption = "Capture stopped: " + str(exc)[:40]
        if desktop and pipe.stop.is_set():
            caption = "Stopped   /   Close and restart to re-arm"
        root.after(33, refresh)

    def dispatch():
        if desktop and desktop.armed:
            try:
                desktop.execute()
            except Exception:
                stop()
        root.after(8, dispatch)

    refresh()
    if desktop:
        dispatch()
    root.mainloop()
