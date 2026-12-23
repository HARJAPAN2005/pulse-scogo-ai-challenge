# Optional Linux desktop and framebuffer paths

Say **“open inbox, no open notes”**. Pulse waits for the final words, reads three visually identical controls and opens Notes using the detected word center. Move the labels while speaking. A stale coordinate must be discarded.

[Watch the 26-second walkthrough](walkthrough.mp4) · [Architecture](ARCHITECTURE.md) · [Measurements](BENCHMARKS.md) · [Raw trials](results.csv)

Pulse is a constrained local computer-use prototype for the [Scogo AI challenge](https://www.linkedin.com/feed/update/urn:li:activity:7539594970026995712/). It can open three temporary views in its own window. No real mailbox, files, forms or third-party applications are connected. No service account, API key or paid inference is needed.

## Reproduce the tested path

Use Linux x86-64 with Python 3.12 and Tesseract 5 with English trained data. The board lettering is bundled in three PNG cards. On Debian-family systems the relevant system packages include tesseract-ocr, tesseract-ocr-eng and fonts-dejavu-core. Have a compiler, Python headers and CMake available if PocketSphinx needs a source build. The environment variable below resolves a CMake compatibility issue encountered during setup. Installation downloads dependencies.

```sh
python3.12 -m venv ../pulse-env
. ../pulse-env/bin/activate
export CMAKE_POLICY_VERSION_MINIMUM=3.5
python -m pip install -r requirements.txt
tesseract --list-langs
python pulse.py --demo
python -m unittest -v
python bench.py
python stress.py
```

The demo feeds recorded synthetic PCM to PocketSphinx in real time. Expect Inbox, Tasks and Notes to open at three different positions. No speaker, display or microphone is used. The benchmark replaces results.csv. Stress injects a 2 FPS service limit and prints a separate summary.

## Interactive modes

Install Tk for the chosen Python version and use a visible display. These paths require additional validation on a desktop.

| Command | Source and effect |
| --- | --- |
| `python pulse.py` | Click sample buttons. The agent reads the app framebuffer and switches views in memory. |
| `python pulse.py --mic` | Start the default microphone immediately. Use the same framebuffer. |
| `python pulse.py --desktop` | Opt into X11 capture and pointer control. The Arm button must be clicked before samples can trigger actions. |
| `python pulse.py --desktop --mic` | Arm to begin continuous X11 capture and microphone input together. |

Say “open inbox”, “open notes”, “open tasks”, one correction joined by “no”, or “cancel”. Pause between commands. Microphone mode requires PortAudio (libportaudio2) and mono 16 kHz input. The grammar can misinterpret other speech. A pause can split a correction. Use Stop or Escape for an immediate desktop disarm. A spoken cancel is recognized at the utterance boundary and leaves completed selections intact.

### Desktop safety and smoke test

Use a local, little-endian, 24-bit X11 display with an unobstructed 960 × 600 panel. Keep it focused and stationary. The OS pointer moves. Button events are addressed directly to the Tk panel. No global clicks or keystrokes are emitted. A focus, position or image mismatch disarms the desktop agent. Close and restart to re-arm. Exact pixel matching can refuse scaled or color-managed displays. Wayland, Windows and macOS are outside the supported configuration.

For a one-shot check on an isolated X11 display, run `python x11_smoke.py --allow-demo-pointer`, focus the window and click Arm. It feeds a buffered correction, captures the screen region, verifies OCR and expects a widget click receipt for Notes. Escape aborts. This check was **not run successfully here**. No display was attached, Xvfb was absent and the available Xorg dummy server could not open local sockets. No access restrictions were bypassed. The automated suite uses mocked X11 surfaces with real speech decoding and OCR.

Screen pixels and microphone input remain local. X11 reads only the board rectangle, which could briefly contain an overlapping window. Mismatches are rejected before OCR. Do not place sensitive information over it. Live input is never recorded by the application. Keep the X server local.

## Walkthrough and fixtures

With FFmpeg supporting H.264 and AAC, run `python pulse.py --record` from this directory. This overwrites silent.mp4, track.wav and walkthrough.mp4. Desktop and microphone options cannot be combined with recording. The video captures the app renderer, labels synthetic speech and shows a scripted layout race plus a separate 500 ms OCR stall. The counters, transcripts and resulting selections come from the running pipeline. It is not footage of a hardware session.

Fixture phrases in samples/ are open inbox, open notes, open tasks, open inbox no open notes and cancel. Regenerate with FFmpeg's Flite slt voice, substituting the phrase and filename.

```sh
ffmpeg -f lavfi -i "flite=text='open inbox':voice=slt" -af apad=pad_dur=0.25 -ar 16000 samples/inbox.wav
```
