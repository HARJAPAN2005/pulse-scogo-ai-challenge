import time
import unittest
from unittest.mock import patch

import pulse as p


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.b = p.Board()

    def plan(self):
        self.b.hear("open inbox", True)
        v, t, image = self.b.frame()
        return self.b.pending, v, t, p.locate(image)["inbox"]

    def test_backpressure(self):
        q = p.Latest()
        for i in range(10000):
            q.put_latest(i)
        self.assertEqual((q.qsize(), q.drops, q.get()), (1, 9999, 9999))

    def test_moved(self):
        plan = self.plan()
        self.b.rotate()
        self.b.execute(plan)
        self.assertFalse(self.b.selected)
        self.b.execute(self.plan())
        self.assertEqual(self.b.selected, "inbox")

    def test_expired(self):
        intent, v, t, pt = self.plan()
        self.b.execute((intent, v, t - 1, pt))
        self.assertFalse(self.b.selected)
        self.assertEqual(self.b.rejects, 1)

    def test_interruption(self):
        plan = self.plan()
        self.b.hear("open notes")
        self.b.execute(plan)
        self.assertFalse(self.b.selected)
        self.assertIsNone(self.b.pending)

    def test_unsupported(self):
        for words in (
            "delete",
            "open inbox then send",
            "open pink",
            "cancel",
            "open inbox no",
        ):
            self.b.hear(words, True)
            self.assertIsNone(self.b.pending)
        for pt in ((-1, 3), (480, 130), None, (9999, 5)):
            self.b.execute((*self.plan()[:3], pt))
            self.assertFalse(self.b.selected)

    def test_correction_and_cancel_audio(self):
        d = p.decoder()
        p.recognize(d, p.read("change"), self.b)
        self.assertEqual(self.b.pending[1], "notes")
        p.recognize(d, p.read("cancel"), self.b)
        self.assertIsNone(self.b.pending)

    def test_stalled_perception(self):
        locate = p.locate

        def slow(frame):
            if self.b.calls == 0:
                time.sleep(0.5)
            return locate(frame)

        with patch.object(p, "locate", slow):
            pipe = p.Pipeline(self.b, p.decoder())
            try:
                time.sleep(0.09)
                self.b.rotate()
                self.b.hear("open inbox", True)
                self.assertTrue(self.b.done.wait(2))
                self.assertEqual(self.b.selected, "inbox")
                self.assertGreater(pipe.frames.drops, 0)
                self.assertGreater(self.b.rejects, 0)
            finally:
                pipe.close()

    def test_paced_latency_and_cache(self):
        pipe = p.Pipeline(self.b, p.decoder())
        try:
            total, tail = p.replay(self.b, pipe, "notes")
            self.assertGreater(total, 1200)
            self.assertTrue(0 <= tail < 1000)
            self.assertEqual(self.b.calls, 1)
        finally:
            pipe.close()
