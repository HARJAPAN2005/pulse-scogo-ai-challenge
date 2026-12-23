import asyncio, unittest
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, InvalidStatus
from browser import Bridge, Session, SIZE
from pulse import clock


class Origins(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.b = Bridge()
        self.server = await self.b.start()
        self.uri = "ws://" + self.b.host + "/stream"
        self.origin = "http://" + self.b.host

    async def asyncTearDown(self):
        self.server.close()
        await self.server.wait_closed()

    async def test_origin(self):
        for origin in (None, "https://other.invalid"):
            with self.assertRaises(InvalidStatus):
                async with connect(self.uri, origin=origin):
                    pass

    async def test_host(self):
        with self.assertRaises(InvalidStatus):
            async with connect(
                self.uri,
                origin=self.origin,
                additional_headers={"Host": "other.invalid"},
            ):
                pass

    async def test_token_and_exclusivity(self):
        async with connect(self.uri, origin=self.origin) as first:
            await first.send(self.b.key)
            self.assertIn('"armed": false', await first.recv())
            for key in ("bad", self.b.key):
                async with connect(self.uri, origin=self.origin) as other:
                    await other.send(key)
                    with self.assertRaises(ConnectionClosed):
                        await other.recv()

    async def test_frame_limit_and_unknown_actions(self):
        for data in (bytes(SIZE + 10), "click anything", "receipt:forged"):
            async with connect(self.uri, origin=self.origin) as ws:
                await ws.send(self.b.key)
                await ws.recv()
                await ws.send(data)
                with self.assertRaises(ConnectionClosed):
                    while True:
                        await asyncio.wait_for(ws.recv(), 2)
            await asyncio.sleep(0.15)


class Receipt(unittest.TestCase):
    def setUp(self):
        self.s = Session()
        self.addCleanup(self.s.pipe.close)
        self.s.b.hear("open tasks", True)
        self.plan = (self.s.b.pending, 0, clock(), (798, 128))
        self.s.waiting = ("proof", self.plan)
        self.s.armed = True

    def test_replay(self):
        self.s.receive("receipt:proof")
        self.assertEqual(self.s.receipts, 1)
        with self.assertRaises(ValueError):
            self.s.receive("receipt:proof")

    def test_revoked(self):
        self.s.receive("stop")
        with self.assertRaises(ValueError):
            self.s.receive("receipt:proof")
        self.assertFalse(self.s.receipts)

    def test_revised_intent(self):
        self.s.b.hear("open notes")
        self.s.receive("receipt:proof")
        self.assertFalse(self.s.receipts)

    def test_reject_bad_frame_and_audio(self):
        for data in (b"", b"\x02", b"\x03" + bytes(960), b"\x01" + bytes(SIZE + 8)):
            with self.assertRaises(ValueError):
                self.s.receive(data)
