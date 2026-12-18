"""Task 4: group reports into issues.

101 reports fit comfortably in one prompt, so the model sees them all at once and
proposes issues (title, type, member report ids, optional shipped fix). Code then
validates every id and puts anything the model skipped into an UNASSIGNED bucket
that is flagged for review. NOTE: if the report count grows past a few hundred,
batch by channel/week and merge.
"""
from .. import config, llm

SYSTEM = (config.PROMPTS / "t4_group.md").read_text(encoding="utf-8")


def group_reports(reports, fixes) -> list[dict]:
    lines = "\n".join(
        f"[{r.report_id}] ({r.channel}, {str(r.posted_at)[:10]}) {r.text}"
        for r in reports.itertuples())
    fx = "\n".join(f"- {f.fix_id}: {f.title} (shipped {str(f.shipped_at)[:10]})"
                   for f in fixes.itertuples()) or "(none)"
    result = llm.call_json(SYSTEM, f"Shipped fixes:\n{fx}\n\nReports:\n{lines}",
                           model=config.MODEL_T4, max_tokens=6000, tag="t4_group")

    known = {str(r) for r in reports["report_id"]}
    fix_ids = {str(f) for f in fixes["fix_id"]}
    issues, assigned = [], set()
    for it in result.get("issues", []):
        flags = []
        rids = []
        for r in it.get("report_ids", []):
            r = str(r)
            if r in known and r not in rids:
                rids.append(r)
            elif r not in known:
                flags.append(f"unknown_report_id:{r}")
        if not rids:
            continue
        itype = it.get("type")
        if itype not in config.ISSUE_TYPES:
            flags.append("bad_issue_type")
            itype = ""
        fid = it.get("fix_id")
        fid = str(fid) if fid not in (None, "", "null", "none") else None
        if fid is not None and fid not in fix_ids:
            flags.append("fix_id_not_in_table")
            fid = None
        assigned |= set(rids)
        issues.append({"title": (it.get("title") or "").strip(), "type": itype,
                       "report_ids": rids, "fix_id": fid,
                       "reason": it.get("reason", ""), "flags": flags})

    missing = [str(r) for r in reports["report_id"] if str(r) not in assigned]
    if missing:
        issues.append({"title": "UNASSIGNED", "type": "", "report_ids": missing,
                       "fix_id": None, "reason": "model did not assign these reports",
                       "flags": ["unassigned_reports"]})
    return issues
