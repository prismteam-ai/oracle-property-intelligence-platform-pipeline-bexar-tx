# SA ROW permits -> issued, non-utility, driveway/sidewalk/service-connection work.
import sys, re, pandas as pd
src, out = sys.argv[1:3]
a = pd.read_csv(src, dtype=str).fillna("")
a = a[a.STATUS.isin(["Issued", "Issued with LOR", "Issued with LOV", "Closed"])].drop_duplicates("RECORD_ID")
UTIL = r"SAN ANTONIO WATER|\bSAWS\b|CPS ENERGY|\bCPS\b|AT&T|\bATT\b|GOOGLE FIBER|GFIBER|CHARTER|SPECTRUM|VERIZON|CROWN CASTLE|ZAYO|MCI METRO|EXTENET|UNITE PRIVATE|DALKIA|T-MOBILE|LUMEN|CENTURYLINK|LEVEL 3|GRANDE COMM|ASTOUND|COMCAST|TIME WARNER|COSA STREETS|COSA -|CITY OF SAN ANTONIO|TXDOT|VIA METRO|SPRINT|MOBILITIE|FIBERLIGHT|LOGIX|CROWN|SUMMIT IG|WINDSTREAM|FRONTIER|EVERSTREAM|CONTOUR|TEXTEL|FIBER\b|\bOH\b - |PRONTO SANDBLASTING"
KEEP = r"DRIVE ?WAY|DRIVE APPROACH|APPROACH|APRON|SIDEWALK|SIDE WALK|CURB CUT|CURB AND GUTTER|CURB & GUTTER|SERVICE CONNECTION|SERVICE LINE|WATER SERVICE|SEWER SERVICE|SEWER LATERAL|LATERAL|WATER TAP|SEWER TAP|\bTAP\b|WATER METER|METER BOX|ADA RAMP|CURB RAMP"
DROP = r"STREET CUT|MAIN LEAK|MAIN BREAK|GAS LEAK|POLE|AERIAL|FIBER|CONDUIT|BORE|MICROSURFAC|MILL AND OVERLAY|OVERLAY|STRIPING|STREETLIGHT|STREET LIGHT"
who = (a.BUSINESS_NAME + " | " + a.APPLICANT + " | " + a.APPLICATION_NAME + " | " + a.EMAIL).str.upper()
txt = (a.APPLICATION_NAME + " | " + a.DESCRIPTION_OF_WORK).str.upper()
a["utility"] = who.str.contains(UTIL) | a.EMAIL.str.upper().str.contains(r"SAWS\.ORG|CPSENERGY|ATT\.COM|GOOGLE\.COM|CHARTER|VERIZON|SANANTONIO\.GOV")
a["keep_kw"] = txt.str.contains(KEEP)
a["drop_kw"] = txt.str.contains(DROP) & ~txt.str.contains(r"DRIVE ?WAY|SIDEWALK|APPROACH")
k = a[a.keep_kw & ~a.drop_kw & ~txt.str.contains(r"STREET CUT|MAIN LEAK|MAIN BREAK|IN THE STREET|POLE|FIBER|CONDUIT")].copy()
k["work"] = k.apply(lambda r: next((w for w, p in [("driveway", r"DRIVE ?WAY|APPROACH|APRON|CURB CUT"), ("sidewalk", r"SIDE ?WALK|RAMP|CURB"), ("service_connection", r".")] if re.search(p, (r.APPLICATION_NAME + " " + r.DESCRIPTION_OF_WORK).upper())), ""), axis=1)
k.to_csv(out, index=False)
print("issued", len(a), "non-utility", int((~a.utility).sum()), "kept", len(k), k.work.value_counts().to_dict())
print(k.BUSINESS_NAME.value_counts().head(15).to_dict())
