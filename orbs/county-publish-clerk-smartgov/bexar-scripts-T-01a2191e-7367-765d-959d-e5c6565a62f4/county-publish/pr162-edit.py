import sys
b = open('/tmp/pr162-body.md').read()
top = ("**Merge only AFTER the TX/bexar county group with 748,618 properties is in the Atlas index** "
       "(Atlas PR https://github.com/elephant-xyz/atlas/pull/187, root `baguqeeraqkoxejunzj6ueh6cyuosqa5t6zkc2fi4vly5py7a526tbeas75za`). "
       "Merged earlier, the board would show Bexar below its current value (729,119 ÷ 752,257 = 96.9%).\n\n")
old_eff = "- A separate County publish, prepared but not yet uploaded, would hold 748,618 properties: 99.52% of 752,257."
new_eff = "- The County publish in elephant-xyz/atlas#187 holds 748,618 properties: 99.52% of 752,257."
assert old_eff in b; b = b.replace(old_eff, new_eff)
choice = """**Why the count stays 752,257 (not a like-for-like group count as in #164):**
- #164 could set Mecklenburg to exactly the group's parcel set because the Assessor table it counts is public and was compared with the group parcel by parcel.
- For Bexar the like-for-like source would be BCAD's certified roll by account, and BCAD publishes no free roll export with an account list, only the Certified Totals. The account list the group is built from (748,620 Property IDs) is 3,637 short of the certified 752,257, and those 3,637 accounts cannot be identified from public data.
- So the count stays the certified roll total (Real + Mobile Home accounts), and the group (748,618 = the 748,620 listed accounts less 2 that cannot be published, 633905 and 1237742) sits at 99.52% of it.

"""
anchor = "Ran `persist_feed.py repin"
assert anchor in b; b = b.replace(anchor, choice + anchor)
old_t = """Ran `persist_feed.py repin --as-of 2026-11-26`, which pinned 48029.

Tests:
- `python3 -m unittest discover -s county-coverage/tests`: 159 OK, 1 skipped.
- `node --test tests/*.test.mjs`: 252 pass."""
new_t = """Ran `persist_feed.py repin --as-of 2026-11-26`, which pinned 48029. Updated 2026-11-27 to follow #164: merged `main` (which now carries #164's 37119 pin) and re-ran the repin there; it pins only 48029 (same digest), so the PR's diff is still `parcel-counts.csv` (one row) and `county-reference-pins.json` (one line).

Tests (on the merged branch):
- `python3 -m unittest discover -s county-coverage/tests`: 163 run, OK (18 skipped).
- `node --test tests/*.test.mjs`: 253 pass."""
assert old_t in b; b = b.replace(old_t, new_t)
open('/tmp/pr162-body.new.md', 'w').write(top + b)
