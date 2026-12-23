# From a shared board to a confirmed browser action

```text
Canvas or selected share → crop + local checks → newest grayscale frame → Tesseract ┐
                                                                                  ├→ guarded offer
Sample PCM or mic → AudioWorklet for mic → bounded FIFO → PocketSphinx final intent ┘
       guarded offer → current DOM hit test → section button → verified title → one-use receipt
```

## Local transport and consent

browser.py binds IPv4 loopback on an ephemeral port. It serves an allowlist of assets and accepts a WebSocket only at /stream with the exact local Host and Origin. A per-process random 256-bit secret travels in the URL fragment and the first socket message. The page strips the fragment immediately. One authenticated connection may own the session. A local user who sees the terminal link can reuse it after disconnect. Do not expose the port or share that link.

The server refuses oversized messages, unexpected operations, invalid sequence numbers and forged receipts. Compression is off. Incoming WebSocket buffering is bounded. The page forbids third-party scripts and frames. Capture, microphone access and agent navigation each have their own opt-in. There is no global cursor or shell capability in this path. Browser events can only address three predetermined controls. No consequential action is implemented.

## Independent work

* web/app.js samples a canvas at a nominal 25 Hz. getDisplayMedia switches to a user-selected source. A bounded scratch canvas locates the corner marks, crops to 960 × 260, compares average intensity and checks the letter shapes against the current workspace. Calibration failure withholds frames and revokes navigation. These visual checks are heuristics. Avoid sharing sensitive windows.
* Binary frame packets contain a channel byte, two unsigned 32-bit numbers for layout and frame sequence, and 249,600 grayscale bytes. The backend validates the current layout and mean difference, then replaces the unread frame. The maximum packet is 249,609 bytes. The browser stops sending frames if its outgoing buffer backs up.
* Fixture audio uses up to 1,280 PCM bytes per message and an explicit end marker. Microphone input uses getUserMedia, a 16 kHz AudioContext and a silent AudioWorklet output. The worklet sends 480 mono samples per packet to PocketSphinx Endpointer. A bounded queue preserves speech order. No cloud STT or recording API is used.
* Separate speech and vision workers reuse the existing Pipeline. The board images include three fixed PNG labels rendered with DejaVu Sans Bold, avoiding a platform-specific font lookup. Tesseract reads the captured label locations. A semantic hit region checks the result. Version caching assumes the app owns every valid layout. This is a scoped workspace agent, not a general desktop controller.

## Execution and failure

A 20 ms publisher issues at most one outstanding offer. It checks intent identity, board version, age, permission and hit region. The browser checks the exact frame sequence and local age, current tab focus and visibility, fresh crop, layout version and the element under the proposed point. It invokes only the matching button and returns a random single-use receipt after the view title matches. The server revalidates the original plan before counting a switch. A receipt is confirmation from this client, not independent evidence against a malicious client. A lost receipt can leave the local view changed but unconfirmed. Expiry disarms the session. No automatic global action or undo is attempted.

The browser walkthrough uses fixture audio. The media integration test simulates the source through actual MediaStream objects. Neither tests a physical microphone or the operating system's share picker.

## Framebuffer and Linux adapter

The only action is opening one temporary workspace section. Speech names the section. Tesseract locates its label. The executor separately checks that the predicted point is inside the matching control.

```text
App copy or verified X11 crop → latest frame → cached OCR ───┐
                                                            ├→ latest plan → validate → open
PCM → bounded FIFO → streaming PocketSphinx → final intent ──┘                    ↑
                                                version, deadline, hit region, fresh X11 pixels
```

### Four independently scheduled loops

1. **Observe.** In framebuffer mode a thread copies a 960 × 260 image approximately every 33 ms. In desktop mode Tk schedules capture after each refresh. XPanel reads that rectangle from the X root using GetImage, checks the focused window and compares all pixels to the current render. A one-slot mailbox discards unread older frames. The version increments for every board mutation. Selection indicators stay outside the captured region.
2. **Listen.** Replay feeds 40 ms blocks and a final marker. Optional live capture uses PocketSphinx Endpointer with PortAudio. A bounded 64-block FIFO preserves audio ordering. The microphone worker exits on overrun or sustained saturation. A changed partial invalidates the previous plan. Only a complete grammar match can create an intent. “Open inbox no open notes” resolves to Notes. Escape invalidates the current recognition generation. Desktop Stop also terminates the pipeline.
3. **Infer.** A worker masks dark glyphs against light backgrounds using vertical contrast at ±45 pixels. Tesseract reads English sparse text from a grayscale image on stdin. Each allowed word must occur once and score at least 70. Word bounding boxes yield the candidate centers. No color or coordinate table is passed to OCR. A valid cached layout avoids another Tesseract process. Every new frame can join the cached map with a final intent. Unconsumed plans can retry after 120 ms.
4. **Execute.** A separate thread handles framebuffer plans. Tk dispatches the desktop queue on an 8 ms timer so all widget operations stay on the UI thread. Capture and execution share that event loop in desktop mode and can delay each other. Speech and OCR remain independent. The executor checks the exact pending intent, board version, 350 ms frame age, one-second intent age and an inset hit region derived from the live widget layout. A stale frame can be retried. Missing, ambiguous or wrong targets fail closed.

### The desktop boundary

After explicit command-line opt-in and manual arming, the adapter pins the native panel ID and root coordinates. It checks Tk ownership, visibility, dimensions, X input focus and display bounds. Immediately before dispatch it captures the board again and verifies every pixel. It checks the widget under the predicted screen coordinate, moves the real pointer relative to that X window and verifies the resulting position, deadline and focus. Press and release events target the panel directly. A matching release receipt is required for the view change. No global input injection is available.

The compositor and other applications can still move between checks. Targeted events limit the effect of that race. X11 is a trusted local environment here, not an isolation boundary against hostile clients. The program cannot transact, delete, send, or execute arbitrary commands. Any future consequential operation would need a separate capability and explicit confirmation of the action and destination.

### Failure modes and evidence

* Small vocabulary speech recognition can force unrelated sounds into known words. Cancellation cannot undo a completed action. The app has no irreversible actions.
* Layout caching is valid because the app owns the render and checks external pixels. Uncontrolled windows would require a different approach. Fonts, scaling, OCR versions and live endpointing matter.
* The tests cover permutations, duplicate words, backlog, stale frames, late intents, cancellation, disarmed capture, focus loss, occlusion, coordinate scope and click receipts. X11 tests use mocks. The live integration check is opt-in.
* Source map — pulse.py owns the pipeline and replay, vision.py the detector, desktop.py the X11 boundary and view.py the Tk presentation and recording. bench.py and stress.py isolate the timing and saturation experiments.
