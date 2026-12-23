# Pulse · voice control for a local workspace

[Watch the browser demo](browser-demo.mp4) · [Windows setup](WINDOWS.md) · [Architecture](ARCHITECTURE.md) · [Measurements](BENCHMARKS.md) · [Linux desktop option](DESKTOP.md)

Say **“open inbox, no open notes”** and move the labels while speaking. Pulse waits for the correction, reads the new locations with Tesseract, clicks the matching browser control and confirms the resulting view. It only opens local mock Inbox, Notes and Tasks pages. It never touches real mail or another application.

## Start in a browser

**Windows** — [Follow WINDOWS.md](WINDOWS.md) for PowerShell setup and the included local launcher.

**Linux** — Use CPython 3.12 and Tesseract 5 with eng trained data on PATH. PocketSphinx may need a compiler and Python headers. The CMake setting resolves a compatibility issue observed during the build.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
export CMAKE_POLICY_VERSION_MINIMUM=3.5
python -m pip install -r requirements.txt
tesseract --list-langs
python browser.py
```

Paste the full private terminal link into a fresh Chrome or Edge tab on the same machine. Keep it private. A new server process generates a new link. To reconnect, close the old tab and use the original printed link. Do not forward the port. The runtime requires no API keys or cloud services.

1. **Read only** — Press Inbox under Input. A prerecorded synthetic clip streams into local speech recognition. It produces text without navigating. The sample buttons feed PCM directly and are silent.
2. **Allow view changes** — Press Correct mid-sentence, then Move labels while speech is in progress. Look for Notes and the receipt count. Cancel keeps the current view. The large section buttons also support ordinary manual use.
3. **Optional real input** — Choose Share screen, selecting only the Pulse tab or window. Keep the board unobstructed. Wait for the frame count to advance, enable actions again, then choose Start microphone. Say “open tasks” and pause. Both permissions are independent. The default canvas also works with microphone input. Only one correction joined by “no” is supported.
4. **Stop** — Revoke actions for observation only. Escape, Stop or hiding the tab ends the session. Close the terminal with Ctrl+C. Screen pixels and microphone audio stay local and are not recorded by the runtime. A browser may retain its own site permissions.

The browser never injects OS input. Screen capture is limited by the user's chosen share. Only a locally matched grayscale board crop is passed over loopback. Use a dedicated, nonsensitive window. The page is intentionally strict about focus, calibration and stale frames. Real permission dialogs, Windows and physical hardware remain unverified.

## Verify

```sh
python pulse.py --demo
python -m unittest -v
python bench.py
python stress.py
python -m pip install -r reviewer-requirements.txt
python -m playwright install chromium
python ui_test.py
python media_test.py
python reviewer.py
```

The optional reviewer tools use fresh browser contexts. Set PULSE_CHROMIUM to a compatible local executable to use it instead of installing a browser through Playwright. No signed-in profile is used. ui_test exercises real DOM navigation with prerecorded audio. media_test supplies a simulated shared window and a synthetic Web Audio stream through the real worklet and endpoint detector. It requests no actual devices.

The benchmarks overwrite results.csv and browser-results.csv. With FFmpeg and DejaVu Sans or Arial, `python reviewer.py --record` rebuilds browser-demo.mp4 from an isolated fixture page with synchronized sample audio. [The second video](walkthrough.mp4) shows a stale coordinate rejection and a deliberately stalled OCR worker. Both are demonstrations of test inputs. See [DESKTOP.md](DESKTOP.md) for the separate X11 opt-in and fixture generation.

## Scope and development

[Scogo AI challenge](https://www.linkedin.com/feed/update/urn:li:activity:7539594970026995712/). The candidate requested this prototype. A coordinating assistant reviewed earlier iterations and directed portability improvements. OpenAI Codex implemented, exercised and documented the application, measurements and recordings. Candidate validation remains pending. No independent candidate authorship is claimed.
