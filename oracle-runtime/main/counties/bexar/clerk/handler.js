// Bexar County Clerk (GovOS/Kofile PublicSearch) deed index -> County data group
// sales_history + deed + file + grantee person/company, for ONE BCAD property.
//
// Inputs (Transform v2 prepared ZIP, built by build-input.mjs):
//   parcel.json / address.json   BCAD prop_id seed (request_identifier = prop_id)
//   capture `clerk-deeds`        JSON {captures:[{source_http_request, receipt_sha256, rows:[<FETCH_DOCUMENTS_FULFILLED byHash row>]}]}
//   capture `bcad-deed-history`  raw body of GET property-deed-history?propertyId=<prop_id>
//
// Link rule (no parcel key on the Clerk index): a Clerk row is written only when the
// BCAD deed history of this property lists it, by instrument number (deed_num) or, for
// pre-instrument OPR volumes, by volume + page. Address and NCB/lot/block only find
// candidates upstream; they never link. Unlinked rows are not written.
//
// Not mapped on purpose: consideration (Clerk prints the companion loan amount, not a
// price -> never purchase_price_amount), grantors (the lexicon has no seller role),
// legal description (no home without a property entity), recorded date (only one date
// slot; ownership_transfer_date takes the instrument date, as BCAD deed_dt does).

export const config = { timeoutMs: 60000 };

export const PARSER_VERSION = 'bexar-clerk-deed/1';

const DOC_URL = 'https://bexar.tx.publicsearch.us/doc/';

// Deed title as printed on page 1 (Clerk OCR snippet, after the recording stamp).
// Order matters: the earliest title in the snippet wins, ties go to the first pattern.
const TITLES = [
  [/CORRECTION\s+(?:[A-Z']+\s+){0,3}DEED|DEED\s+OF\s+CORRECTION/, 'Correction Deed', 'ConveyanceDeed'],
  [/DEED\s+IN\s+LIEU/, 'Deed in Lieu of Foreclosure', 'ConveyanceDeed'],
  [/SUBSTITUTE\s+TRUSTEE'?S?'?\s+DEED|TRUSTEE'?S?'?\s+DEED/, "Trustee's Deed", 'ConveyanceDeed'],
  [/SHERIFF'?S?'?\s+DEED/, "Sheriff's Deed", 'ConveyanceDeed'],
  [/TRANSFER\s+ON\s+DEATH\s+DEED/, 'Transfer on Death Deed', 'ConveyanceDeed'],
  [/GIFT\s+DEED/, 'Gift Deed', 'ConveyanceDeed'],
  [/EXECUTOR'?S?'?\s+DEED|EXECUTRIX'?S?'?\s+DEED/, 'Personal Representative Deed', 'ConveyanceDeed'],
  [/ADMINISTRATOR'?S?'?\s+DEED|ADMINISTRATRIX'?S?'?\s+DEED/, "Administrator's Deed", 'ConveyanceDeed'],
  [/TAX\s+DEED/, 'Tax Deed', 'ConveyanceDeed'],
  [/SPECIAL\s+WARRANTY\s+DEED/, 'Special Warranty Deed', 'ConveyanceDeedWarrantyDeed'],
  [/(?:GENERAL\s+)?WARRANTY\s+DEED/, 'Warranty Deed', 'ConveyanceDeedWarrantyDeed'],
  [/QUIT\s*-?\s*CLAIM\s+DEED/, 'Quitclaim Deed', 'ConveyanceDeedQuitClaimDeed'],
];

const COMPANY = /\b(LLC|L\.?L\.?C|INC|INCORPORATED|LP|L\.?P|LTD|LLP|PLLC|TRUST|BANK|CORP|CORPORATION|COMPANY|CO|HOMES|PARTNERS|PARTNERSHIP|CITY|COUNTY|STATE|ESTATE|EST|ASSOCIATION|ASSN|FUND|HOLDINGS|PROPERTIES|INVESTMENTS?|MORTGAGE|FEDERAL|NATIONAL|SECRETARY|AUTHORITY|DISTRICT|ISD|CHURCH|MINISTRIES|FOUNDATION|GROUP|VENTURES|BUILDERS|DEVELOPMENT|REALTY|CAPITAL|SERVICES|ENTERPRISES|UNITED STATES|USA|AGENCY|DEPARTMENT|UNIVERSITY|SCHOOL|HOUSING|LENDING|FINANCIAL|FINANCE|CREDIT|UNION|SOCIETY|CLUB|COUNCIL|REIT|SERIES)\b/;
const COLLECTIVE = /\b(HEIRS|UNKNOWN|ET AL|ETAL|ET UX|ETUX|ET VIR)\b/;
const CAPACITY = new Set(['TRUSTEE', 'TRUSTEES', 'TR', 'TRS', 'EXECUTOR', 'EXECUTRIX', 'EXEC', 'ADMINISTRATOR', 'ADMINISTRATRIX', 'ADMR', 'IND', 'INDEPENDENT', 'GUARDIAN', 'RECEIVER', 'AGENT', 'ATTORNEY-IN-FACT', 'POA']);
const SUFFIX = { JR: 'Jr.', SR: 'Sr.', II: 'II', III: 'III', IV: 'IV' };
const NAME_RE = /^[A-Z][a-z]*([ \-',.][A-Za-z][a-z]*)*$/;
const MIDDLE_RE = /^[A-Z][a-zA-Z\s\-',.]*$/;

function title(word) {
  return word.toLowerCase().replace(/(^|[ \-'.,])([a-z])/g, (m, sep, ch) => sep + ch.toUpperCase());
}

function isoDate(mdy) {
  const m = /^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec((mdy || '').trim());
  if (!m) return null;
  if (m[3] === '1900' && m[1] === '1' && m[2] === '1') return null; // Clerk placeholder
  return `${m[3]}-${m[1].padStart(2, '0')}-${m[2].padStart(2, '0')}`;
}

export function deedTitle(ocr) {
  // The snippet is the first ~199 OCR characters of page 1: normalise curly quotes and
  // accept a title cut at the end of the snippet ("SUBSTITUTE TRUSTEE'S DEE").
  const text = (ocr || '').toUpperCase().replace(/[\u2018\u2019`]/g, "'").replace(/\s+/g, ' ');
  const cut = text.replace(/\b(DE|DEE)$/, 'DEED');
  let best = null;
  for (const [re, deedType, docType] of TITLES) {
    const m = re.exec(cut);
    if (m && (!best || m.index < best.index)) best = { index: m.index, end: m.index + m[0].length, deedType, docType, text: m[0] };
  }
  if (best && best.deedType !== 'Correction Deed' && /CORRECTION/.test(cut.slice(Math.max(0, best.index - 20), best.end + 15))) {
    best = { ...best, deedType: 'Correction Deed', docType: 'ConveyanceDeed' };
  }
  return best;
}

export function classifyParty(raw) {
  const name = (raw || '').replace(/\s+/g, ' ').trim();
  if (!name) return { kind: 'empty' };
  const up = name.toUpperCase();
  if (COMPANY.test(up)) return { kind: 'company', name };
  if (COLLECTIVE.test(up)) return { kind: 'unmapped', reason: 'collective-party', name };
  const toks = up.replace(/[,.]/g, ' ').split(/\s+/).filter(Boolean);
  // Capacity words after a person's name ("SMITH JOHN TRUSTEE") are not part of the name.
  while (toks.length > 2 && CAPACITY.has(toks[toks.length - 1])) toks.pop();
  if (toks.some((t) => /[^A-Z'\-]/.test(t))) return { kind: 'unmapped', reason: 'non-name-characters', name };
  let suffix = null;
  if (toks.length > 2 && SUFFIX[toks[toks.length - 1]]) suffix = SUFFIX[toks.pop()];
  if (toks.length < 2) return { kind: 'unmapped', reason: 'single-token-name', name };
  // Clerk index order: LAST FIRST [MIDDLE...]
  const last = title(toks[0]);
  const first = title(toks[1]);
  const middle = toks.length > 2 ? toks.slice(2).map(title).join(' ') : null;
  if (!NAME_RE.test(last) || !NAME_RE.test(first) || (middle && !MIDDLE_RE.test(middle))) {
    return { kind: 'unmapped', reason: 'name-pattern', name };
  }
  return { kind: 'person', name, last, first, middle, suffix };
}

const trim0 = (s) => String(s ?? '').trim().replace(/^0+(?=\d)/, '');

export function linkEvidence(row, bcadRows) {
  const inst = String(row.docNumber || '').trim();
  const hasVp = row.bookVolumePage && row.bookVolumePage !== '--/--/--' && row.volume && row.page;
  for (const d of bcadRows) {
    const num = String(d.deed_num || '').trim();
    if (inst && num && num !== '0' && num === inst) return { basis: 'bcad-deed_num', seq_num: d.seq_num };
    if (hasVp && trim0(d.deed_book_id) && trim0(d.deed_book_id) === trim0(row.volume) && trim0(d.deed_book_page) === trim0(row.page)) {
      return { basis: 'bcad-volume-page', seq_num: d.seq_num };
    }
  }
  return null;
}

export async function handler({ input, readCapture, writeJson, writeRelationship }) {
  const clerk = JSON.parse(await readCapture('clerk-deeds'));
  const bcadText = (await readCapture('bcad-deed-history')).trim();
  const bcadRows = bcadText ? JSON.parse(bcadText) : [];
  const seen = new Set();
  let n = 0;
  for (const cap of clerk.captures) {
    const req = cap.source_http_request;
    for (const row of cap.rows) {
      if (row.docType !== 'DEED') continue; // umbrella DEED only; DT/RELEASE/etc are other groups
      if (seen.has(String(row.docId))) continue;
      seen.add(String(row.docId));
      if (!linkEvidence(row, bcadRows)) continue; // unmatched deeds stay unlinked
      n += 1;
      const sh = `sales_history_${n}`;
      const t = deedTitle(row.ocrText);
      const sale = { ownership_transfer_date: isoDate(row.instrumentDate), source_http_request: req };
      if (t && /SUBSTITUTE\s+TRUSTEE/.test(t.text)) sale.sale_type = 'TrusteeNonJudicialForeclosureSale';
      await writeJson(sh, sale);

      const deed = { source_http_request: req };
      if (row.docNumber) deed.instrument_number = String(row.docNumber);
      if (row.bookVolumePage && row.bookVolumePage !== '--/--/--') {
        if (row.book) deed.book = String(row.book);
        if (row.volume) deed.volume = String(row.volume);
        if (row.page) deed.page = String(row.page);
      }
      if (t) deed.deed_type = t.deedType;
      await writeJson(`deed_${n}`, deed);
      await writeRelationship({ type: 'sales_history_has_deed', name: `relationship_${sh}_deed_${n}`, from: sh, to: `deed_${n}` });

      await writeJson(`file_${n}`, {
        document_type: t ? t.docType : 'ConveyanceDeed',
        file_format: null,
        name: `Bexar County Clerk ${row.docType} ${row.docNumber}`,
        original_url: `${DOC_URL}${row.docId}`,
        ipfs_url: null,
        source_http_request: req,
      });
      await writeRelationship({ type: 'deed_has_file', name: `relationship_deed_${n}_file_${n}`, from: `deed_${n}`, to: `file_${n}` });

      let p = 0;
      let c = 0;
      for (const party of row.parties || []) {
        if (party.type !== 'grantee' || !party.name) continue;
        const cls = classifyParty(party.name);
        if (cls.kind === 'person') {
          p += 1;
          const stem = `person_${n}_${p}`;
          await writeJson(stem, {
            birth_date: null,
            first_name: cls.first,
            last_name: cls.last,
            middle_name: cls.middle,
            prefix_name: null,
            suffix_name: cls.suffix,
            us_citizenship_status: null,
            veteran_status: null,
            source_http_request: req,
          });
          await writeRelationship({ type: 'sales_history_has_person', name: `relationship_${sh}_${stem}`, from: sh, to: stem });
        } else if (cls.kind === 'company') {
          c += 1;
          const stem = `company_${n}_${c}`;
          await writeJson(stem, { name: cls.name, sunbiz_document_number: null, source_http_request: req });
          await writeRelationship({ type: 'sales_history_has_company', name: `relationship_${sh}_${stem}`, from: sh, to: stem });
        }
      }
    }
  }
}
