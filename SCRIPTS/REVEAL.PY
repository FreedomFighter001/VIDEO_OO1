#!/usr/bin/env python3
"""
Reveal-duplicate with optional per-line letter shuffle.

Default mode:
    Final duplicate is byte-identical to the input.
    Reveal order is a uniform random shuffle of all symbol positions.

--shuffle-letters mode:
    For each line, the [a-zA-Z] letters are shuffled among that line's letter
    slots (same slots, same case, same per-line multiset). Non-letters never
    move. The final file therefore differs from the input but has all the
    correct letters and symbols.
    Reveal order remains a fully random shuffle of ALL positions (letters and
    symbols mixed).

Usage: python reveal_duplicate.py input.txt output.txt DURATION_SECONDS [--seed N] [--fps F] [--shuffle-letters]

Example 1: python3 REVEAL.PY INPUT.TXT OUTPUT.TXT 100
Example 2: python3 REVEAL.PY INPUT.TXT OUTPUT.TXT 200 --shuffle-letters
"""

import argparse
import filecmp
import random
import sys
import time
from collections import Counter

LETTERS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ")


# ---------------------------------------------------------------------------
# Letter shuffling (per line)
# ---------------------------------------------------------------------------

def shuffle_letters_per_line(text: str, rng: random.Random) -> str:
    """
    Shuffle [a-zA-Z] letters within each line's letter slots.
    Slots are fixed; only the letters occupying them change.
    Non-letter characters (incl. digits, punctuation, spaces, '\\r')
    are never touched.
    """
    # Keep line structure exactly: split on '\n' only, rejoin with '\n'.
    lines = text.split("\n")
    out_lines = []
    for line in lines:
        letter_idx = [i for i, ch in enumerate(line) if ch in LETTERS]
        if len(letter_idx) < 2:
            out_lines.append(line)
            continue

        letters = [line[i] for i in letter_idx]
        original_order = letters[:]

        # Best-effort: avoid returning the exact same ordering when possible.
        for _ in range(50):
            rng.shuffle(letters)
            if letters != original_order:
                break

        chars = list(line)
        for slot, ch in zip(letter_idx, letters):
            chars[slot] = ch
        out_lines.append("".join(chars))

    return "\n".join(out_lines)


# ---------------------------------------------------------------------------
# Positions / verification helpers
# ---------------------------------------------------------------------------

def build_positions(text: str):
    """Indices of chars that are not space and not a newline."""
    return [i for i, ch in enumerate(text) if ch not in (" ", "\n", "\r")]


def verify_identical(src: str, dst: str) -> int:
    same = filecmp.cmp(src, dst, shallow=False)
    print(f"identical_to_input: {same}")
    return 0 if same else 1


def verify_shuffled(original: str, result: str) -> int:
    ok = True

    # Length / line count preserved
    len_ok = len(original) == len(result)
    lines_ok = original.count("\n") == result.count("\n")
    ok &= len_ok and lines_ok
    print(f"length_preserved: {len_ok}")
    print(f"line_count_preserved: {lines_ok}")

    if not len_ok:
        print("non_letter_chars_preserved: False (length mismatch)")
        return 1

    # Non-letter chars identical at every index
    non_letter_ok = all(
        original[i] == result[i]
        for i, ch in enumerate(original)
        if ch not in LETTERS
    )
    ok &= non_letter_ok
    print(f"non_letter_chars_preserved: {non_letter_ok}")

    # Per-line letter multiset preserved
    multiset_ok = True
    for a, b in zip(original.split("\n"), result.split("\n")):
        la = Counter(ch for ch in a if ch in LETTERS)
        lb = Counter(ch for ch in b if ch in LETTERS)
        if la != lb:
            multiset_ok = False
            break
    ok &= multiset_ok
    print(f"per_line_letter_multiset_preserved: {multiset_ok}")

    differs = original != result
    print(f"differs_from_input: {differs}")

    return 0 if ok else 1


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("input", help="source .txt file")
    ap.add_argument("output", help="duplicate file to be revealed")
    ap.add_argument("duration", type=float, help="duration in seconds")
    ap.add_argument("--seed", type=int, default=None, help="random seed")
    ap.add_argument("--fps", type=float, default=30.0,
                    help="max file updates per second (default 30)")
    ap.add_argument("--shuffle-letters", action="store_true",
                    help="shuffle [a-zA-Z] letters per line so the final "
                         "file differs from the input while keeping every "
                         "letter and symbol correct")
    args = ap.parse_args()

    # Read preserving exact newlines
    with open(args.input, "r", encoding="utf-8", newline="") as f:
        original = f.read()

    # Two independent RNGs derived from the seed (deterministic when seeded)
    seed = args.seed if args.seed is not None else random.randrange(1 << 30)
    rng_letters = random.Random(seed)
    rng_reveal = random.Random(seed ^ 0x5EED)

    # Final target content
    if args.shuffle_letters:
        target = shuffle_letters_per_line(original, rng_letters)
    else:
        target = original

    # Positions to reveal (same slots for original and target)
    positions = build_positions(target)
    N = len(positions)

    # Initial blanked state: target with each symbol slot replaced by a space
    buf = list(target)
    for i in positions:
        buf[i] = " "
    blanked = "".join(buf)

    with open(args.output, "w", encoding="utf-8", newline="") as f:
        f.write(blanked)
        f.flush()

    if N == 0 or args.duration <= 0:
        with open(args.output, "w", encoding="utf-8", newline="") as f:
            f.write(target)
        print(f"symbols={N} duration={args.duration} -> done (no animation)")
        if args.shuffle_letters:
            return verify_shuffled(original, target)
        return verify_identical(args.input, args.output)

    # Fully random reveal order over ALL positions (letters + symbols mixed)
    order = positions[:]
    rng_reveal.shuffle(order)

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
            # Reveal everything whose scheduled moment has arrived
            while revealed < N and reveal_time(revealed) <= now:
                idx = order[revealed]
                buf[idx] = target[idx]   # delete space -> write correct char
                revealed += 1
                dirty = True

            # Throttled full rewrite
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

        # Final write: ensure the file equals the target exactly
        f.seek(0)
        f.truncate()
        f.write("".join(buf))
        f.flush()

    elapsed = time.monotonic() - start
    print(f"revealed {revealed}/{N} symbols in {elapsed:.2f}s "
          f"(target {T:.2f}s) [shuffle_letters={args.shuffle_letters}]")

    if args.shuffle_letters:
        return verify_shuffled(original, target)
    return verify_identical(args.input, args.output)


if __name__ == "__main__":
    raise SystemExit(main())