"""Pulse browser bridge. One ephemeral local session, no filesystem routes."""

import asyncio
import io
import json
import secrets
import struct
from http import HTTPStatus

import numpy as np
from PIL import Image
from pocketsphinx import Endpointer
from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed

from pulse import ROOT, Board, Pipeline, TARGETS, clock, decoder, read

SIZE = 960 * 260


class BrowserBoard(Board):
    def __init__(self):
        super().__init__()
        self.last_block = self.intent_time = 0

    def hear(self, words, final=False, guard=None):
        with self.lock:
            super().hear(words, final, guard)
            if final and self.pending:
                self.intent_time = self.pending[2]


class Session:
    def __init__(self):
        self.b = BrowserBoard()
        self.pipe = Pipeline(self.b, decoder(), desktop=True)
        self.endpoint = Endpointer()
        self.armed = False
        self.seq = 0
        self.waiting = None
        self.receipts = 0
        self.source = ""
        self.busy = False
        self.samples = 0
        self.frame_time = 0
        self.timestamps = {}
        self.reference = np.asarray(self.b.image.convert("L"))
        self.notice = "Read only"

    def reset(self):
        self.b.cancel()
        self.armed = False
        self.waiting = None
        self.b.words = ""
        self.b.status = self.notice = "Read only"

    def frame(self, raw):
        version, seq = struct.unpack("!II", raw[1:9])
        if version != self.b.version or seq <= self.seq:
            raise ValueError
        self.seq = seq
        image = Image.frombytes("L", (960, 260), raw[9:])
        if np.mean(np.abs(np.asarray(image).astype("int16") - self.reference)) > 12:
            self.reset()
            self.notice = "Unrecognized board"
            return
        self.frame_time = clock()
        self.timestamps[self.frame_time] = seq
        self.timestamps = {
            t: q
            for t, q in self.timestamps.items()
            if t > self.frame_time - 0.36 and q > seq - 30
        }
        self.pipe.publish((version, self.frame_time, image))

    def enqueue(self, block):
        if self.pipe.audio.full():
            raise ValueError
        self.pipe.audio.put_nowait(block)

    def receive(self, data):
        if isinstance(data, bytes):
            if len(data) == SIZE + 9 and data[0] == 1:
                self.frame(data)
                return
            if (
                data[0:1] == b"\x02"
                and self.source == "sample"
                and 1 < len(data) <= 1281
                and len(data) % 2 == 1
            ):
                self.samples += len(data) - 1
                if self.samples > 128000:
                    raise ValueError
                self.enqueue(data[1:])
                return
            if data[0:1] == b"\x03" and len(data) == 961 and self.source == "mic":
                chunk = self.endpoint.process(data[1:])
                if chunk:
                    if not self.busy:
                        self.b.cancel()
                        self.busy = True
                    self.enqueue(chunk)
                    if not self.endpoint.in_speech:
                        self.b.last_block = clock()
                        self.enqueue(None)
                        self.busy = False
                return
            raise ValueError
        if len(data) > 256:
            raise ValueError
        if data == "rotate":
            self.b.rotate()
            self.reference = np.asarray(self.b.image.convert("L"))
            self.timestamps.clear()
            self.waiting = None
        elif data == "enable":
            if (
                self.source == "sample"
                or self.busy
                or clock() - self.frame_time >= 0.35
                or not self.timestamps
            ):
                return
            self.b.cancel()
            self.armed = True
            self.b.words = ""
            self.b.status = self.notice = "Ready"
        elif data == "stop":
            self.reset()
        elif data in ("sample", "mic") and not self.source:
            self.source = data
            self.samples = 0
            self.waiting = None
            self.b.cancel()
            self.b.status = "Listening"
            self.b.words = ""
            self.notice = "Listening"
        elif data == "end" and self.source == "sample" and self.samples:
            self.b.last_block = clock()
            self.enqueue(None)
            self.source = ""
        elif data.startswith("receipt:"):
            if not self.waiting:
                raise ValueError
            token, plan = self.waiting
            self.waiting = None
            if data != "receipt:" + token or not self.armed:
                raise ValueError
            if self.b.pending != plan[0] or clock() - plan[2] > 0.35:
                self.reset()
                return
            self.b.execute(plan)
            if (
                self.b.status.startswith("Opened")
                and self.b.ended >= plan[2]
                and self.b.pending is None
            ):
                self.receipts += 1
                self.notice = "Confirmed"
            else:
                self.reset()
        else:
            raise ValueError

    def tick(self):
        b = self.b
        if self.pipe.stop.is_set():
            raise ValueError
        if self.armed and clock() - self.frame_time > 0.55:
            self.reset()
            self.notice = "Frame expired"
        if self.waiting and clock() - self.waiting[1][2] > 0.35:
            self.reset()
            self.notice = "Receipt expired"
        proposal = None
        if not self.waiting and not self.pipe.actions.empty():
            plan = self.pipe.actions.get_nowait()
            intent, ver, stamp, pt = plan
            if (
                intent == b.pending
                and ver == b.version
                and clock() - stamp < 0.32
                and clock() - intent[2] < 0.95
            ):
                if not self.armed or not pt or b.hit(pt) != intent[1] or self.busy:
                    self.notice = "Read only" if not self.armed else "Target rejected"
                    b.pending = None
                    b.status = self.notice
                else:
                    token = secrets.token_hex(16)
                    self.waiting = (token, plan)
                    proposal = dict(
                        token=token,
                        point=pt,
                        target=intent[1],
                        seq=self.timestamps.get(stamp, -1),
                        ttl=min(0.32 - clock() + stamp, 0.95 - clock() + intent[2])
                        * 1000,
                    )
            else:
                b.rejects += 1
        return dict(
            armed=self.armed,
            version=b.version,
            seq=self.seq,
            frames=b.captures,
            drops=b.dropped,
            ocr=b.calls,
            words=b.words,
            status=b.status,
            selected=b.selected,
            receipts=self.receipts,
            notice=self.notice,
            offer=proposal,
        )


class Bridge:
    def __init__(self):
        self.key = secrets.token_urlsafe(32)
        self.active = False
        self.assets = {}
        for file, typ in [
            ("index.html", "text/html; charset=utf-8"),
            ("app.js", "text/javascript"),
            ("style.css", "text/css"),
            ("audio.js", "text/javascript"),
        ]:
            self.assets["/" if file == "index.html" else "/" + file] = (
                typ,
                (ROOT / "web" / file).read_bytes(),
            )
        board = Board()
        for n in range(3):
            buf = io.BytesIO()
            board.image.save(buf, "PNG")
            self.assets[f"/board{n}"] = ("image/png", buf.getvalue())
            board.rotate()
        for name in (*TARGETS, "change", "cancel"):
            self.assets["/pcm/" + name] = (
                "application/octet-stream",
                b"".join(read(name)),
            )

    def request(self, conn, req):
        if req.headers.get_all("Host") != [self.host]:
            return conn.respond(HTTPStatus.FORBIDDEN, "Forbidden")
        if req.path == "/stream":
            if req.headers.get_all("Origin") != ["http://" + self.host]:
                return conn.respond(HTTPStatus.FORBIDDEN, "Forbidden")
            return None
        if req.path not in self.assets:
            return conn.respond(HTTPStatus.NOT_FOUND, "Missing")
        typ, body = self.assets[req.path]
        response = conn.respond(HTTPStatus.OK, "")
        h = response.headers
        del h["Content-Type"], h["Content-Length"]
        h["Content-Type"] = typ
        h["Content-Length"] = str(len(body))
        h["Cache-Control"] = "no-store"
        h["Referrer-Policy"] = "no-referrer"
        h["X-Content-Type-Options"] = "nosniff"
        h["Cross-Origin-Resource-Policy"] = "same-origin"
        h["Permissions-Policy"] = "camera=(), microphone=(self), display-capture=(self)"
        h["Content-Security-Policy"] = (
            "default-src 'none'; script-src 'self'; worker-src 'self'; "
            "style-src 'self'; img-src 'self'; frame-ancestors 'none'; base-uri 'none'; "
            "form-action 'none'; connect-src 'self' ws://" + self.host
        )
        response.body = body
        return response

    async def handle(self, ws):
        session = None
        try:
            key = await asyncio.wait_for(ws.recv(), 3)
            if (
                self.active
                or not isinstance(key, str)
                or not secrets.compare_digest(key.encode(), self.key.encode())
            ):
                await ws.close(1008, "Session unavailable")
                return
            session = Session()
            self.active = True

            async def publish():
                try:
                    while True:
                        with session.b.lock:
                            state = session.tick()
                        await ws.send(json.dumps(state))
                        await asyncio.sleep(0.020)
                except ValueError:
                    await ws.close(1008, "Session stopped")
                except ConnectionClosed:
                    return

            task = asyncio.create_task(publish())
            try:
                async for msg in ws:
                    session.receive(msg)
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
        except (ValueError, asyncio.TimeoutError, ConnectionClosed):
            await ws.close(1008, "Stopped")
        finally:
            if session:
                session.pipe.close()
                self.active = False

    async def start(self):
        server = await serve(
            self.handle,
            "127.0.0.1",
            0,
            process_request=self.request,
            max_size=SIZE + 9,
            max_queue=4,
            compression=None,
            close_timeout=1,
        )
        self.host = "127.0.0.1:" + str(server.sockets[0].getsockname()[1])
        self.url = "http://" + self.host + "/#" + self.key
        return server


async def main():
    bridge = Bridge()
    async with await bridge.start() as server:
        print(
            "Private local link. Open in one tab. Ctrl+C stops the server.", flush=True
        )
        print(bridge.url, flush=True)
        await server.serve_forever()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
