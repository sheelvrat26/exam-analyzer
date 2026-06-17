import argparse
import json
import re
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from lib.llm_client import chat_json
from lib.excel_writer import new_workbook, add_table_sheet, add_text_block_sheet, add_heatmap
from openpyxl.styles import Font, Alignment, PatternFill
from openpyxl.utils import get_column_letter


SKILL_DIMENSIONS = ["Conceptual Knowledge", "Procedural Skill", "Reading Comprehension",
                    "Critical Thinking", "Practical/Lab Skill"]
COGNITIVE_LEVELS = ["Recall", "Understanding", "Application", "Analysis", "Evaluation", "Synthesis/Creation"]
COMPLEXITY_LEVELS = ["Low", "Medium", "High"]
ERROR_TYPES = ["Content Gap", "Misinterpretation of Instruction",
               "Technical/Vocabulary Error", "Structural/Logic Flow"]


def load_inputs(master_json, marks_csv):
    audit = json.loads(Path(master_json).read_text())
    df = pd.read_csv(marks_csv)
    by_qid = {q["q_id"]: q for q in audit["questions"]}
    student_cols = [c for c in df.columns if c not in ("Section", "Question", "Max Marks")]
    return audit, df, by_qid, student_cols


def option_pairs(q_ids):
    """Group q_ids that share a stem differing only by trailing ' a' / ' b'."""
    stems = {}
    for qid in q_ids:
        m = re.match(r"^(.*) ([ab])$", qid)
        if m:
            stems.setdefault(m.group(1), {})[m.group(2)] = qid
    return {stem: opts for stem, opts in stems.items() if len(opts) > 1}


def compute_student_stats(df, by_qid, student_col):
    rows = []
    for _, r in df.iterrows():
        qid = str(r["Question"])
        max_m = int(r["Max Marks"])
        raw = r[student_col]
        attempted = pd.notna(raw) and str(raw).strip() != ""
        score = float(raw) if attempted else 0.0
        cls = by_qid.get(qid, {})
        rows.append({
            "q_id": qid, "section": str(r["Section"]), "max_marks": max_m,
            "score": score, "attempted": attempted,
            "skill_dimension": cls.get("skill_dimension", "Unknown"),
            "cognitive_level": cls.get("cognitive_level", "Unknown"),
            "complexity_level": cls.get("complexity_level", "Unknown"),
            "predicted_error_type": cls.get("predicted_error_type", "Unknown"),
            "is_high_stakes": cls.get("is_high_stakes", False),
            "unit_or_theme": cls.get("unit_or_theme", ""),
        })

    attempted = [x for x in rows if x["attempted"]]
    total_score = sum(x["score"] for x in attempted)
    attempted_possible = sum(x["max_marks"] for x in attempted)
    score_pct = (total_score / attempted_possible * 100) if attempted_possible else 0.0

    def accuracy_by(key, allowed):
        out = {}
        for v in allowed:
            sub = [x for x in attempted if x[key] == v]
            scored = sum(x["score"] for x in sub)
            possible = sum(x["max_marks"] for x in sub)
            out[v] = {
                "scored": scored, "possible": possible, "n": len(sub),
                "accuracy_pct": (scored / possible * 100) if possible else None,
            }
        return out

    skill_acc = accuracy_by("skill_dimension", SKILL_DIMENSIONS)
    cog_acc = accuracy_by("cognitive_level", COGNITIVE_LEVELS)
    cpx_acc = accuracy_by("complexity_level", COMPLEXITY_LEVELS)

    err_losses = {}
    for et in ERROR_TYPES:
        sub = [x for x in attempted if x["predicted_error_type"] == et]
        err_losses[et] = {"loss": sum(x["max_marks"] - x["score"] for x in sub), "n": len(sub)}

    high_stakes = [x for x in rows if x["is_high_stakes"]]
    biggest_losses = sorted(
        [x for x in attempted if x["score"] < x["max_marks"]],
        key=lambda x: (x["max_marks"] - x["score"]), reverse=True
    )[:5]

    return {
        "rows": rows,
        "total_score": total_score,
        "attempted_possible": attempted_possible,
        "score_pct": score_pct,
        "skill_acc": skill_acc,
        "cog_acc": cog_acc,
        "cpx_acc": cpx_acc,
        "err_losses": err_losses,
        "high_stakes": high_stakes,
        "biggest_losses": biggest_losses,
    }


def fmt_acc_table(acc_dict, label):
    lines = [f"{label} | Scored | Possible | N Qs | Accuracy %"]
    lines.append("---|---|---|---|---")
    for k, v in acc_dict.items():
        acc = f"{v['accuracy_pct']:.1f}%" if v['accuracy_pct'] is not None else "n/a"
        lines.append(f"{k} | {v['scored']:.1f} | {v['possible']} | {v['n']} | {acc}")
    return "\n".join(lines)


def fmt_err_table(err_losses):
    lines = ["Predicted Error Type | Marks Lost | N Attempted Qs"]
    lines.append("---|---|---")
    for k, v in err_losses.items():
        lines.append(f"{k} | {v['loss']:.1f} | {v['n']}")
    return "\n".join(lines)


def fmt_high_stakes(high_stakes):
    lines = ["Q ID | Max | Score | %"]
    lines.append("---|---|---|---")
    for h in high_stakes:
        pct = (h["score"] / h["max_marks"] * 100) if h["max_marks"] else 0
        status = "IGNORED" if not h["attempted"] else f"{h['score']:.1f}"
        lines.append(f"{h['q_id']} | {h['max_marks']} | {status} | {pct:.0f}%")
    return "\n".join(lines) if high_stakes else "(none flagged as high-stakes)"


def fmt_losses(losses):
    lines = ["Q ID | Unit | Skill Dim | Lost"]
    lines.append("---|---|---|---")
    for x in losses:
        lines.append(f"{x['q_id']} | {x['unit_or_theme']} | {x['skill_dimension']} | "
                     f"{x['max_marks'] - x['score']:.1f}")
    return "\n".join(lines) if losses else "(no losses)"


def question_status(row):
    if not row["attempted"]:
        return "ignored"
    if row["score"] >= row["max_marks"]:
        return "correct"
    if row["score"] <= 0:
        return "wrong"
    return "partial"


def fmt_per_question(rows):
    lines = ["Q ID | Section | Unit | Skill | Cognitive | Complexity | Predicted Error | Score | Max | Status"]
    lines.append("---|---|---|---|---|---|---|---|---|---")
    for x in rows:
        score = f"{x['score']:.1f}" if x["attempted"] else "-"
        lines.append(f"{x['q_id']} | {x['section']} | {x['unit_or_theme']} | "
                     f"{x['skill_dimension']} | {x['cognitive_level']} | {x['complexity_level']} | "
                     f"{x['predicted_error_type']} | {score} | {x['max_marks']} | {question_status(x)}")
    return "\n".join(lines)


def fmt_optionality(rows, pairs):
    if not pairs:
        return "(no optional pairs)"
    lines = ["Stem | Selected | Score | Other Option | Attempted Other?"]
    lines.append("---|---|---|---|---")
    by_qid = {x["q_id"]: x for x in rows}
    for stem, opts in pairs.items():
        a_qid = opts.get("a")
        b_qid = opts.get("b")
        a_row = by_qid.get(a_qid) if a_qid else None
        b_row = by_qid.get(b_qid) if b_qid else None
        a_att = a_row and a_row["attempted"]
        b_att = b_row and b_row["attempted"]
        if a_att and not b_att:
            sel, sel_score, other = a_qid, a_row["score"], b_qid
        elif b_att and not a_att:
            sel, sel_score, other = b_qid, b_row["score"], a_qid
        elif a_att and b_att:
            sel = f"BOTH ({a_qid}+{b_qid})"
            sel_score = a_row["score"] + b_row["score"]
            other = "(both)"
        else:
            sel, sel_score, other = "NEITHER", 0, f"{a_qid}/{b_qid}"
        lines.append(f"{stem} | {sel} | {sel_score} | {other} | "
                     f"{'yes' if (a_att and b_att) else 'no'}")
    return "\n".join(lines)


def build_diagnostic_prompt(template, subject, student_name, stats, class_avg_pct,
                            rank, class_size, audit, pairs):
    return (template
        .replace("{subject}", subject)
        .replace("{class_avg_percent}", f"{class_avg_pct:.1f}")
        .replace("{student_name}", student_name)
        .replace("{total_score}", f"{stats['total_score']:.1f}")
        .replace("{total_possible_attempted}", str(stats["attempted_possible"]))
        .replace("{score_percent}", f"{stats['score_pct']:.1f}")
        .replace("{rank}", str(rank))
        .replace("{class_size}", str(class_size))
        .replace("{skill_dim_table}", fmt_acc_table(stats["skill_acc"], "Skill Dimension"))
        .replace("{cognitive_table}", fmt_acc_table(stats["cog_acc"], "Cognitive Level"))
        .replace("{complexity_table}", fmt_acc_table(stats["cpx_acc"], "Complexity"))
        .replace("{error_type_table}", fmt_err_table(stats["err_losses"]))
        .replace("{high_stakes_table}", fmt_high_stakes(stats["high_stakes"]))
        .replace("{biggest_losses_table}", fmt_losses(stats["biggest_losses"]))
        .replace("{optionality_table}", fmt_optionality(stats["rows"], pairs))
        .replace("{per_question_table}", fmt_per_question(stats["rows"]))
        .replace("{next_agent_instructions}", audit.get("next_agent_instructions", "")))


def stub_diagnostic(student_name, stats):
    weak_skill = min(
        ((k, v) for k, v in stats["skill_acc"].items() if v["n"] > 0),
        key=lambda kv: kv[1]["accuracy_pct"] or 100,
        default=("Conceptual Knowledge", None),
    )[0]
    second_skill = max(
        ((k, v) for k, v in stats["err_losses"].items() if v["n"] > 0),
        key=lambda kv: kv[1]["loss"],
        default=("Content Gap", None),
    )[0]

    qa = []
    for x in stats["rows"]:
        s = question_status(x)
        if s == "correct":
            went_well = f"[STUB] Solid grip on {x['skill_dimension'].lower()} — answer matched the marking key."
            went_wrong, fix = "", ""
        elif s == "ignored":
            went_well = ""
            went_wrong = "[STUB] Student skipped this question — may have judged the option harder."
            fix = "[STUB] Re-attempt this question untimed and compare with the alternative option."
        elif s == "wrong":
            went_well = ""
            went_wrong = (f"[STUB] Likely a {x['predicted_error_type'].lower()} issue in "
                          f"{x['skill_dimension'].lower()} — full marks lost.")
            fix = (f"[STUB] Re-derive the steps for this {x['unit_or_theme'] or 'topic'} "
                   f"question and verify each line against the formula sheet.")
        else:
            went_well = f"[STUB] Got partial credit — initial setup or recall steps were correct."
            went_wrong = (f"[STUB] Lost {x['max_marks'] - x['score']:.1f} mark(s); likely "
                          f"{x['predicted_error_type'].lower()} at a later step.")
            fix = ("[STUB] Practice 3-4 similar problems focusing on the step where marks were lost; "
                   "show all working.")
        qa.append({
            "q_id": x["q_id"], "status": s,
            "what_went_well": went_well, "what_went_wrong": went_wrong, "fix": fix,
        })

    return {
        "summary": f"[STUB] {student_name} scored {stats['score_pct']:.1f}% on attempted "
                   f"questions. Synthetic diagnostic — run without --stub for real analysis.",
        "skill_gaps": [
            {"gap_title": f"Weakness in {weak_skill}", "skill_dimension": weak_skill,
             "evidence": "[STUB] Lowest accuracy across attempted questions in this dimension.",
             "analysis": "[STUB] Likely a Skill gap pending real LLM analysis."},
            {"gap_title": f"Loss pattern: {second_skill}", "skill_dimension": "(see error type)",
             "evidence": "[STUB] Largest marks-lost bucket.",
             "analysis": "[STUB] Pattern suggests attention to instruction details."},
        ],
        "remediation": {
            "quick_win": "[STUB] Drill 10 questions in the weakest skill dimension this week.",
            "deep_growth": "[STUB] Maintain an error log; review weekly to spot recurring gaps.",
        },
        "optionality_notes": "[STUB] Optional-question choices look unremarkable.",
        "question_analysis": qa,
    }


def write_students_excel(students_data, master_audit, out_xlsx):
    wb = new_workbook()

    summary_headers = ["Student", "Total Score", "Attempted Possible", "Score %",
                       "Rank", "Top Gap 1", "Top Gap 2", "Quick Win", "Deep Growth"]
    summary_rows = []
    for d in students_data:
        gaps = d["diagnostic"].get("skill_gaps", [])
        g1 = gaps[0].get("gap_title", "") if len(gaps) >= 1 else ""
        g2 = gaps[1].get("gap_title", "") if len(gaps) >= 2 else ""
        rem = d["diagnostic"].get("remediation", {})
        summary_rows.append([
            d["name"], round(d["stats"]["total_score"], 1),
            d["stats"]["attempted_possible"], round(d["stats"]["score_pct"], 1),
            d["rank"], g1, g2,
            rem.get("quick_win", ""), rem.get("deep_growth", ""),
        ])
    add_table_sheet(wb, "Summary", summary_headers, summary_rows,
                    col_widths=[14, 12, 14, 10, 8, 28, 28, 50, 50])

    skill_headers = ["Student"] + SKILL_DIMENSIONS
    skill_rows = []
    for d in students_data:
        row = [d["name"]]
        for s in SKILL_DIMENSIONS:
            acc = d["stats"]["skill_acc"][s]["accuracy_pct"]
            row.append(round(acc, 1) if acc is not None else None)
        skill_rows.append(row)
    ws = add_table_sheet(wb, "Skill Heatmap", skill_headers, skill_rows,
                         col_widths=[14] + [20] * len(SKILL_DIMENSIONS))
    add_heatmap(ws, 2, 2, 1 + len(skill_rows), 1 + len(SKILL_DIMENSIONS))

    cog_headers = ["Student"] + COGNITIVE_LEVELS
    cog_rows = []
    for d in students_data:
        row = [d["name"]]
        for c in COGNITIVE_LEVELS:
            acc = d["stats"]["cog_acc"][c]["accuracy_pct"]
            row.append(round(acc, 1) if acc is not None else None)
        cog_rows.append(row)
    ws = add_table_sheet(wb, "Cognitive Heatmap", cog_headers, cog_rows,
                         col_widths=[14] + [16] * len(COGNITIVE_LEVELS))
    add_heatmap(ws, 2, 2, 1 + len(cog_rows), 1 + len(COGNITIVE_LEVELS))

    for d in students_data:
        diag = d["diagnostic"]
        gaps_text = ""
        for i, g in enumerate(diag.get("skill_gaps", []), 1):
            gaps_text += (f"Gap {i}: {g.get('gap_title','')}\n"
                          f"  Skill Dimension: {g.get('skill_dimension','')}\n"
                          f"  Evidence: {g.get('evidence','')}\n"
                          f"  Analysis: {g.get('analysis','')}\n\n")
        rem = diag.get("remediation", {})
        add_text_block_sheet(wb, d["name"], [
            ("Summary", diag.get("summary", "")),
            ("Score", f"{d['stats']['total_score']:.1f} / {d['stats']['attempted_possible']} "
                      f"= {d['stats']['score_pct']:.1f}% (rank {d['rank']})"),
            ("Skill Gaps", gaps_text.strip()),
            ("Quick Win", rem.get("quick_win", "")),
            ("Deep Growth", rem.get("deep_growth", "")),
            ("Optionality Notes", diag.get("optionality_notes", "")),
        ])
        qa_by_qid = {q.get("q_id"): q for q in diag.get("question_analysis", [])}
        qa_headers = ["Q ID", "Section", "Unit", "Skill Dim", "Cognitive",
                      "Marks", "Status", "What went well", "What went wrong", "Fix"]
        qa_rows = []
        for x in d["stats"]["rows"]:
            qa = qa_by_qid.get(x["q_id"], {})
            marks_cell = (f"{x['score']:.1f} / {x['max_marks']}"
                          if x["attempted"] else f"- / {x['max_marks']}")
            qa_rows.append([
                x["q_id"], x["section"], x["unit_or_theme"],
                x["skill_dimension"], x["cognitive_level"],
                marks_cell,
                qa.get("status", question_status(x)),
                qa.get("what_went_well", ""),
                qa.get("what_went_wrong", ""),
                qa.get("fix", ""),
            ])
        add_table_sheet(wb, f"{d['name']} — Q-by-Q", qa_headers, qa_rows,
                        col_widths=[12, 9, 22, 22, 16, 11, 11, 38, 38, 42])

    wb.save(out_xlsx)


def serialize_question_rows(stats, diag):
    qa_by_qid = {q.get("q_id"): q for q in diag.get("question_analysis", [])}
    out = []
    for x in stats["rows"]:
        qa = qa_by_qid.get(x["q_id"], {})
        out.append({
            "q_id": x["q_id"], "section": x["section"],
            "unit_or_theme": x["unit_or_theme"],
            "skill_dimension": x["skill_dimension"],
            "cognitive_level": x["cognitive_level"],
            "complexity_level": x["complexity_level"],
            "predicted_error_type": x["predicted_error_type"],
            "is_high_stakes": x["is_high_stakes"],
            "attempted": x["attempted"],
            "score": x["score"],
            "max_marks": x["max_marks"],
            "status": qa.get("status", question_status(x)),
            "what_went_well": qa.get("what_went_well", ""),
            "what_went_wrong": qa.get("what_went_wrong", ""),
            "fix": qa.get("fix", ""),
        })
    return out


def main():
    ap = argparse.ArgumentParser(description="Step 2: marks + master -> per-student diagnostics")
    ap.add_argument("--master", default=None, help="master_classification.json (default: outputs/...)")
    ap.add_argument("--marks-csv", required=True)
    ap.add_argument("--subject", required=True)
    ap.add_argument("--stub", action="store_true")
    ap.add_argument("--out-dir", default=str(ROOT / "outputs"))
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    master_json = args.master or (out_dir / "master_classification.json")
    out_xlsx = out_dir / "student_diagnostics.xlsx"
    out_json = out_dir / "student_diagnostics.json"

    print(f"Step 2: per-student diagnostics from {master_json}")
    audit, df, by_qid, student_cols = load_inputs(master_json, args.marks_csv)
    print(f"  {len(student_cols)} students, {len(df)} questions")

    q_ids_all = [str(r["Question"]) for _, r in df.iterrows()]
    pairs = option_pairs(q_ids_all)
    print(f"  Detected {len(pairs)} optional-question pairs")

    template = (ROOT / "prompts" / "step2_student_diagnostic.txt").read_text()

    per_student_stats = []
    for sc in student_cols:
        per_student_stats.append({"name": sc, "stats": compute_student_stats(df, by_qid, sc)})

    ranked = sorted(per_student_stats, key=lambda x: x["stats"]["total_score"], reverse=True)
    rank_map = {x["name"]: i + 1 for i, x in enumerate(ranked)}
    class_avg_pct = sum(x["stats"]["score_pct"] for x in per_student_stats) / len(per_student_stats)
    print(f"  Class avg: {class_avg_pct:.1f}% | Top: {ranked[0]['name']} "
          f"({ranked[0]['stats']['score_pct']:.1f}%)")

    students_data = []
    for s in per_student_stats:
        name = s["name"]
        stats = s["stats"]
        rank = rank_map[name]
        if args.stub:
            diag = stub_diagnostic(name, stats)
        else:
            prompt = build_diagnostic_prompt(
                template, args.subject, name, stats, class_avg_pct,
                rank, len(student_cols), audit, pairs,
            )
            print(f"  [LLM] {name} (rank {rank}, {stats['score_pct']:.1f}%)...")
            try:
                diag = chat_json([{"role": "user", "content": prompt}], max_tokens=6000)
            except Exception as e:
                print(f"    LLM error for {name}: {e}; falling back to stub")
                diag = stub_diagnostic(name, stats)
            time.sleep(0.5)
        students_data.append({"name": name, "stats": stats, "rank": rank, "diagnostic": diag})

    write_students_excel(students_data, audit, out_xlsx)
    serializable = [
        {"name": d["name"], "rank": d["rank"], "score_pct": d["stats"]["score_pct"],
         "total_score": d["stats"]["total_score"],
         "attempted_possible": d["stats"]["attempted_possible"],
         "diagnostic": d["diagnostic"],
         "questions": serialize_question_rows(d["stats"], d["diagnostic"])}
        for d in students_data
    ]
    out_json.write_text(json.dumps({"class_avg_pct": class_avg_pct, "students": serializable}, indent=2))
    print(f"  Wrote {out_xlsx}")
    print(f"  Wrote {out_json}")


if __name__ == "__main__":
    main()
