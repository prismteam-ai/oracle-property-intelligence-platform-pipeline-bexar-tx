"""Build an accounts.csv row (the advanced-search-zip export's columns) from a BCAD 2026 detail."""


def find(d, key):
    if isinstance(d, dict):
        if key in d:
            return d[key]
        for v in d.values():
            r = find(v, key)
            if r is not None:
                return r
    elif isinstance(d, list):
        for v in d:
            r = find(v, key)
            if r is not None:
                return r
    return None


def row(d):
    t = d.get("PropertyTypeCode") or {}
    years = sorted({int(x["Year"]) for x in d.get("RollHistory") or [] if x.get("Year") and int(x["Year"]) >= 2026})
    nb = find(d, "NeighborhoodCode") or {}
    situs = " ".join(((d.get("Location") or {}).get("FullAddress") or "").split())
    return {"request_identifier": str(d["PropertyId"]), "geo_id": d.get("GeoId") or "",
            "property_type": f"{t.get('Code')} ({t.get('Description')})", "situs": situs,
            "neighborhood_code": (nb.get("Code") if isinstance(nb, dict) else str(nb)) or "",
            "roll_years": ";".join(map(str, years)), "seed_year": "2026"}
