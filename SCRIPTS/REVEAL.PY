#!/usr/bin/env python3
"""
Reveal-duplicate: create a copy of a text file that starts as all spaces
(non-space chars blanked) and progressively fills in the correct characters
at their original positions over a given duration. By the end the duplicate
is byte-identical to the original.

Usage: python3 REVEAL.PY INPUT.TXT OUTPUT.TXT DURATION_SECONDS [--seed N] [--shuffle-letters] [--letters-first]

Example: python3 REVEAL.PY INPUT.TXT OUTPUT.TXT 60 --shuffle-letters --letters-first
"""

import argparse
import filecmp
import random
import sys
import time

LETTERS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ")


def build_positions(text: str):
    """Return list of indices of chars that are not space and not newline."""
    return [i for i, ch in enumerate(text)
            if ch not in (' ', '\n', '\r')]


def build_order(positions, rng, shuffle_letters=False, letters_first=False):
    """
    Return the sequence in which positions will be revealed.

    - shuffle_letters=False: uniform shuffle of all positions (original behavior).
    - shuffle_letters=True : [a-zA-Z] positions are shuffled among themselves;
                             other positions keep original index order.
                             Merged by original index so reveal still progresses
                             roughly left-to-right, unless letters_first=True,
                             in which case all shuffled letters are revealed first.
    """
    if not shuffle_letters:
        order = positions[:]
        rng.shuffle(order)
        return order

    letters = [i for i in positions if chr_at is None]  # placeholder, filled below
    # (rebuild properly below using the text via closure argument)
    return None  # replaced by version below


def make_reveal_order(text, positions, rng, shuffle_letters, letters_first):
    if not shuffle_letters:
        order = positions[:]
        rng.shuffle(order)
        return order

    letter_positions = [i for i in positions if text[i] in LETTERS]
    other_positions = [i for i in positions if text[i] not in LETTERS]

    rng.shuffle(letter_positions)        # shuffle only [a-zA-Z] reveal order
    # other_positions keep their natural (left-to-right) order

    if letters_first:
        # reveal all shuffled letters first, then the rest left-to-right
        return letter_positions + other_positions

    # Otherwise merge the two already-ordered streams by original file index,
    # so the reveal still sweeps across the file while letters are internally
    # randomized.
    merged = []
    li = oi = 0
    while li < len(letter_positions) and oi < len(other_positions):
        if letter_positions[li] <= other_positions[oi]:
            merged.append(letter_positions[li]); li += 1
        else:
            merged.append(other_positions[oi]); oi += 1
    merged.extend(letter_positions[li:])
    merged.extend(other_positions[oi:])
    return merged


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", help="source .txt file")
    ap.add_argument("output", help="duplicate file to be revealed")
    ap.add_argument("duration", type=float, help="duration in seconds")
    ap.add_argument("--seed", type=int, default=None, help="random seed")
    ap.add_argument("--fps", type=float, default=30.0,
                    help="max file updates per second (default 30)")
    ap.add_argument("--shuffle-letters", action="store_true",
                    help="shuffle reveal order of [a-zA-Z] characters only "
                         "(each char still stays at its original position)")
    ap.add_argument("--letters-first", action="store_true",
                    help="with --shuffle-letters: reveal all letters first, "
                         "then the remaining symbols")
    args = ap.parse_args()

    # Read preserving exact newlines (newline='' keeps \r\n as-is)
    with open(args.input, "r", encoding="utf-8", newline="") as f:
        original = f.read()

    positions = build_positions(original)
    N = len(positions)

    # Initial duplicate: original with all symbols blanked to spaces
    buf = list(original)
    for i in positions:
        buf[i] = " "
    blanked = "".join(buf)

    with open(args.output, "w", encoding="utf-8", newline="") as f:
        f.write(blanked)
        f.flush()

    if N == 0 or args.duration <= 0:
        final_text = original if args.duration <= 0 else blanked
        with open(args.output, "w", encoding="utf-8", newline="") as f:
            f.write(final_text)
        print(f"symbols={N} duration={args.duration} -> done (no animation)")
        return verify(args.input, args.output)

    rng = random.Random(args.seed)
    order = make_reveal_order(
        original, positions, rng,
        shuffle_letters=args.shuffle_letters,
        letters_first=args.letters_first,
    )

    T = float(args.duration)
    def reveal_time(i: int) -> float:
        return i * T / N

    min_interval = 1.0 / max(args.fps, 0.001)

    revealed = 0
    last_write = 0.0
    start = time.monotonic()
    dirty = False

    with open(args.output, "w", encoding="utf-8", newline="") as f:
        f.write(blanked)
        f.flush()

        while revealed < N:
            now = time.monotonic() - start
            while revealed < N and reveal_time(revealed) <= now:
                idx = order[revealed]
                buf[idx] = original[idx]   # delete space, insert correct symbol
                revealed += 1
                dirty = True

            if dirty and (now - last_write >= min_interval or revealed == N):
                f.seek(0)
                f.truncate()
                f.write("".join(buf))
                f.flush()
                last_write = now
                dirty = False

            if revealed < N:
                next_t = reveal_time(revealed)
                sleep_for = min(next_t - now, min_interval)
                if sleep_for > 0:
                    time.sleep(sleep_for)

        f.seek(0)
        f.truncate()
        f.write("".join(buf))
        f.flush()

    elapsed = time.monotonic() - start
    print(f"revealed {revealed}/{N} symbols in {elapsed:.2f}s "
          f"(target {T:.2f}s) "
          f"[shuffle_letters={args.shuffle_letters}, "
          f"letters_first={args.letters_first}]")
    return verify(args.input, args.output)


def verify(src: str, dst: str) -> int:
    try:
        same = filecmp.cmp(src, dst, shallow=False)
    except Exception as e:  # noqa: BLE001
        print(f"verify error: {e}", file=sys.stderr)
        return 1
    print(f"identical: {same}")
    return 0 if same else 1


if __name__ == "__main__":
    raise SystemExit(main())