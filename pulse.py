"""Pulse • a local, capability-limited voice agent."""

import argparse
import subprocess
import queue
import threading
import time
import wave
from pathlib import Path

from vision import TARGETS, POINTS, draw_board, locate
from pocketsphinx import Decoder, Endpointer

ROOT = Path(__file__).resolve().parent
clock = time.perf_counter


class Latest(queue.Queue):
    """Single producer, single consumer."""

    def __init__(self):
        super().__init__(1)
        self.drops = 0

    def put_latest(self, item):
        try:
            self.get_nowait()
            self.drops += 1
        except queue.Empty:
            pass
        self.put_nowait(item)


class Board:
    def __init__(self):
        self.lock = threading.RLock()
        self.order = list(TARGETS)
        self.image = draw_board(self.order)
        self.version = self.epoch = self.calls = self.rejects = 0
        self.guard = 0
        self.captures = self.dropped = 0
        self.busy = 0.0
        self.selected = self.words = ""
        self.pending = None
        self.status = "Ready"
        self.done = threading.Event()
        self.ended = 0

    def rotate(self):
        with self.lock:
            self.order.append(self.order.pop(0))
            self.image = draw_board(self.order)
            self.version += 1

    def frame(self):
        with self.lock:
            return self.version, clock(), self.image.copy()

    def cancel(self):
        with self.lock:
            self.guard += 1
            self.hear("cancel", True)

    def detect(self, image):
        start = clock()
        try:
            return locate(image)
        finally:
            self.busy += clock() - start
            self.calls += 1

    def hear(self, words, final=False, guard=None):
        with self.lock:
            if guard is not None and guard != self.guard:
                return
            self.epoch += 1
            self.words = words
            self.pending = None
            self.status = "Listening"
            if final:
                parts = words.split(" no ")
                allowed = {f"open {k}": k for k in TARGETS}
                target = (
                    allowed[parts[-1]]
                    if len(parts) <= 2 and all(p in allowed for p in parts)
                    else None
                )
                if target:
                    self.pending = (self.epoch, target, clock())
                    self.status = "Validating"
                else:
                    self.status = "Cancelled / unsupported"
                    self.ended = clock()
                    self.done.set()

    def execute(self, plan, click=None):
        intent, version, stamp, point = plan
        with self.lock:
            now = clock()
            target = intent[1]
            if intent != self.pending or version != self.version or now - stamp > 0.35:
                self.rejects += 1
                return
            if (
                now - intent[2] > 1
                or not point
                or target not in TARGETS
                or self.hit(point) != target
            ):
                self.status = "Blocked"
                self.rejects += 1
            elif click and not click(point, target, min(stamp + 0.35, intent[2] + 1)):
                self.status = "Desktop check failed"
                self.rejects += 1
            else:
                self.selected = target
                self.status = f"Opened {target} at {point}"
            self.pending = None
            self.ended = clock()
            self.done.set()

    def hit(self, point):
        x, y = point
        for mid, name in zip(POINTS, self.order):
            if abs(x - mid) <= 98 and abs(y - 130) <= 56:
                return name


def recognize(decoder, chunks, board, guard=None):
    decoder.start_utt()
    last = ""
    for data in chunks:
        decoder.process_raw(data, False, False)
        hyp = decoder.hyp()
        if hyp and hyp.hypstr != last:
            last = hyp.hypstr
            board.hear(last, guard=guard)
    decoder.end_utt()
    hyp = decoder.hyp()
    board.hear(hyp.hypstr if hyp else "", True, guard)


def decoder():
    return Decoder(jsgf=str(ROOT / "commands.jsgf"), loglevel="ERROR")


def read(name):
    with wave.open(str(ROOT / "samples" / f"{name}.wav")) as audio:
        return list(iter(lambda: audio.readframes(640), b""))


class Pipeline:
    def __init__(self, board, model, desktop=False):
        self.b = board
        self.model = model
        self.frames, self.actions = Latest(), Latest()
        self.audio = queue.Queue(64)
        self.stop = threading.Event()
        workers = [self.speech, self.infer]
        if not desktop:
            workers.extend([self.capture, self.act])
        self.threads = [threading.Thread(target=f, daemon=True) for f in workers]
        for thread in self.threads:
            thread.start()

    def close(self):
        self.stop.set()
        for t in self.threads:
            t.join(1)

    def publish(self, frame):
        self.frames.put_latest(frame)
        self.b.captures += 1
        self.b.dropped = self.frames.drops

    def capture(self):
        while not self.stop.is_set():
            self.publish(self.b.frame())
            self.stop.wait(1 / 30)

    def speech(self):
        while not self.stop.is_set():
            try:
                chunk = self.audio.get(timeout=0.1)
            except queue.Empty:
                continue
            if chunk is None:
                continue
            guard = self.b.guard
            self.b.hear("", guard=guard)

            def stream():
                yield chunk
                while not self.stop.is_set():
                    try:
                        data = self.audio.get(timeout=0.1)
                    except queue.Empty:
                        continue
                    if data is None:
                        return
                    yield data
                raise InterruptedError

            try:
                recognize(self.model, stream(), self.b, guard)
            except InterruptedError:
                return

    def infer(self):
        cache = -1
        sent = None
        while not self.stop.is_set():
            try:
                version, stamp, image = self.frames.get(timeout=0.1)
            except queue.Empty:
                continue
            if cache != version:
                try:
                    points = self.b.detect(image)
                except (OSError, subprocess.SubprocessError) as exc:
                    self.b.cancel()
                    self.b.status = f"OCR stopped: {type(exc).__name__}"
                    self.stop.set()
                    return
                cache = version
            with self.b.lock:
                intent = self.b.pending
            if intent and (sent != intent or clock() - last > 0.12):
                self.actions.put_latest((intent, version, stamp, points.get(intent[1])))
                sent, last = intent, clock()

    def act(self):
        while not self.stop.is_set():
            try:
                self.b.execute(self.actions.get(timeout=0.1))
            except queue.Empty:
                pass


def replay(b, pipe, name, model=None):
    chunks = read(name)
    b.done.clear()
    start = clock()
    deadline = start
    for chunk in chunks:
        deadline += len(chunk) / 32000
        time.sleep(max(0, deadline - clock()))
        if pipe:
            pipe.audio.put(chunk)
    end = clock()
    if pipe:
        pipe.audio.put(None)
    else:
        version, stamp, image = b.frame()
        recognize(model, chunks, b)
        points = b.detect(image)
        b.captures += 1
        if b.pending:
            b.execute((b.pending, version, stamp, points.get(b.pending[1])))
    if not b.done.wait(2) or b.selected != name or not b.status.startswith("Opened"):
        raise RuntimeError((name, b.words, b.status))
    return (b.ended - start) * 1000, (b.ended - end) * 1000


def microphone(pipe):
    import sounddevice as sd

    ep = Endpointer()
    with sd.RawInputStream(
        samplerate=16000, channels=1, dtype="int16", blocksize=ep.frame_bytes // 2
    ) as mic:
        while not pipe.stop.is_set():
            data, overflow = mic.read(ep.frame_bytes // 2)
            if overflow:
                raise RuntimeError("Microphone overrun")
            speech = ep.process(bytes(data))
            if speech:
                pipe.audio.put(speech, timeout=0.1)
                if not ep.in_speech:
                    pipe.audio.put(None, timeout=0.1)


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--mic", action="store_true")
    mode.add_argument("--record", action="store_true")
    mode.add_argument("--demo", action="store_true")
    parser.add_argument(
        "--desktop",
        action="store_true",
        help="opt in to X11 capture and widget-scoped pointer clicks",
    )
    args = parser.parse_args()
    if args.desktop and (args.demo or args.record):
        parser.error("--desktop requires interactive mode")
    b = Board()
    pipe = Pipeline(b, decoder(), args.desktop)
    try:
        if args.demo:
            for name in ("inbox", "tasks", "notes"):
                b.rotate()
                total, tail = replay(b, pipe, name)
                print(b.status, f"{total:.1f} ms total, {tail:.1f} ms after audio")
        else:
            from view import run

            run(b, pipe, args)
    finally:
        pipe.close()


if __name__ == "__main__":
    main()
