"""Fetch every part's top block (?format=raw) from ipfs.filebase.io and hash it to its CID. usage: check_parts.py <cids.txt>"""
import base64, hashlib, subprocess, sys
bad = []
for c in open(sys.argv[1]).read().split():
    pre = bytes([1, 0x70, 0x12, 0x20]) if c.startswith("bafy") else bytes([1, 0x55, 0x12, 0x20])
    p = subprocess.run(["curl", "-fsS", "-m", "300", f"https://ipfs.filebase.io/ipfs/{c}?format=raw"], capture_output=True)
    got = "b" + base64.b32encode(pre + hashlib.sha256(p.stdout).digest()).decode().lower().rstrip("=") if p.returncode == 0 else None
    if got != c:
        bad.append((c, p.returncode))
print({"parts": len(open(sys.argv[1]).read().split()), "bad": bad})
