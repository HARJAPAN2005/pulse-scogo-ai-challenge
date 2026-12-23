"""Explicitly synthetic 2 FPS service limit. No latency claims use this run."""

import time
from pulse import Board, Pipeline, decoder, clock

if __name__ == "__main__":
    b = Board()
    detect = b.detect

    def slow(image):
        start = clock()
        points = detect(image)
        time.sleep(max(0, 0.5 - (clock() - start)))
        return points

    b.detect = slow
    pipe = Pipeline(b, decoder())
    start = clock()
    try:
        while clock() - start < 4:
            b.rotate()
            time.sleep(0.1)
        elapsed = clock() - start
        print(
            "elapsed, frames, dropped, OCR, queued",
            elapsed,
            b.captures,
            b.dropped,
            b.calls,
            pipe.frames.qsize(),
        )
    finally:
        pipe.close()
