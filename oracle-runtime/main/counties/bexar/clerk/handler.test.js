// node --test skills/use-oracle/runtime/counties/bexar/clerk/handler.test.js
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { handler, classifyParty, deedTitle, linkEvidence } from './handler.js';

const HERE = path.dirname(fileURLToPath(import.meta.url));

async function run(dir, mutate) {
  const caps = Object.fromEntries(JSON.parse(fs.readFileSync(path.join(dir, 'captures.json'), 'utf8')).captures
    .map((c) => [c.name, fs.readFileSync(path.join(dir, c.path), 'utf8')]));
  if (mutate) mutate(caps);
  const parcel = JSON.parse(fs.readFileSync(path.join(dir, 'parcel.json'), 'utf8'));
  const out = {};
  await handler({
    input: { parcel },
    readCapture: async (n) => { if (!(n in caps)) throw new Error(`Unknown capture: ${n}`); return caps[n]; },
    writeJson: async (n, v) => { out[n] = { ...v, request_identifier: parcel.request_identifier }; },
    writeRelationship: async ({ name, from, to }) => { out[name] = { from: { '/': `./${from}.json` }, to: { '/': `./${to}.json` } }; },
  });
  return out;
}

for (const pid of ['426080', '659295']) {
  test(`replay ${pid} matches the Elephant CLI 2 output`, async () => {
    const dir = path.join(HERE, 'fixtures', pid);
    const expected = JSON.parse(fs.readFileSync(path.join(dir, 'expected-output.json'), 'utf8'));
    assert.deepEqual(await run(dir), expected);
  });
}

test('a deed absent from the BCAD deed history is not written (stays unlinked)', async () => {
  const out = await run(path.join(HERE, 'fixtures', '426080'), (c) => { c['bcad-deed-history'] = '[]'; });
  assert.deepEqual(out, {});
});

test('consideration never becomes purchase_price_amount', async () => {
  for (const pid of ['426080', '659295']) {
    const out = await run(path.join(HERE, 'fixtures', pid), (c) => {
      const j = JSON.parse(c['clerk-deeds']); j.captures[0].rows[0].consideration = '$567,510.00'; c['clerk-deeds'] = JSON.stringify(j);
    });
    assert.ok(Object.keys(out).length > 0);
    for (const v of Object.values(out)) assert.equal(v.purchase_price_amount, undefined);
  }
});

test('non-DEED rows are skipped', async () => {
  const out = await run(path.join(HERE, 'fixtures', '426080'), (c) => {
    const j = JSON.parse(c['clerk-deeds']); j.captures[0].rows[0].docType = 'DEED OF TRUST'; c['clerk-deeds'] = JSON.stringify(j);
  });
  assert.deepEqual(out, {});
});

test('link evidence: instrument number or OPR volume/page only', () => {
  assert.deepEqual(linkEvidence({ docNumber: '20030143423' }, [{ deed_num: '20030143423', seq_num: 0 }]), { basis: 'bcad-deed_num', seq_num: 0 });
  assert.equal(linkEvidence({ docNumber: '20030143423' }, [{ deed_num: '0', deed_book_id: '7195', deed_book_page: '1426' }]), null);
  assert.deepEqual(linkEvidence({ docNumber: '1861702', bookVolumePage: 'OPR/4732/483', volume: '4732', page: '483' },
    [{ deed_num: '0', deed_book_id: '4732                ', deed_book_page: '0483                ', seq_num: 0 }]), { basis: 'bcad-volume-page', seq_num: 0 });
  assert.equal(linkEvidence({ docNumber: '72', bookVolumePage: '--/--/--' }, [{ deed_num: '72' }]).basis, 'bcad-deed_num');
});

test('party classification', () => {
  assert.deepEqual(classifyParty('GREENWOOD CHARLES LAWRENCE JR'), { kind: 'person', name: 'GREENWOOD CHARLES LAWRENCE JR', last: 'Greenwood', first: 'Charles', middle: 'Lawrence', suffix: 'Jr.' });
  assert.equal(classifyParty('SMITH JOHN TRUSTEE').middle, null);
  assert.equal(classifyParty('HIGHLAND HOMES-SAN ANTONIO LLC').kind, 'company');
  assert.equal(classifyParty('VIRAMONTES FAMILY REVOCABLE LIVING TRUST').kind, 'company');
  assert.equal(classifyParty('FARIAS IGNACIO R & JULIA J').kind, 'unmapped');
  assert.equal(classifyParty('PALISADES').kind, 'unmapped');
  assert.equal(classifyParty('UNKNOWN HEIRS OF JOHN DOE').kind, 'unmapped');
});

test('deed title from the OCR snippet', () => {
  const stamp = 'Doc# 1 01/15/2026 08:39 AM Page 1 of 4 Lucy Adame-Clark, Bexar County Clerk ';
  assert.equal(deedTitle(stamp + 'T.S. Number: 25-1 Borrower: X SUBSTITUTE TRUSTEE’S DEE').deedType, "Trustee's Deed");
  assert.equal(deedTitle('Transfer on Death Deed ' + stamp + 'IMPORTANT NOTICE').deedType, 'Transfer on Death Deed');
  assert.equal(deedTitle(stamp + 'SPECIAL WARRANTY DEED CORRECTION N NAME OF A TRUSTEE').deedType, 'Correction Deed');
  assert.equal(deedTitle(stamp + "SPECIAL WARRANTY DEED (WITH VENDOR'S LIEN)").deedType, 'Special Warranty Deed');
  assert.equal(deedTitle(stamp + 'NOTICE OF CONFIDENTIALITY RIGHTS: IF YOU ARE A NATURAL PERSON'), null);
  assert.equal(deedTitle(null), null);
});
