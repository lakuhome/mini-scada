"""Run the native deadband comparison through Python FFI."""

import argparse
import ctypes
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("library", type=Path)
    args = parser.parse_args()
    library = ctypes.CDLL(str(args.library.resolve()))
    check = library.check_deadband
    check.argtypes = [ctypes.c_uint64, ctypes.c_uint64]
    check.restype = ctypes.c_int

    max_uint64 = (1 << 64) - 1
    cases = ((4, 5, 0), (5, 5, 1), (0, max_uint64, 0), (max_uint64, 0, 1))
    for delta, threshold, expected in cases:
        actual = check(delta, threshold)
        print(f"delta={delta} threshold={threshold} expected={expected} actual={actual}")
        if actual != expected:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
