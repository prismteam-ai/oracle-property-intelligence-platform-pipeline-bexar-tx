# Bexar permit feasibility scripts (thread T-01a22e4c-98ca-7058-a9d8-7ba65ae2cd51)

Read-only feasibility probes for Asana 1220942327964311. No harvesters, builds or uploads were written in this orb.

- `bcad-hgo/hgo_check.sh` — agent-browser loop: searches the BCAD Harris Govern portal and lists the detail-page sections and "permit" mentions for the first real property. Source: BCAD property search (permit-row check).
- `bcad-hgo/hgo_api.js` — in-page fetch (run via `agent-browser eval`) of the portal's basic-search API for a few city phrases. Source: BCAD property search.
- `bcad-hgo/hgo_detail.js` — in-page fetch of property-detail-data for 5 sample properties; reports top-level keys and "permit" hit counts. Source: BCAD property search (permit-row check).
- `bexar-county-gis/swq_permits_probe.sh` — lists maps.bexar.org public services and profiles PW/SWQ_Permits (count, samples, city/status breakdown). Source: Bexar County Public Works stormwater-quality permits. Reconstructed from inline commands.
- `bexar-county-gis/swq_plat_count.py` — counts distinct SWQ permit plat IDs and the BxCoMAT (BCAD PropID) properties on those plats. Source: Bexar County SWQ permits + BxCoOpenGov address layer (plat-level join sizing).
- `sara-aacog/agol_permit_search.sh` — ArcGIS Online searches for permit/OSSF/septic/floodplain items in Bexar County, SARA and AACOG orgs. Source: SARA / AACOG / Bexar County AGOL. Reconstructed from inline commands.
