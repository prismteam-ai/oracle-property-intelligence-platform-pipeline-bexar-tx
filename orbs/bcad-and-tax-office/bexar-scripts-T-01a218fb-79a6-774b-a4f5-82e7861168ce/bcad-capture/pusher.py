"""Upload each finished batch tar, in INDEX.txt order, to its presigned PUT URL (put-urls*.tsv).

A batch counts as finished once it has an INDEX.txt line (written after the tar is renamed into
place). After an HTTP 2xx, "name<TAB>sha256" is appended to PUSHED.txt. A batch that fails 3
attempts, or one with no URL (in no put-urls*.tsv file), is written to PUSH-ERRORS.txt
and pushing stops until that file is removed. URLs are secrets: they never reach a log or file.
"""
import glob, os, subprocess, time

OUT = "/home/user/workspace/batches"
INDEX, PUSHED, ERRORS = (f"{OUT}/{n}" for n in ("INDEX.txt", "PUSHED.txt", "PUSH-ERRORS.txt"))

now_s = lambda: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def log(msg):
    print(f"{now_s()} {msg}", flush=True)


def lines(path):
    return [l.split("\t") for l in open(path).read().splitlines() if l.strip()] if os.path.exists(path) else []


def put(path, url):
    """One curl PUT; returns None on success, else an error text with the URL removed."""
    r = subprocess.run(["curl", "-sS", "--fail", "--retry", "3", "-X", "PUT", "--upload-file", path, "-o", "/dev/null",
                        "-w", "%{http_code}", url], capture_output=True, text=True)
    if r.returncode == 0 and r.stdout.strip().startswith("2"):
        return None
    msg = f"curl exit {r.returncode}, http {r.stdout.strip() or '?'}: {r.stderr.strip()}"
    return msg.replace(url, "<url>").replace(url.split("?")[0], "<url>")


def fail(name, msg):
    with open(ERRORS, "a") as f:
        f.write(f"{now_s()}\t{name}\t{msg}\n")
    log(f"{name}: FAILED, see PUSH-ERRORS.txt")


def main():
    while True:
        if not os.path.exists(ERRORS):
            urls = {l[0]: l[1] for f in sorted(glob.glob(f"{OUT}/put-urls*.tsv")) for l in lines(f) if len(l) > 1}
            done = {l[0] for l in lines(PUSHED)}
            for name, _accounts, _size, digest in lines(INDEX):
                if name in done:
                    continue
                if name not in urls:
                    fail(name, "no presigned URL for this batch (in no put-urls*.tsv file)")
                    break
                for attempt in range(3):
                    err = put(f"{OUT}/{name}", urls[name])
                    if err is None:
                        break
                    log(f"{name}: attempt {attempt + 1} failed: {err}")
                    time.sleep(30)
                if err:
                    fail(name, f"3 attempts failed; last: {err}")
                    break
                with open(PUSHED, "a") as f:
                    f.write(f"{name}\t{digest}\n")
                log(f"{name}: uploaded")
        time.sleep(30)


if __name__ == "__main__":
    main()
