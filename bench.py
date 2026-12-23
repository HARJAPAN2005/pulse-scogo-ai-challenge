"""Paced paired replay. Run from the repository root."""

import csv
import numpy as np
from pulse import Board, Pipeline, decoder, replay, TARGETS, read


class TimedBoard(Board):
    def hear(self, words, final=False, guard=None):
        with self.lock:
            super().hear(words, final, guard)
            if final and self.pending:
                self.final = self.pending[2]


def onset(name):
    samples = np.frombuffer(b"".join(read(name)), dtype="<i2").astype(float)
    energy = np.sqrt(
        np.mean(samples[: len(samples) // 160 * 160].reshape(-1, 160) ** 2, axis=1)
    )
    return int(np.where(energy > 327.68)[0][0]) * 10


def summarize(rows):
    for mode in ["serial", "stream"]:
        data = np.array([r[3:] for r in rows if r[2] == mode], dtype=float)
        seconds = data[:, 0].sum() / 1000
        print(mode, "p50/p95/max total and tail ms")
        print(np.percentile(data[:, :2], [50, 95, 100], axis=0))
        print("actions/s, frames/s", len(data) / seconds, data[:, 2].sum() / seconds)
        print(
            "frames, drops, OCR calls, OCR wall ms, rejects", data[:, 2:7].sum(axis=0)
        )

        print("onset, intent and final block to intent p50/p95/max")
        print(np.percentile(data[:, 7:], [50, 95, 100], axis=0))


def run():
    model = decoder()
    rows = []
    for i in range(-1, 5):
        for mode in ["serial", "stream"][:: (-1) ** (i % 2)]:
            b = TimedBoard()
            if i % 2:
                b.rotate()
            pipe = Pipeline(b, model) if mode == "stream" else None
            try:
                for j, name in enumerate(TARGETS):
                    before = (b.captures, b.dropped, b.calls, b.busy, b.rejects)
                    if j == 2:
                        b.rotate()
                    total, tail = replay(b, pipe, name, model)
                    after = (b.captures, b.dropped, b.calls, b.busy, b.rejects)
                    delta = [a - z for a, z in zip(after, before)]
                    delta[3] *= 1000
                    if i >= 0:
                        decision = (b.ended - b.final) * 1000
                        rows.append(
                            [
                                i,
                                name,
                                mode,
                                total,
                                tail,
                                *delta,
                                total - onset(name),
                                decision,
                                tail - decision,
                            ]
                        )
            finally:
                if pipe:
                    pipe.close()
    with open("results.csv", "w", newline="") as f:
        csv.writer(f, lineterminator="\n").writerows(
            [
                [
                    "round",
                    "target",
                    "mode",
                    "total_ms",
                    "tail_ms",
                    "frames",
                    "drops",
                    "ocr_calls",
                    "ocr_wall_ms",
                    "rejects",
                    "speech_onset_ms",
                    "intent_to_action_ms",
                    "tail_to_intent_ms",
                ],
                *rows,
            ]
        )
    summarize(rows)


if __name__ == "__main__":
    run()
