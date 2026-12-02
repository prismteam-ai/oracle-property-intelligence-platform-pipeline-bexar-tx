#!/bin/bash
# Split shard B's unfinished jobs (coordinator 2026-12-02): stop B cleanly, last half of the unfinished APs -> shard B2
# (uploaded to transfer/legal-relink-shardB2-jobs.jsonl for the shard orb), restart B on the first half only.
# B's jobs.jsonl becomes done + first half (original kept as jobs.full.jsonl), so pull.py ends with DONE after its half.
set -e
B=$HOME/bexar-in/shardB/data; S=$HOME/bexar-in/next/shardB2; mkdir -p $S
cd /tmp && amp orb service stop sa-relink-shardb >/dev/null
sleep 3; [ -f $B/TERMINAL ] && { echo "TERMINAL present after stop:"; cat $B/TERMINAL; exit 1; }
[ -f $B/jobs.full.jsonl ] || cp $B/jobs.jsonl $B/jobs.full.jsonl
$HOME/bexar-data/venv/bin/python3 -I - "$B" "$S" <<'EOF'
import json, sys
B, S = sys.argv[1:]
jobs = [json.loads(l) for l in open(f"{B}/jobs.full.jsonl")]
done = {json.loads(l)["ap"] for f in ("raw.jsonl", "raw_full.jsonl") for l in (open(f"{B}/{f}") if __import__("os").path.exists(f"{B}/{f}") else []) if l.strip()}
todo = [j for j in jobs if j["ap"] not in done]
h = (len(todo) + 1) // 2; first, second = todo[:h], todo[h:]
keep = [j for j in jobs if j["ap"] in done] + first
with open(f"{B}/jobs.jsonl", "w") as f:
    for j in keep: f.write(json.dumps(j) + "\n")
with open(f"{S}/legal-relink-shardB2-jobs.jsonl", "w") as f:
    for j in second: f.write(json.dumps(j) + "\n")
assert not ({j["ap"] for j in first} & {j["ap"] for j in second}) and len(first) + len(second) + len(done & {j["ap"] for j in jobs}) == len(jobs)
print(json.dumps({"total": len(jobs), "done": len(done), "remaining": len(todo), "B_first_half": len(first), "B2": len(second)}))
EOF
sha256sum $S/legal-relink-shardB2-jobs.jsonl
bash $HOME/workspace/.amp/in/orb-backup/fb.sh s3 cp $S/legal-relink-shardB2-jobs.jsonl s3://elephant-oracle-county-repair/transfer/legal-relink-shardB2-jobs.jsonl >/dev/null
bash $HOME/workspace/.amp/in/orb-backup/fb.sh s3 cp s3://elephant-oracle-county-repair/transfer/legal-relink-shardB2-jobs.jsonl $S/readback.jsonl >/dev/null
sha256sum $S/readback.jsonl
cd /tmp && amp orb service start sa-relink-shardb --command 'bash /home/user/workspace/.amp/in/orb-backup/shardB_run.sh' | head -1
