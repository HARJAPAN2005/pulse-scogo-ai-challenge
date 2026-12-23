# Windows quick start

Use a **local** Windows machine with a recent Edge or Chrome browser. The browser path is designed for Windows. The recorded tests ran in isolated Chromium on Linux. No model keys, payment or cloud account are required.

## One-time installation

1. Extract Pulse-source-v3.zip. Open the inner **pulse** folder that contains browser.py. Keep it in a short local path such as C:\Pulse.
2. Install 64-bit CPython 3.12 with its launcher, and Tesseract 5 with English trained data. The launcher checks the usual Program Files folder. With a custom install, put the folder containing tesseract.exe on PATH.
3. Open PowerShell in that folder. Run the block below. It installs dependencies in the project virtual environment. No activation script or execution policy change is needed.

```powershell
py -3.12 -m venv .venv
$env:CMAKE_POLICY_VERSION_MINIMUM = '3.5'
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (Test-Path "$env:ProgramFiles\Tesseract-OCR\tesseract.exe") {
    $env:Path = "$env:ProgramFiles\Tesseract-OCR;$env:Path"
}
tesseract --list-langs
.\.venv\Scripts\python.exe pulse.py --demo
```

Look for eng in the language list and three successful opens in the demo. If PocketSphinx needs a source build, install the Visual Studio C++ Build Tools with Windows SDK and CMake, then retry the dependency install. Software installation may need local IT approval. No admin rights or security setting changes are required by the app itself.

## Each review session

Double-click **start-windows.cmd**, or run `.\.venv\Scripts\python.exe browser.py` in the configured terminal. Leave it running. Copy the full printed link, including everything after #, into one browser tab. Never share this link. It changes with each server launch. The tab removes its key from the address bar. If you reload, close the tab and reopen the original terminal link.

* First click Inbox under Input. The recognized words appear without navigation.
* Click Allow view changes, then Correct mid-sentence. Click Move labels before speech finishes. Look for Notes and one confirmed switch.
* For optional live input, select Share screen **before** enabling the microphone. Pick only the Pulse tab or window. Keep both corner marks visible at normal zoom. Sharing resets action permission. Confirm that the frame counter advances, then click Allow view changes and Start microphone. Say “open tasks” and pause. Permission to share never authorizes other tabs or OS controls.
* Revoke actions to keep observing. Stop or Escape ends the session. Stop browser sharing as well if its indicator remains visible. Press Ctrl+C in the server terminal.

If the screen chooser hides this tab, choose its dedicated window instead. A covered board, scaling or unsupported browser can prevent calibration. Use the default canvas path if that happens. Do not disable browser security controls. The samples use the same local decoder without needing microphone access.
