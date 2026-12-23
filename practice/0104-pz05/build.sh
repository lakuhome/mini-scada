#!/bin/sh
set -eu
gcc -g -c -fPIC changed.S -o changed.o
gcc -shared changed.o -o libgate.so
gcc -no-pie -O0 -g probe.c changed.o -o debug
gcc -no-pie -O2 -DNDEBUG probe.c changed.o -o release
PYTHONPATH=../.. python verify.py
