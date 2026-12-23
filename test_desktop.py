import itertools
import time
import unittest
from unittest.mock import Mock
from types import SimpleNamespace

from desktop import Desktop, XPanel
from pulse import Board, Pipeline, decoder, read, clock
from vision import draw_board, locate, TARGETS, POINTS


class ScreenTests(unittest.TestCase):
    def test_read_every_layout(self):
        for layout in itertools.permutations(TARGETS):
            points = locate(draw_board(layout))
            for x, name in zip(POINTS, layout):
                self.assertLess(abs(points[name][0] - x), 5)

    def test_ocr_ambiguity(self):
        self.assertNotIn("tasks", locate(draw_board(["tasks", "tasks", "notes"])))

    def test_withheld_final_after_escape(self):
        b = Board()
        guard = b.guard
        b.hear("open inbox", guard=guard)
        b.cancel()
        b.hear("open inbox", True, guard)
        self.assertIsNone(b.pending)


class SafetyTests(unittest.TestCase):
    def setUp(self):
        self.b = Board()
        self.pipe = Pipeline(self.b, decoder(), desktop=True)
        self.addCleanup(self.pipe.close)
        self.x = Mock()
        self.x.identity.return_value = (42, 0, 145)
        self.x.pixels.side_effect = lambda _: self.b.image.copy()
        self.x.dispatch.return_value = True
        self.d = Desktop(self.b, self.pipe, self.x)

    def plan(self):
        self.d.arm()
        self.b.hear("open inbox", True)
        self.pipe.actions.put_latest((self.b.pending, 0, clock(), (161, 128)))

    def test_no_permission(self):
        self.d.capture()
        self.d.execute()
        self.x.pixels.assert_not_called()
        self.x.dispatch.assert_not_called()

    def test_lost_focus_moves_and_replacement(self):
        for identity in [None, (42, 10, 145), (99, 0, 145)]:
            self.x.identity.return_value = (42, 0, 145)
            self.pipe.stop.clear()
            self.plan()
            self.x.identity.return_value = identity
            self.d.execute()
            self.assertFalse(self.d.armed)
            self.x.dispatch.assert_not_called()

    def test_focus_changed_during_read(self):
        self.plan()
        self.x.identity.side_effect = [(42, 0, 145), None]
        self.d.execute()
        self.x.dispatch.assert_not_called()

    def test_occluded(self):
        self.plan()
        image = self.b.image.copy()
        image.putpixel((150, 128), (0, 0, 0))
        self.x.pixels.side_effect = None
        self.x.pixels.return_value = image
        self.d.execute()
        self.x.dispatch.assert_not_called()
        self.assertFalse(self.d.armed)

    def test_stop_cancels_queued_action(self):
        self.plan()
        self.d.stop()
        self.d.execute()
        self.x.dispatch.assert_not_called()

    def test_missed_click(self):
        self.plan()
        self.x.dispatch.return_value = False
        self.d.execute()
        self.assertFalse(self.b.selected)

    def test_fixture_audio_ocr_mock_screen(self):
        self.d.arm()
        for chunk in read("change"):
            self.pipe.audio.put(chunk)
        self.pipe.audio.put(None)
        limit = clock() + 3
        while clock() < limit and not self.b.selected:
            self.d.capture()
            self.d.execute()
            time.sleep(0.03)
        self.assertEqual(self.b.selected, "notes")
        self.x.dispatch.assert_called_once()

    def test_pointer_scope_and_receipt(self):
        adapter = XPanel.__new__(XPanel)
        adapter.panel = panel = Mock()
        adapter.window = window = Mock()
        adapter.d = Mock()
        adapter.identity = self.x.identity
        origin = self.x.identity()
        self.assertFalse(adapter.dispatch((161, 128), origin, clock() + 1))
        window.warp_pointer.assert_not_called()
        panel.winfo_containing.return_value = panel
        window.query_pointer.return_value = SimpleNamespace(win_x=161, win_y=273)

        def deliver(kind, **args):
            if "Release" in kind:
                adapter.receive(SimpleNamespace(x=args["x"], y=args["y"]))

        panel.event_generate.side_effect = deliver
        self.assertTrue(adapter.dispatch((161, 128), origin, clock() + 1))
        self.assertEqual(panel.event_generate.call_count, 2)
        window.warp_pointer.assert_called_once_with(161, 273)


class DeadlineTests(unittest.TestCase):
    def test_expired_intent_on_fresh_frame(self):
        b = Board()
        b.pending = (1, "notes", clock() - 1.2)
        click = Mock()
        b.execute((b.pending, 0, clock(), (480, 128)), click)
        click.assert_not_called()
        self.assertEqual(b.status, "Blocked")

    def test_x11_pixel_conversion_and_crop(self):
        a = XPanel.__new__(XPanel)
        a.screen = Mock()
        a.X = SimpleNamespace(ZPixmap=2)
        get = a.screen.root.get_image
        get.return_value = SimpleNamespace(
            depth=24, data=bytes([10, 20, 30, 0]) * 960 * 260
        )
        image = a.pixels((77, 230, 200))
        get.assert_called_once_with(230, 200, 960, 260, 2, 0xFFFFFFFF)
        self.assertEqual(image.getpixel((0, 0)), (30, 20, 10))
        get.return_value.depth = 16
        with self.assertRaises(RuntimeError):
            a.pixels((77, 230, 200))
