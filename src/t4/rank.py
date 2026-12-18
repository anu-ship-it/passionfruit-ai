"""Task 4: every number comes from here, never from the model.

- report_count: distinct reports in the issue
- clients_affected / mrr_affected: DISTINCT clients mentioned across the issue's reports
  (a client with five reports counts once)
- possible_regression: any report posted after the matched fix's shipped_at
- ranking: mrr_affected desc, then report_count desc
"""
import pandas as pd


def build(issues, reports, cmap, clients, fixes):
    """cmap: {report_id(str): (client_ids, flags)}. Returns (reports_out, issues_out, debug)."""
    mrr = {c: float(m) for c, m in zip(clients["client_id"], clients["mrr_usd"])}
    posted = dict(zip(reports["report_id"].astype(str),
                      pd.to_datetime(reports["posted_at"], utc=True)))
    shipped = dict(zip(fixes["fix_id"].astype(str),
                       pd.to_datetime(fixes["shipped_at"], utc=True)))

    real, unassigned = [], []
    for it in issues:
        (unassigned if it["title"] == "UNASSIGNED" else real).append(it)

    rows = []
    for it in real:
        rids = it["report_ids"]
        cl = set()
        for r in rids:
            cl |= set(cmap[r][0])
        fid = it["fix_id"]
        late = [r for r in rids if fid in shipped and posted[r] > shipped[fid]]
        rows.append({
            "issue_title": it["title"], "issue_type": it["type"],
            "report_count": len(rids), "clients_affected": len(cl),
            "mrr_affected": round(sum(mrr[c] for c in cl), 2),
            "fix_id": fid or "", "possible_regression": bool(late),
            "_report_ids": rids, "_late_reports": late,
            "_flags": it["flags"], "_reason": it["reason"],
            "_clients": sorted(str(c) for c in cl),
        })
    rows.sort(key=lambda r: (-r["mrr_affected"], -r["report_count"], r["issue_title"]))
    for n, r in enumerate(rows, 1):
        r["issue_id"] = f"ISS-{n:02d}"

    rep_rows = []
    for r in rows:
        for rid in r["_report_ids"]:
            rep_rows.append({"report_id": rid, "issue_id": r["issue_id"],
                             "issue_title": r["issue_title"], "issue_type": r["issue_type"]})
    for it in unassigned:
        for rid in it["report_ids"]:
            rep_rows.append({"report_id": rid, "issue_id": "UNASSIGNED",
                             "issue_title": "UNASSIGNED (needs review)", "issue_type": ""})

    issue_cols = ["issue_id", "issue_title", "issue_type", "report_count",
                  "clients_affected", "mrr_affected", "fix_id", "possible_regression"]
    issues_out = pd.DataFrame(rows)[issue_cols] if rows else pd.DataFrame(columns=issue_cols)
    reports_out = pd.DataFrame(rep_rows, columns=["report_id", "issue_id", "issue_title", "issue_type"])
    debug = pd.DataFrame([{
        "issue_id": r["issue_id"], "issue_title": r["issue_title"],
        "clients": ";".join(r["_clients"]), "late_reports": ";".join(r["_late_reports"]),
        "flags": ";".join(r["_flags"]), "reason": r["_reason"],
    } for r in rows])
    return reports_out, issues_out, debug
