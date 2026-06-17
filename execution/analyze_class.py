import argparse
import json
import sys
from pathlib import Path
from collections import Counter, defaultdict

import pandas as pd

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from lib.llm_client import chat_json
from lib.excel_writer import new_workbook, add_table_sheet, add_text_block_sheet, add_heatmap


SKILL_DIMENSIONS = ["Conceptual Knowledge", "Procedural Skill", "Reading Comprehension",
                    "Critical Thinking", "Practical/Lab Skill"]
COGNITIVE_LEVELS = ["Recall", "Understanding", "Application", "Analysis", "Evaluation", "Synthesis/Creation"]
COMPLEXITY_LEVELS = ["Low", "Medium", "High"]


def compute_class_aggregates(audit, df):
    by_qid = {q["q_id"]: q for q in audit["questions"]}
    student_cols = [c for c in df.columns if c not in ("Section", "Question", "Max Marks")]

    skill_agg = {s: {"scored": 0.0, "possible": 0} for s in SKILL_DIMENSIONS}
    cog_agg = {c: {"scored": 0.0, "possible": 0} for c in COGNITIVE_LEVELS}
    cpx_agg = {c: {"scored": 0.0, "possible": 0} for c in COMPLEXITY_LEVELS}
    section_agg = defaultdict(lambda: {"scored": 0.0, "possible": 0})
    per_q_stats = {}
    optionality_counts = defaultdict(lambda: defaultdict(int))

    for _, r in df.iterrows():
        qid = str(r["Question"])
        section = str(r["Section"])
        max_m = int(r["Max Marks"])
        cls = by_qid.get(qid, {})
        attempted = 0
        scored = 0.0
        for sc in student_cols:
            v = r[sc]
            if pd.notna(v) and str(v).strip() != "":
                attempted += 1
                scored += float(v)
        possible = attempted * max_m
        per_q_stats[qid] = {
            "section": section, "max_marks": max_m, "attempted": attempted,
            "scored": scored, "possible": possible,
            "accuracy_pct": (scored / possible * 100) if possible else None,
            "skill_dimension": cls.get("skill_dimension", "Unknown"),
            "cognitive_level": cls.get("cognitive_level", "Unknown"),
            "complexity_level": cls.get("complexity_level", "Unknown"),
            "unit_or_theme": cls.get("unit_or_theme", ""),
            "is_high_stakes": cls.get("is_high_stakes", False),
        }
        sk = cls.get("skill_dimension")
        if sk in skill_agg:
            skill_agg[sk]["scored"] += scored
            skill_agg[sk]["possible"] += possible
        co = cls.get("cognitive_level")
        if co in cog_agg:
            cog_agg[co]["scored"] += scored
            cog_agg[co]["possible"] += possible
        cp = cls.get("complexity_level")
        if cp in cpx_agg:
            cpx_agg[cp]["scored"] += scored
            cpx_agg[cp]["possible"] += possible
        section_agg[section]["scored"] += scored
        section_agg[section]["possible"] += possible

    import re
    pairs = defaultdict(dict)
    for qid in per_q_stats:
        m = re.match(r"^(.*) ([ab])$", qid)
        if m:
            pairs[m.group(1)][m.group(2)] = qid

    def pct(agg):
        out = {}
        for k, v in agg.items():
            out[k] = {**v, "accuracy_pct": (v["scored"] / v["possible"] * 100) if v["possible"] else None}
        return out

    return {
        "student_cols": student_cols,
        "skill_agg": pct(skill_agg),
        "cog_agg": pct(cog_agg),
        "cpx_agg": pct(cpx_agg),
        "section_agg": pct(dict(section_agg)),
        "per_q_stats": per_q_stats,
        "optionality_pairs": {k: dict(v) for k, v in pairs.items()},
    }


def per_student_totals(df):
    student_cols = [c for c in df.columns if c not in ("Section", "Question", "Max Marks")]
    totals = {}
    for sc in student_cols:
        score = 0.0
        possible = 0
        for _, r in df.iterrows():
            v = r[sc]
            if pd.notna(v) and str(v).strip() != "":
                score += float(v)
                possible += int(r["Max Marks"])
        totals[sc] = {"score": score, "possible": possible,
                      "pct": (score / possible * 100) if possible else 0.0}
    return totals


def fmt_agg_table(agg, label):
    lines = [f"{label} | Scored | Possible | Class Accuracy %"]
    lines.append("---|---|---|---")
    for k, v in agg.items():
        acc = f"{v['accuracy_pct']:.1f}%" if v.get("accuracy_pct") is not None else "n/a"
        lines.append(f"{k} | {v['scored']:.1f} | {v['possible']} | {acc}")
    return "\n".join(lines)


def fmt_lowest_qs(per_q_stats, n=10):
    items = [(qid, s) for qid, s in per_q_stats.items() if s["accuracy_pct"] is not None]
    items.sort(key=lambda x: x[1]["accuracy_pct"])
    lines = ["Q ID | Section | Unit | Skill Dim | Attempted | Accuracy %"]
    lines.append("---|---|---|---|---|---")
    for qid, s in items[:n]:
        lines.append(f"{qid} | {s['section']} | {s['unit_or_theme']} | {s['skill_dimension']} | "
                     f"{s['attempted']} | {s['accuracy_pct']:.1f}%")
    return "\n".join(lines)


def fmt_high_stakes_class(per_q_stats):
    items = [(qid, s) for qid, s in per_q_stats.items() if s["is_high_stakes"]]
    if not items:
        return "(none flagged)"
    lines = ["Q ID | Section | Unit | Max | Attempted | Class Accuracy %"]
    lines.append("---|---|---|---|---|---")
    for qid, s in items:
        acc = f"{s['accuracy_pct']:.1f}%" if s["accuracy_pct"] is not None else "n/a"
        lines.append(f"{qid} | {s['section']} | {s['unit_or_theme']} | {s['max_marks']} | "
                     f"{s['attempted']} | {acc}")
    return "\n".join(lines)


def fmt_optionality(pairs, per_q):
    if not pairs:
        return "(no optional pairs)"
    lines = ["Stem | Option A picks | A Acc % | Option B picks | B Acc %"]
    lines.append("---|---|---|---|---")
    for stem, opts in pairs.items():
        a = per_q.get(opts.get("a"), {}) if opts.get("a") else {}
        b = per_q.get(opts.get("b"), {}) if opts.get("b") else {}
        a_pct = f"{a.get('accuracy_pct'):.1f}%" if a.get("accuracy_pct") is not None else "n/a"
        b_pct = f"{b.get('accuracy_pct'):.1f}%" if b.get("accuracy_pct") is not None else "n/a"
        lines.append(f"{stem} | {a.get('attempted', 0)} | {a_pct} | {b.get('attempted', 0)} | {b_pct}")
    return "\n".join(lines)


def fmt_student_gaps_summary(diagnostics_json):
    counter = Counter()
    for s in diagnostics_json["students"]:
        for g in s.get("diagnostic", {}).get("skill_gaps", []):
            sd = g.get("skill_dimension", "Unknown")
            counter[sd] += 1
    lines = ["Skill Dimension | # Students flagged"]
    lines.append("---|---")
    for sd, n in counter.most_common():
        lines.append(f"{sd} | {n}")
    return "\n".join(lines) if counter else "(no gaps reported)"


def stub_class_report(agg):
    weakest_skill = min(
        ((k, v) for k, v in agg["skill_agg"].items() if v["possible"] > 0),
        key=lambda kv: kv[1]["accuracy_pct"] or 100,
        default=("Conceptual Knowledge", None),
    )[0]
    items = [(qid, s) for qid, s in agg["per_q_stats"].items() if s["accuracy_pct"] is not None]
    items.sort(key=lambda x: x[1]["accuracy_pct"])
    weak_qs = items[:3]
    return {
        "class_snapshot": f"[STUB] Class shows weakest performance in {weakest_skill}. "
                          "Synthetic report — run without --stub for real analysis.",
        "weak_topic_ranking": [
            {"rank": i + 1, "topic_or_unit": s["unit_or_theme"] or s["section"],
             "evidence": f"Q{qid}: {s['accuracy_pct']:.1f}% class accuracy",
             "suggested_reteach": f"[STUB] Reteach {s['skill_dimension']} fundamentals"}
            for i, (qid, s) in enumerate(weak_qs)
        ],
        "teacher_action_plan": {
            "next_2_weeks": [
                f"[STUB] Focused practice in {weakest_skill}",
                "[STUB] Diagnostic re-test on bottom-3 topics",
                "[STUB] Peer-teaching pairs (top + bottom quartile)",
            ],
            "long_term": [
                "[STUB] Weekly low-stakes quizzes on weakest skill dim",
                "[STUB] Error-log culture in class",
            ],
        },
        "differentiation_notes": "[STUB] Top quartile needs stretch problems; bottom quartile needs scaffolded drills.",
        "optionality_insight": "[STUB] Optionality choices look mixed; nudge weaker students toward simpler options.",
    }


def write_class_excel(report, agg, totals, out_xlsx):
    wb = new_workbook()

    snapshot_rows = []
    for label, d in [("By Section", agg["section_agg"]),
                     ("By Skill Dimension", agg["skill_agg"]),
                     ("By Cognitive Level", agg["cog_agg"]),
                     ("By Complexity", agg["cpx_agg"])]:
        for k, v in d.items():
            acc = round(v["accuracy_pct"], 1) if v.get("accuracy_pct") is not None else None
            snapshot_rows.append([label, k, round(v["scored"], 1), v["possible"], acc])
    add_table_sheet(wb, "Class Snapshot",
                    ["Dimension", "Bucket", "Total Scored", "Total Possible", "Accuracy %"],
                    snapshot_rows, col_widths=[20, 28, 14, 16, 14])

    weak_rows = []
    for i, w in enumerate(report.get("weak_topic_ranking", []), 1):
        weak_rows.append([w.get("rank", i), w.get("topic_or_unit", ""),
                          w.get("evidence", ""), w.get("suggested_reteach", "")])
    add_table_sheet(wb, "Weak Topic Ranking",
                    ["Rank", "Topic/Unit", "Evidence", "Suggested Reteach"],
                    weak_rows, col_widths=[6, 28, 40, 50])

    plan = report.get("teacher_action_plan", {})
    plan_blocks = [("Class Snapshot (Narrative)", report.get("class_snapshot", ""))]
    plan_blocks.append(("Next 2 Weeks", "\n".join(f"• {x}" for x in plan.get("next_2_weeks", []))))
    plan_blocks.append(("Long Term", "\n".join(f"• {x}" for x in plan.get("long_term", []))))
    plan_blocks.append(("Differentiation Notes", report.get("differentiation_notes", "")))
    plan_blocks.append(("Optionality Insight", report.get("optionality_insight", "")))
    add_text_block_sheet(wb, "Teacher Action Plan", plan_blocks)

    q_rows = []
    for qid, s in sorted(agg["per_q_stats"].items(),
                         key=lambda kv: kv[1]["accuracy_pct"] if kv[1]["accuracy_pct"] is not None else 999):
        q_rows.append([
            s["section"], qid, s["max_marks"], s["attempted"], round(s["scored"], 1),
            round(s["accuracy_pct"], 1) if s["accuracy_pct"] is not None else None,
            s["unit_or_theme"], s["skill_dimension"], s["cognitive_level"], s["complexity_level"],
            "YES" if s["is_high_stakes"] else "",
        ])
    ws = add_table_sheet(wb, "Per-Question Stats",
                         ["Section", "Q ID", "Max", "Attempted", "Scored", "Class Acc %",
                          "Unit", "Skill Dim", "Cognitive", "Complexity", "High-Stakes"],
                         q_rows, col_widths=[9, 14, 7, 11, 10, 13, 22, 22, 16, 12, 12])
    add_heatmap(ws, 2, 6, 1 + len(q_rows), 6)

    student_rows = []
    for name, t in sorted(totals.items(), key=lambda kv: kv[1]["pct"], reverse=True):
        student_rows.append([name, round(t["score"], 1), t["possible"], round(t["pct"], 1)])
    ws = add_table_sheet(wb, "Student Totals",
                         ["Student", "Score", "Possible", "Percent"],
                         student_rows, col_widths=[16, 10, 12, 12])
    add_heatmap(ws, 2, 4, 1 + len(student_rows), 4)

    wb.save(out_xlsx)


def build_class_prompt(template, subject, agg, totals, student_gaps_summary):
    pcts = [t["pct"] for t in totals.values()]
    class_avg = sum(pcts) / len(pcts) if pcts else 0
    top = max(pcts) if pcts else 0
    bot = min(pcts) if pcts else 0
    return (template
        .replace("{subject}", subject)
        .replace("{class_size}", str(len(totals)))
        .replace("{class_avg_percent}", f"{class_avg:.1f}")
        .replace("{top_score}", f"{top:.1f}%")
        .replace("{bottom_score}", f"{bot:.1f}%")
        .replace("{class_skill_table}", fmt_agg_table(agg["skill_agg"], "Skill Dimension"))
        .replace("{class_cognitive_table}", fmt_agg_table(agg["cog_agg"], "Cognitive Level"))
        .replace("{class_complexity_table}", fmt_agg_table(agg["cpx_agg"], "Complexity"))
        .replace("{class_section_table}", fmt_agg_table(agg["section_agg"], "Section"))
        .replace("{lowest_questions_table}", fmt_lowest_qs(agg["per_q_stats"]))
        .replace("{high_stakes_class_table}", fmt_high_stakes_class(agg["per_q_stats"]))
        .replace("{optionality_patterns_table}", fmt_optionality(agg["optionality_pairs"], agg["per_q_stats"]))
        .replace("{student_gaps_summary}", student_gaps_summary))


def main():
    ap = argparse.ArgumentParser(description="Step 3: aggregate -> teacher focus report")
    ap.add_argument("--master", default=None)
    ap.add_argument("--marks-csv", required=True)
    ap.add_argument("--diagnostics", default=None,
                    help="student_diagnostics.json (default: outputs/...)")
    ap.add_argument("--subject", required=True)
    ap.add_argument("--stub", action="store_true")
    ap.add_argument("--out-dir", default=str(ROOT / "outputs"))
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    master_json = args.master or (out_dir / "master_classification.json")
    diag_json = args.diagnostics or (out_dir / "student_diagnostics.json")
    out_xlsx = out_dir / "teacher_focus.xlsx"
    out_json = out_dir / "teacher_focus.json"

    print(f"Step 3: class-level patterns from {master_json}")
    audit = json.loads(Path(master_json).read_text())
    df = pd.read_csv(args.marks_csv)
    diag = json.loads(Path(diag_json).read_text()) if Path(diag_json).exists() else {"students": []}

    agg = compute_class_aggregates(audit, df)
    totals = per_student_totals(df)

    if args.stub:
        print("  Mode: STUB (no LLM call)")
        report = stub_class_report(agg)
    else:
        template = (ROOT / "prompts" / "step3_class_patterns.txt").read_text()
        gaps_summary = fmt_student_gaps_summary(diag)
        prompt = build_class_prompt(template, args.subject, agg, totals, gaps_summary)
        print(f"  [LLM] generating teacher action plan...")
        report = chat_json([{"role": "user", "content": prompt}], max_tokens=3000)

    write_class_excel(report, agg, totals, out_xlsx)
    out_json.write_text(json.dumps(report, indent=2))
    print(f"  Wrote {out_xlsx}")
    print(f"  Wrote {out_json}")


if __name__ == "__main__":
    main()
