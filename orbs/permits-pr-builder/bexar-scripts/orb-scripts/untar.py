#!/usr/bin/env python3
"""Extract a tar stream from stdin into argv[1] (data filter: no absolute/.. paths, no devices).
Directories get 0755 and files 0644 (0755 if any exec bit), so read-only vendor/ dirs don't block it."""
import os, sys, tarfile
dest = sys.argv[1]
def filt(m, path):
    m = tarfile.data_filter(m, path)
    if m.isdir():
        return m.replace(mode=0o755, deep=False)
    if m.isfile():
        return m.replace(mode=0o755 if m.mode & 0o111 else 0o644, deep=False)
    return m
n = 0
with tarfile.open(fileobj=sys.stdin.buffer, mode="r|") as t:
    for m in t:
        t.extract(m, dest, filter=filt); n += 1
print(f"extracted {n} members", file=sys.stderr)
