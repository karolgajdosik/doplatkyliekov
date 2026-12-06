"""Dočasná sonda: návštevnosť podľa sekcií za 30 dní (len súčty, po použití sa zmaže)."""
import os, sys, collections
from datetime import date, timedelta
sys.path.insert(0, "scripts")
import statistiky_tyzden as st

tok = (os.environ.get("CF_ANALYTICS_TOKEN") or os.environ.get("CF_API_TOKEN", "")).strip()
acc = os.environ["CF_ACCOUNT_ID"].strip()
Q = """query($a:String!,$f:AccountRumPageloadEventsAdaptiveGroupsFilter_InputObject){viewer{accounts(filter:{accountTag:$a}){
 p: rumPageloadEventsAdaptiveGroups(limit:5000, filter:$f, orderBy:[sum_visits_DESC]){ count sum{visits} dimensions{requestPath} }
 d: rumPageloadEventsAdaptiveGroups(limit:10, filter:$f){ count sum{visits} dimensions{deviceType} }
 r: rumPageloadEventsAdaptiveGroups(limit:15, filter:$f, orderBy:[sum_visits_DESC]){ sum{visits} dimensions{refererHost} }
}}}"""
do = date.today() - timedelta(days=1)
for days in (30, 7):
    od = do - timedelta(days=days - 1)
    for z in ({"bot": 0, "requestHost_in": st.HOSTY}, {"requestHost_in": st.HOSTY}):
        f = {"date_geq": od.isoformat(), "date_leq": do.isoformat(), **z}
        d = st.cf(tok, "POST", "/graphql", {"query": Q, "variables": {"a": acc, "f": f}})
        if not d.get("errors"):
            break
        print("chyba", d["errors"])
    a = d["data"]["viewer"]["accounts"][0]
    sec, views, top = collections.Counter(), collections.Counter(), []
    for x in a["p"]:
        p = x["dimensions"]["requestPath"] or "/"
        s = "/" if p == "/" else "/" + p.strip("/").split("/")[0] + "/"
        sec[s] += st.v(x); views[s] += int(x["count"] or 0)
        top.append((st.v(x), int(x["count"] or 0), p))
    print(f"=== {days} dní {od} – {do}: návštevy spolu {sum(sec.values())}, zobrazenia {sum(views.values())}")
    for s, n in sec.most_common(): print(f"SEK {n:6d} návštev {views[s]:6d} zobr  {s}")
    for n, c, p in sorted(top, reverse=True)[:40]: print(f"TOP {n:5d} {c:5d} {p}")
    for x in a["d"]: print("DEV", x["dimensions"]["deviceType"], st.v(x), x["count"])
    for x in a["r"]: print("REF", x["dimensions"]["refererHost"], st.v(x))
