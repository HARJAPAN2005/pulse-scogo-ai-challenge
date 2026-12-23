"""X11 adapter. Only a private Tk panel accepts synthetic button events."""

import queue
import sys
from time import perf_counter as clock
from PIL import Image

TOP = 145
SIZE = (960, 260)


class XPanel:
    def __init__(self, root, panel):
        from Xlib import display, X

        if root.tk.call("tk", "windowingsystem") != "x11" or sys.byteorder != "little":
            raise RuntimeError("Requires little-endian X11")
        self.d = display.Display(root.winfo_screen())
        self.screen = self.d.screen()
        if self.screen.root_depth != 24:
            raise RuntimeError("Requires 24-bit TrueColor")
        self.X = X
        self.root, self.panel = root, panel
        self.window = self.d.create_resource_object("window", panel.winfo_id())
        self.wrapper = (
            self.d.create_resource_object("window", root.winfo_id())
            .query_tree()
            .parent.id
        )
        self.receipt = None
        panel.bind("<ButtonRelease-1>", self.receive)

    def identity(self):
        p = self.panel
        focus = self.d.get_input_focus().focus
        if (
            not p.winfo_viewable()
            or p.winfo_id() != self.window.id
            or p.winfo_toplevel() is not self.root
            or self.root.focus_displayof() is None
            or getattr(focus, "id", None)
            not in (self.wrapper, self.root.winfo_id(), p.winfo_id())
            or (p.winfo_width(), p.winfo_height()) != (960, 600)
        ):
            return None
        x, y = p.winfo_rootx(), p.winfo_rooty() + TOP
        if (
            x < 0
            or y < 0
            or x + 960 > self.screen.width_in_pixels
            or y + 260 > self.screen.height_in_pixels
        ):
            return None
        return p.winfo_id(), x, y

    def pixels(self, identity):
        _, x, y = identity
        raw = self.screen.root.get_image(x, y, *SIZE, self.X.ZPixmap, 0xFFFFFFFF)
        if raw.depth != 24 or len(raw.data) != 960 * 260 * 4:
            raise RuntimeError("Unsupported pixel format")
        return Image.frombytes("RGB", SIZE, raw.data, "raw", "BGRX")

    def receive(self, event):
        self.receipt = (event.x, event.y - TOP)

    def dispatch(self, point, identity, deadline):
        x, y = point
        p = self.panel
        if (
            self.identity() != identity
            or p.winfo_containing(identity[1] + x, identity[2] + y) is not p
            or clock() > deadline
        ):
            return False
        # Pointer movement relative to this X window. Never inject global clicks.
        self.window.warp_pointer(x, y + TOP)
        self.d.sync()
        pointer = self.window.query_pointer()
        if (
            (pointer.win_x, pointer.win_y) != (x, y + TOP)
            or self.identity() != identity
            or clock() > deadline
        ):
            return False
        self.receipt = None
        for kind in ("<ButtonPress-1>", "<ButtonRelease-1>"):
            p.event_generate(kind, x=x, y=y + TOP, when="now")
        return self.receipt == point


class Desktop:
    def __init__(self, board, pipe, adapter):
        self.b, self.pipe, self.adapter = board, pipe, adapter
        self.armed = False
        self.origin = None

    def arm(self):
        self.origin = self.adapter.identity()
        if self.origin is None:
            raise RuntimeError("Focus the fully visible demo first")
        self.b.cancel()
        self.b.status = "Armed   /   Esc to stop"
        self.armed = True

    def stop(self):
        self.armed = False
        self.b.cancel()
        self.b.status = "Disarmed   /   close and restart"
        self.pipe.stop.set()

    def checked(self):
        if (
            not self.armed
            or self.pipe.stop.is_set()
            or self.adapter.identity() != self.origin
        ):
            self.stop()
            return None
        frame = self.adapter.pixels(self.origin)
        if (
            self.adapter.identity() != self.origin
            or frame.tobytes() != self.b.image.tobytes()
        ):
            self.stop()
            return None
        return frame

    def click(self, point, target, deadline):
        if (
            self.b.hit(point) != target
            or clock() > deadline
            or self.checked() is None
            or clock() > deadline
        ):
            return False
        return self.adapter.dispatch(point, self.origin, deadline)

    def capture(self):
        if self.armed:
            stamp = clock()
            frame = self.checked()
            if frame is not None:
                self.pipe.publish((self.b.version, stamp, frame))

    def execute(self):
        if self.armed:
            try:
                plan = self.pipe.actions.get_nowait()
            except queue.Empty:
                return
            self.b.execute(plan, self.click)
