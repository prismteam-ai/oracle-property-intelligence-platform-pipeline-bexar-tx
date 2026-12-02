// Gap fill: classify Clerk deed titles and party names with the Clerk handler's own rules (handler.js, imported as
// ESM from a copy), plus TDHCA buyer names, which TDHCA prints FIRST [MIDDLE] LAST and sometimes runs several people
// together ("EDGAR A. CRICKARDKENT B. CRICKARD"); a buyer becomes a person only when it is unambiguously one person.
// usage: node gapfill_classify.mjs <handler.mjs> < {titles:[ocr], clerk:[name], tdhca:[name]} > same keys, results
import fs from 'node:fs';
import { pathToFileURL } from 'node:url';

const { deedTitle, classifyParty } = await import(pathToFileURL(process.argv[2]).href);
const req = JSON.parse(fs.readFileSync(0, 'utf8'));

const SUFFIX = { JR: 'Jr.', SR: 'Sr.', II: 'II', III: 'III', IV: 'IV' };
const title = (w) => w.toLowerCase().replace(/(^|[ \-'.,])([a-z])/g, (m, s, c) => s + c.toUpperCase());

// "A B, C D" lists people: every piece must be one person, else the buyer stays unmapped.
function tdhcaParties(raw) {
  const c = classifyParty(raw); // company / collective rules are the Clerk handler's, on the whole string
  if (c.kind === 'company') return [c];
  const pieces = (raw || '').split(',').map((x) => x.trim()).filter(Boolean);
  const people = pieces.map(tdhcaParty);
  const bad = people.find((x) => x.kind !== 'person');
  return bad ? [{ ...bad, name: raw }] : people;
}

function tdhcaParty(raw) {
  const c = classifyParty(raw);
  if (c.kind !== 'person') return { kind: c.kind === 'company' ? 'company-in-list' : 'unmapped', reason: c.reason || c.kind, name: c.name };
  const name = c.name;
  if (/[&\/]| AND /.test(name.toUpperCase())) return { kind: 'unmapped', reason: 'several-people', name };
  const toks = name.toUpperCase().replace(/\./g, ' ').split(/\s+/).filter(Boolean);
  let suffix = null;
  if (toks.length > 2 && SUFFIX[toks[toks.length - 1]]) suffix = SUFFIX[toks.pop()];
  if (toks.some((t) => !/^[A-Z][A-Z'\-]*$/.test(t))) return { kind: 'unmapped', reason: 'non-name-characters', name };
  // FIRST LAST, or FIRST <initial> LAST; anything longer may be two people run together.
  if (!(toks.length === 2 || (toks.length === 3 && toks[1].length === 1))) {
    return { kind: 'unmapped', reason: 'ambiguous-name', name };
  }
  return { kind: 'person', name, first: title(toks[0]), middle: toks.length === 3 ? toks[1] : null, last: title(toks[toks.length - 1]), suffix };
}

process.stdout.write(JSON.stringify({
  titles: (req.titles || []).map((t) => deedTitle(t)),
  clerk: (req.clerk || []).map((n) => classifyParty(n)),
  tdhca: (req.tdhca || []).map((n) => tdhcaParties(n)),
}));
