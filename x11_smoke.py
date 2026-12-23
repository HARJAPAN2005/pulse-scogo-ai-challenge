"""Manual opt-in integration check. Requires an isolated X11 display."""

import sys
import tkinter as tk
from PIL import ImageTk
from desktop import Desktop, XPanel
from pulse import Board, Pipeline, decoder, read, clock
from view import render


def main():
    if sys.argv[1:] != ["--allow-demo-pointer"]:
        raise SystemExit("Read README.md before using --allow-demo-pointer")
    b = Board()
    b.source = "X11  /  SYNTHETIC VOICE  /  INTEGRATION TEST"
    root = tk.Tk()
    root.title("Pulse • Esc to stop")
    panel = tk.Label(root, bd=0, highlightthickness=0, padx=0, pady=0)
    panel.pack()

    def paint(msg):
        panel.photo = ImageTk.PhotoImage(render(b, msg))
        panel.configure(image=panel.photo)
        root.update_idletasks()

    paint("Focus this window and click Arm to test one local click.")
    pipe = Pipeline(b, decoder(), desktop=True)
    d = Desktop(b, pipe, XPanel(root, panel))
    passed = False

    def finish():
        d.stop()
        root.destroy()

    root.bind("<Escape>", lambda e: finish())

    def tick():
        nonlocal passed
        try:
            d.capture()
            d.execute()
            if b.selected == "notes":
                passed = True
                paint("PASS   /   X11 capture and widget click acknowledged")
                root.after(1500, finish)
            elif not d.armed or clock() > deadline:
                finish()
            else:
                root.after(33, tick)
        except Exception:
            finish()
            raise

    def start():
        nonlocal deadline
        d.arm()
        button.configure(state="disabled")
        deadline = clock() + 6
        for chunk in read("change"):
            pipe.audio.put_nowait(chunk)
        pipe.audio.put_nowait(None)
        tick()

    deadline = 0
    button = tk.Button(root, text="Arm X11 capture and one test click", command=start)
    button.pack()
    try:
        root.mainloop()
    finally:
        pipe.close()
    if not passed:
        raise SystemExit("No confirmed click")
    print("PASS: opened Notes on X11")


if __name__ == "__main__":
    main()
