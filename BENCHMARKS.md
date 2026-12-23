# Where the time went

The same local speech and OCR models ran in both modes. Overlapping work and reusing detections cut median delay after the final audio block from **148.36 to 14.83 ms**. Median streaming latency from estimated speech onset was **1.231 seconds**. The one-second target was missed from onset. All 30 measured core selections were correct.

## Paired core comparison

Each row measures wall-clock milliseconds ending at the in-memory selection, except the final row which isolates recognition finalization. [Raw observations](results.csv).

| Start or interval | Serial p50 | Serial p95 | Concurrent p50 | Concurrent p95 |
| --- | ---: | ---: | ---: | ---: |
| Clip start | 1583.51 | 1693.21 | 1450.74 | 1490.87 |
| Estimated speech onset | 1363.51 | 1473.21 | 1230.74 | 1270.87 |
| Last PCM block delivered | 148.36 | 230.10 | 14.83 | 32.25 |
| Final valid intent emitted | 122.16 | 210.97 | 14.10 | 29.67 |
| Last PCM block to final intent | 18.77 | 35.59 | 0.95 | 7.66 |

The onset estimate is the start of the first 10 ms PCM window with RMS amplitude above 1% of full scale. It was 220 ms into each clip. It is a signal threshold, not manual phoneme annotation. The final block includes 250 ms of added silence. File boundaries substitute for a live endpoint. Final intent is timestamped when the grammar accepts the complete transcript. Independently computed percentiles need not sum.

| Timed work | Serial | Concurrent |
| --- | ---: | ---: |
| Selections per elapsed playback second including reaction | 0.638 | 0.703 |
| Capture rate, frames/s | 0.64 | 29.62 |
| Frames captured / replaced unread | 15 / 0 | 632 / 30 |
| OCR invocations | 15 | 10 |
| Aggregate OCR wall time, ms | 2090.23 | 1491.99 |
| Speech decodes | 15 | 15 |
| External inference calls | 0 | 0 |

Caching reduced OCR invocations by one third. The experiment changes scheduling and caching together. Wall time includes process startup. This is an inference work proxy and does not establish total CPU, energy or monetary savings. Capture and validation have costs of their own.

### Protocol

Run `python bench.py`. Linux x86-64, CPython 3.12.16, NumPy 2.3.5, Pillow 13.0.0, PocketSphinx 5.0.4, Tesseract 5.5.0 with English data and one OpenMP thread. Both modes reuse the decoder, JSGF, OCR algorithm, paced synthetic PCM, layouts and executor.

* After one three-command warm-up per mode, five rounds alternate which mode runs first. Each opens Inbox, Notes and Tasks. Labels rotate before Tasks. The first two commands share a layout. Each mode starts a new board per round.
* Serial waits for buffered audio, captures once, decodes, performs OCR and executes. Concurrent capture and speech overlap. Cached detections are joined with completed intents on subsequent frames. No injected delays enter the timing experiment.
* perf_counter measures the core path. Startup, WAV reads and shutdown are excluded. Background capture can overlap setup. Per-trial counter deltas can vary at boundaries. Rates divide counts by summed clip-to-selection seconds. NumPy uses linear percentile interpolation.

## End-to-end browser fixture

Run `python reviewer.py` after the optional Playwright setup. [Nine observations](browser-results.csv) came from a fresh headless Chromium 141.0.7390.0 context using Playwright 1.62.0 and a compatible packaged Chromium executable on Linux. The browser ran three repetitions of the three sample commands with a layout change before each Tasks command. Every resulting DOM view and server receipt was verified.

| Time to DOM view change, ms | p50 | p95 |
| --- | ---: | ---: |
| Clip start | 1459.60 | 1526.52 |
| Estimated speech onset | 1239.60 | 1306.52 |
| Final PCM send | 37.70 | 55.22 |

Browser performance marks bracket paced sample delivery and the synchronous change to the target view. This includes the local WebSocket path, canvas capture, backend processing and offer validation. It excludes fetch time, physical display repaint and receipt round-trip. The final-intent split above uses the backend clock only. No browser timestamp was subtracted from a Python timestamp. This separate run has no serial browser comparator. It is not a live microphone or screen-sharing benchmark.

## Overload and limits

Run `python stress.py`. The separate [overload run](stress.txt) on the shared core intentionally caps detector service at approximately two FPS and rotates the scene about ten times per second. In 4.03 s it captured 118 frames, replaced 109 unread frames and invoked OCR eight times. A frame can be in flight or reuse a layout. No latency figures above include this artificial delay.

Repeated synthetic commands on a shared CPU are a narrow workload. The 29 automated tests and isolated Chromium scenarios do not establish accuracy in ambient noise, Windows compatibility, real picker behavior, microphone delay or general desktop control.
