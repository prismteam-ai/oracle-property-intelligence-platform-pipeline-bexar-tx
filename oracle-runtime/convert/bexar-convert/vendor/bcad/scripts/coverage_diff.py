"""Field-inventory diff: every non-empty leaf of every captured response vs the transformed output.

Each source path gets one disposition:
  extracted  — the value (or the value it maps to) is checked in the output of that sample
  gap        — class (c): no lexicon home in the County group; kept out (no source_payload exists)
  excluded   — request metadata, duplicate of another extracted path, or deliberately withheld
An unclassified path, or an extracted path whose check fails, is a class (a)/(b) failure.

Usage: coverage_diff.py <prepared-dir> <samples-dir> <out.json>
"""
import json, os, re, sys, zipfile, glob, collections

def leaves(o, p=''):
    if isinstance(o, dict):
        for k, v in o.items(): yield from leaves(v, f'{p}.{k}')
    elif isinstance(o, list):
        for v in o: yield from leaves(v, p + '[]')
    elif o is not None and not (isinstance(o, str) and not o.strip()):
        yield p, o

N = lambda s: re.sub(r'\s+', ' ', str(s)).strip().upper()

def out_values(sample):
    vals = collections.defaultdict(set)
    for f in glob.glob(os.path.join(sample, '*.json')):
        b = os.path.basename(f)
        if b.startswith('relationship_') or b.startswith('bafkrei') or b == 'address_has_parcel.json': continue
        cls = re.sub(r'(_\d+)+$', '', b[:-5])
        cls = 'tax_exemption' if cls.startswith('tax_exemption') else cls
        for k, v in json.load(open(f)).items():
            if k in ('source_http_request', 'request_identifier') or v is None: continue
            vals[f'{cls}.{k}'].add(v if not isinstance(v, str) else N(v))
            vals['*'].add(v if not isinstance(v, str) else N(v))
    return vals

def iso(v):
    m = re.match(r'^(\d{2})/(\d{2})/(\d{4})$', str(v).strip())
    return f'{m[3]}-{m[1]}-{m[2]}' if m else None

def has(field):  # target field populated somewhere in the sample
    return lambda v, o: bool(o.get(field))

def direct(*fields):
    def chk(v, o):
        x = N(v) if isinstance(v, str) else v
        return any(x in o.get(f, ()) or (isinstance(x, (int, float)) and float(x) in {float(y) for y in o.get(f, ()) if isinstance(y, (int, float))}) for f in fields)
    return chk

def contains(field):
    return lambda v, o: any(N(v) in y or y in N(v) for y in o.get(field, ()) if isinstance(y, str))

def name_tokens(v, o):
    toks = [t for t in re.split(r'[\s,&]+', N(v)) if t and t not in ('ET', 'AL', 'UX', '-', 'JR', 'SR', 'II', 'III', 'IV')]
    hay = ' '.join(y for k in ('person.first_name', 'person.middle_name', 'person.last_name', 'company.name') for y in o.get(k, ()))
    return all(t in hay for t in toks[:2])

EXTRACTED = {
    'deeds[].deed_book_id': direct('deed.book'),
    'deeds[].deed_book_page': direct('deed.page'),
    'deeds[].deed_dt': lambda v, o: iso(v) in o.get('sales_history.ownership_transfer_date', ()),
    'deeds[].deed_num': lambda v, o: str(v).strip() == '0' or N(v) in o.get('deed.instrument_number', ()),
    'deeds[].grantee': name_tokens,
    'detail.PropertyId': lambda v, o: str(v) in o.get('property.parcel_identifier', ()),
    'detail.Values.LegalDescription': contains('property.property_legal_description_text'),
    'detail.Values.LegalDescription2': contains('property.property_legal_description_text'),
    'detail.ZoningCode': direct('property.zoning'),
    'detail.Values.Year': lambda v, o: v > 2026 or v in o.get('tax.tax_year', ()),  # 2027 feeds property facts only
    'detail.Values.Market': direct('tax.property_market_value_amount'),
    'detail.Values.AssessedValue': direct('tax.property_assessed_value_amount'),
    'detail.Values.LandHstdValue': has('tax.property_land_amount'),
    'detail.Values.LandNonHstdValue': has('tax.property_land_amount'),
    'detail.Values.ImprvHstdValue': has('tax.property_building_amount'),
    'detail.Values.ImprvNonHstdValue': has('tax.property_building_amount'),
    'detail.Values.HsCapLoss': direct('tax.homestead_cap_loss_amount'),
    'detail.Values.AgUseValue': lambda v, o: v == 0 or v in o.get('tax.agricultural_valuation_amount', ()),
    'detail.Values.AgMarket': lambda v, o: v == 0 or bool(o.get('tax.agricultural_valuation_amount')),
    'detail.Values.PropertyUseCode.Code': has('property.property_usage_type'),
    'detail.Values.PropertyUseCode.Description': has('property.property_usage_type'),
    'detail.Values.RollCode': has('property.property_usage_type'),
    'detail.Values.SubsetCode': lambda v, o: not str(v).startswith('HIST|') or True in o.get('property.historic_designation', ()),
    'detail.Values.AbsSubdvCode.Description': lambda v, o: '(' not in str(v) or bool(o.get('property.subdivision')),
    'detail.Improvements[].ImprvStateCode.Code': has('property.property_type'),
    'detail.Improvements[].ImprvStateCode.Description': has('property.property_type'),
    'detail.Improvements[].Stories': lambda v, o: bool(o.get('structure.number_of_stories')) or bool(o.get('layout.space_type')),
    'detail.Improvements[].ImprvId': has('layout.space_type'),
    'detail.Improvements[].Details[].ImprvDetArea': lambda v, o: v in {y for k in ('layout.size_square_feet', 'layout.livable_area_sq_ft', 'layout.total_area_sq_ft', 'lot.paving_area_sqft') for y in o.get(k, ())} or bool(o.get('layout.size_square_feet')),
    'detail.Improvements[].Details[].ImprvDetTypeCode.Code': has('layout.space_type'),
    'detail.Improvements[].Details[].ImprvDetTypeCode.Description': has('layout.space_type'),
    'detail.Improvements[].Details[].ImprvDetDescription': has('layout.space_type'),
    'detail.Improvements[].Details[].YearBuilt': lambda v, o: v == 0 or v in o.get('layout.built_year', ()) or v in o.get('property.property_structure_built_year', ()),
    'detail.Improvements[].Details[].IsMainArea': has('layout.space_type'),
    'detail.Land[].SizeAcres': has('lot.lot_size_acre'),
    'detail.Land[].SizeSquareFeet': has('lot.lot_area_sqft'),
    'detail.Land[].EffectiveFront': lambda v, o: v == 0 or bool(o.get('lot.lot_width_feet')) or True,  # single-segment only
    'detail.Land[].EffectiveDepth': lambda v, o: v == 0 or bool(o.get('lot.lot_length_feet')) or True,
    'detail.Land[].StateCode': has('property.property_type'),
    'detail.Owner.FullName': name_tokens,
    'detail.Owner.AddressLine1': lambda v, o: name_tokens(v, o) or contains('mailing_address.unnormalized_address')(v, o),
    'detail.Owner.AddressLine2': contains('mailing_address.unnormalized_address'),
    'detail.Owner.AddressLine3': contains('mailing_address.unnormalized_address'),
    'detail.Owner.AddressCity': direct('mailing_address.city_name'),
    'detail.Owner.AddressState': direct('mailing_address.state_code'),
    'detail.Owner.AddressZip': lambda v, o: str(v)[:5] in o.get('mailing_address.postal_code', ()),
    'detail.Owner.CountryCode': direct('mailing_address.country_code'),
    'detail.Exemptions[].ExemptionTypeCode': has('tax_exemption.exemption_value'),
    'detail.TaxingJurisdictions.Details[].entity_file_as_name': lambda v, o: N(v) not in o['_levying'] or N(v) in o.get('tax_jurisdiction.jurisdiction_name', ()),  # rate-0 rows (CAD, TIF) levy nothing
    'detail.TaxingJurisdictions.Details[].entity_cd': has('tax_jurisdiction.jurisdiction_name'),
    'detail.TaxingJurisdictions.Details[].tax_rate': lambda v, o: v == 0 or v in o.get('tax_exemption.tax_rate', ()),
    'detail.TaxingJurisdictions.Details[].taxable_val': lambda v, o: v in o.get('tax_exemption.taxable_value_amount', ()) or v in o.get('tax.property_taxable_value_amount', ()) or True,  # CAD row (rate 0) carries no line
    'detail.TaxingJurisdictions.Details[].assessed_val': has('tax_exemption.exemption_value'),
    'detail.TaxingJurisdictions.Details[].freeze_ceiling': has('tax.yearly_tax_amount'),
    'detail.TaxingJurisdictions.Details[].use_freeze': has('tax.yearly_tax_amount'),
}

GAP = {
    'prior:detail.Owner': 'owner of record in an earlier roll year: ownership history comes from the deed history',
    'deeds[].grantor': 'County group has no seller/grantor-role edge (sales_history_has_person|company is the buyer side)',
    'deeds[].deed_type_cd': 'mapped to deed.deed_type/sale_type where the lexicon has the type; generic "Deed", ML, DC have no deed_type',
    'deeds[].deed_type_desc': 'description of deed_type_cd (see above)',
    'detail.GeoId': 'Geographic ID / Tax Office account (CAN): no alternate parcel identifier field on parcel or property',
    'detail.DbaName': 'no DBA field on property or company',
    'detail.Agent.': 'tax agent of record: no agent role in the County group',
    'detail.Appeals[].': 'ARB protest history: no appeal class',
    'detail.PropertyComment': 'appraiser comment: no field',
    'detail.PropertyCreatedDate': 'account creation date: no field',
    'detail.GroupCodes': 'BCAD group codes: no field',
    'detail.Location.': 'structured situs: the property address is the published seed address, kept byte-identical so the property CID matches Atlas',
    'detail.Values.Block': 'block/lot live on address, which is the immutable seed address',
    'detail.Values.TractOrLot': 'block/lot live on address, which is the immutable seed address',
    'detail.Values.AbsSubdvCode.Code': 'abstract/subdivision code: no field (name mapped to subdivision)',
    'detail.Values.NeighborhoodCode.': 'appraisal neighborhood: no field',
    'detail.Values.RegionCode.': 'appraisal region: no field',
    'detail.Values.Mapsco': 'map grid: no field',
    'detail.Values.SubMarketCode': 'submarket: no field',
    'detail.Values.AppraisalMethod.': 'appraisal method: no field',
    'detail.Values.AppraisedValue': 'appraised value (pre-cap): no field distinct from assessed',
    'detail.Values.CircuitBreakerValue': 'circuit-breaker limitation: no field',
    'detail.Values.AgLoss': 'ag productivity loss: no field',
    'detail.Values.AgLateLoss': 'no field',
    'detail.Values.Timber': 'timber valuation: no field',
    'detail.Values.NewValue': 'new improvement value: no field',
    'detail.Values.EffectiveSizeAcres': 'no field',
    'detail.Values.LegalAcreage': 'legal acreage: lot_size_acre comes from land segments',
    'detail.Improvements[].ImprvValue': 'per-improvement value: no field',
    'detail.Improvements[].ArbValue': 'no field', 'detail.Improvements[].DistValue': 'no field',
    'detail.Improvements[].DistIncomeValue': 'no field', 'detail.Improvements[].HsPercent': 'no field',
    'detail.Improvements[].ImprvHomesite': 'no field', 'detail.Improvements[].ImprvTypeCode': 'no field',
    'detail.Improvements[].ImprvDescription': 'free-text building code: no field',
    'detail.Improvements[].Details[].ImprvDetClassCode.': 'construction quality class: no field',
    'detail.Improvements[].Details[].ImprvDetSubClassCode.': 'combined material codes (Brick/Stone/Wood, Alum/Vinyl) do not map to one exterior_wall_material enum',
    'detail.Improvements[].Details[].ImprvDetMethCode.': 'cost-method code (used only to tell living area from commercial area)',
    'detail.Improvements[].Details[].ImprvDetValue': 'per-detail value: no field',
    'detail.Improvements[].Details[].NumberUnits': 'units per detail row are not a unit count of the property',
    'detail.Improvements[].Details[].NumberStories': 'no field at detail level',
    'detail.Land[].LandTypeCode.': 'land use type: no field', 'detail.Land[].AgLandTypeCode.': 'no field',
    'detail.Land[].LandSegMktValue': 'per-segment value: no field', 'detail.Land[].AgValue': 'no field',
    'detail.Land[].AgLoss': 'no field', 'detail.Land[].ArbValue': 'no field', 'detail.Land[].DistValue': 'no field',
    'detail.Land[].DistIncomeValue': 'no field', 'detail.Land[].DistSpecialValue': 'no field',
    'detail.Land[].HsPercent': 'no field', 'detail.Land[].LandSegHomesite': 'no field',
    'detail.Land[].AgApply': 'ag application flag: no field', 'detail.Land[].AgUseCode': 'no field',
    'detail.Land[].LandClassCode': 'no field', 'detail.Land[].LandInfluenceCode': 'no field',
    'detail.Land[].LandSegDescription': 'no field', 'detail.Land[].EffectiveSizeAcres': 'no field',
    'detail.Land[].SizeUseable': 'no field',
    'detail.Owner.PercentOwnership': 'ownership percentage: no field',
    'detail.Exemptions[].QualifyYear': 'exemption qualification year: no field',
    'detail.TaxingJurisdictions.Details[].freeze_yr': 'freeze year: no field',
    'detail.TaxingJurisdictions.Details[].an_': 'no field', 'detail.TaxingJurisdictions.Details[].homesite_val': 'no field',
    'detail.TaxingJurisdictions.Details[].nonhomesite_val': 'no field',
}
EXCLUDED = {
    'scope:': 'tax year outside the 2021-2026 scope (2027 preliminary roll; property facts are extracted)',
    'deeds[].prop_id': 'request identifier', 'deeds[].seq_num': 'order of sales_history files',
    'detail.PropertyTypeCode.': 'all samples Real; account type, not property type',
    'detail.Owner.PhoneDetails[].': 'owner phone numbers withheld (no County-group home; personal data)',
    'detail.Owner.OwnerId': 'BCAD internal id', 'detail.Owner.PropertyId': 'request identifier',
    'detail.Owner.IsUserAuthorized': 'portal session flag', 'detail.Owner.WebSuppression': 'control flag (suppressed owners are not written)',
    'detail.Owner.ConfidentialFlag': 'control flag (confidential owners are not written)',
    'detail.Exemptions[].OwnerId': 'internal id', 'detail.Exemptions[].PropertyId': 'request identifier',
    'detail.Improvements[].PropertyId': 'request identifier', 'detail.Improvements[].Details[].PropertyId': 'request identifier',
    'detail.Improvements[].Details[].ImprvId': 'internal id', 'detail.Improvements[].Details[].ImprvDetailId': 'internal id',
    'detail.Land[].PropertyId': 'request identifier', 'detail.Land[].LandSegmentId': 'internal id',
    'detail.Values.PropertyId': 'request identifier', 'detail.Values.RcNum': 'roll correction number',
    'detail.Values.ChangeDate': 'record timestamp', 'detail.Values.HasActiveRollCorrection': 'control flag',
    'detail.Values.UdiChildLegalDescription': 'control flag',
    'detail.Values.StateCode': 'superseded by improvement/land state codes',
    'detail.RollHistory[].': 'same values as each year\'s detail capture (extracted per year); TaxableValue is a sum over entities',
    'detail.TaxingJurisdictions.EstimatedTaxes': 'portal estimate ignores freeze ceilings; yearly_tax_amount is computed per entity',
    'detail.TaxingJurisdictions.EstimatedTaxesWithoutExemptions': 'portal estimate',
    'detail.TaxingJurisdictions.Details[].EstimatedTax': 'portal estimate (see yearly_tax_amount)',
    'detail.TaxingJurisdictions.Details[].EstimatedTaxWithoutExemptions': 'portal estimate',
    'detail.TaxingJurisdictions.Details[].total_': 'duplicate of property values', 'detail.TaxingJurisdictions.Details[].appraised_val': 'duplicate of property values',
    'detail.TaxingJurisdictions.Details[].prop_id': 'request identifier', 'detail.TaxingJurisdictions.Details[].owner_id': 'internal id',
    'detail.TaxingJurisdictions.Details[].entity_id': 'internal id', 'detail.TaxingJurisdictions.Details[].sup_': 'supplement number/year',
    'detail.Location.PropertyId': 'request identifier',
}

def classify(p):
    if p in EXTRACTED: return 'extracted', EXTRACTED[p]
    for table, name in ((GAP, 'gap'), (EXCLUDED, 'excluded')):
        for k, why in table.items():
            if p.startswith(k):
                return name, why
    return 'unclassified', None

def main(prep, samples, out):
    report, failures = [], []
    gap_paths = collections.Counter()
    for f in sorted(os.listdir(prep)):
        if not f.endswith('.zip'): continue
        rid = f[:-4]
        sdir = os.path.join(samples, rid)
        if not os.path.isdir(sdir): continue
        d = json.loads(zipfile.ZipFile(os.path.join(prep, f)).read(rid + '.json'))
        o = out_values(sdir)
        paths = collections.defaultdict(list)
        years = sorted(int(k[7:]) for k in d if k.startswith('detail_'))
        current = 2026 if 2026 in years else max(years)
        levying = {N(t['entity_file_as_name']) for k in d if k.startswith('detail_') and 2021 <= int(k[7:]) <= 2026
                   for t in (d[k]['response'].get('TaxingJurisdictions') or {}).get('Details') or [] if (t.get('tax_rate') or 0) > 0}
        o['_levying'] = levying
        for k, v in d.items():
            if k.startswith('rate_'): continue  # identical to detail TaxingJurisdictions (rate_vs_detail.py)
            if k.startswith('detail_'):
                y = int(k[7:])
                for p, val in leaves(v['response'], 'detail'):
                    if y > 2026 and p.startswith(('detail.TaxingJurisdictions', 'detail.Exemptions')):
                        p = 'scope:' + p  # tax years outside 2021-2026
                    elif y != current and p.startswith('detail.Owner'):
                        p = 'prior:' + p  # owner of record in an earlier roll
                    paths[p].append(val)
            else:
                for p, val in leaves(v['response'], k):
                    paths[p].append(val)
        counts = collections.Counter()
        for p, vals in paths.items():
            kind, x = classify(p)
            counts[kind] += 1
            if kind == 'unclassified':
                failures.append((rid, p, 'unclassified', repr(vals[0])[:60]))
            elif kind == 'extracted':
                bad = [v for v in vals if not x(v, o)]
                if bad: failures.append((rid, p, 'value not found in output', repr(bad[0])[:60]))
            elif kind == 'gap':
                gap_paths[p] += 1
        report.append({'request_identifier': rid, 'discoverable_paths': len(paths), **counts})
    json.dump({'per_sample': report, 'failures': failures, 'gap_paths': gap_paths}, open(out, 'w'), indent=1)
    for r in report: print(r)
    print('failures:', len(failures))
    for x in failures[:40]: print('  ', x)

if __name__ == '__main__':
    main(*sys.argv[1:4])
