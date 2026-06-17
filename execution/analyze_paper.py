import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from lib.llm_client import chat_json, build_vision_message, build_pdf_message
from lib.pdf_to_images import pdf_to_b64_pngs, pdf_page_count
from lib.excel_writer import new_workbook, add_table_sheet, add_text_block_sheet


COGNITIVE_LEVELS = ["Recall", "Understanding", "Application", "Analysis", "Evaluation", "Synthesis/Creation"]
SKILL_DIMENSIONS = ["Conceptual Knowledge", "Procedural Skill", "Reading Comprehension", "Critical Thinking", "Practical/Lab Skill"]
COMPLEXITY_LEVELS = ["Low", "Medium", "High"]
ERROR_TYPES = ["Content Gap", "Misinterpretation of Instruction", "Technical/Vocabulary Error", "Structural/Logic Flow"]


def load_prompt(subject, q_ids):
    template = (ROOT / "prompts" / "step1_paper_audit.txt").read_text()
    q_id_list = "\n".join(f"- {qid}" for qid in q_ids)
    return template.replace("{subject}", subject).replace("{q_id_list}", q_id_list)


def read_csv_qids(marks_csv):
    import pandas as pd
    df = pd.read_csv(marks_csv)
    return [(str(r["Section"]), str(r["Question"]), int(r["Max Marks"])) for _, r in df.iterrows()]


def stub_response(marks_csv):
    import pandas as pd
    df = pd.read_csv(marks_csv)
    questions = []
    for _, row in df.iterrows():
        section = row["Section"]
        q_id = str(row["Question"])
        max_marks = int(row["Max Marks"])
        cog = COGNITIVE_LEVELS[hash(q_id) % len(COGNITIVE_LEVELS)]
        skill = SKILL_DIMENSIONS[hash(q_id + "s") % len(SKILL_DIMENSIONS)]
        complexity = "Low" if max_marks <= 1 else ("Medium" if max_marks <= 3 else "High")
        err = ERROR_TYPES[hash(q_id + "e") % len(ERROR_TYPES)]
        questions.append({
            "section": section,
            "q_id": q_id,
            "max_marks": max_marks,
            "unit_or_theme": f"Stub-Unit-{section}",
            "ideal_response_path": f"[STUB] Key steps for Q{q_id}",
            "cognitive_level": cog,
            "skill_dimension": skill,
            "complexity_level": complexity,
            "predicted_error_type": err,
            "is_high_stakes": max_marks >= 5,
            "high_stakes_reason": "High marks weight" if max_marks >= 5 else "",
        })
    return {
        "executive_summary": "[STUB] Synthetic audit generated without LLM call. Use --no-stub for a real audit.",
        "questions": questions,
        "next_agent_instructions": "[STUB] Award partial credit. Track structural errors in proofs. Treat case studies holistically.",
    }


def call_llm(pdf_path, subject, mode, q_ids):
    prompt = load_prompt(subject, q_ids)
    if mode == "pdf-native":
        msg = build_pdf_message(prompt, pdf_path)
    else:
        page_imgs = pdf_to_b64_pngs(pdf_path, dpi=150)
        print(f"  Rendered {len(page_imgs)} PDF pages to images")
        msg = build_vision_message(prompt, page_imgs)
    return chat_json([msg], max_tokens=12000)


def write_excel(audit, out_xlsx):
    wb = new_workbook()
    headers = ["Section", "Q ID", "Max Marks", "Unit/Theme", "Cognitive Level",
               "Skill Dimension", "Complexity", "Predicted Error Type",
               "High-Stakes", "High-Stakes Reason", "Ideal Response Path"]
    rows = []
    for q in audit["questions"]:
        rows.append([
            q.get("section", ""),
            q.get("q_id", ""),
            q.get("max_marks", ""),
            q.get("unit_or_theme", ""),
            q.get("cognitive_level", ""),
            q.get("skill_dimension", ""),
            q.get("complexity_level", ""),
            q.get("predicted_error_type", ""),
            "YES" if q.get("is_high_stakes") else "",
            q.get("high_stakes_reason", ""),
            q.get("ideal_response_path", ""),
        ])
    add_table_sheet(wb, "Master Classification", headers, rows,
                    col_widths=[10, 14, 10, 22, 18, 22, 12, 24, 12, 28, 55])

    add_text_block_sheet(wb, "Executive Summary", [
        ("Executive Summary", audit.get("executive_summary", "")),
        ("Instructions for Student Evaluator", audit.get("next_agent_instructions", "")),
    ])
    wb.save(out_xlsx)


def write_audit_md(audit, out_md):
    lines = ["# Paper Audit Report", "", "## Executive Summary", "",
             audit.get("executive_summary", ""), "",
             "## Master Classification Table", ""]
    lines.append("| Section | Q ID | Marks | Unit | Cognitive | Skill | Complexity | Error Type | High-Stakes |")
    lines.append("|---|---|---|---|---|---|---|---|---|")
    for q in audit["questions"]:
        hs = "YES" if q.get("is_high_stakes") else ""
        lines.append(f"| {q.get('section','')} | {q.get('q_id','')} | {q.get('max_marks','')} | "
                     f"{q.get('unit_or_theme','')} | {q.get('cognitive_level','')} | "
                     f"{q.get('skill_dimension','')} | {q.get('complexity_level','')} | "
                     f"{q.get('predicted_error_type','')} | {hs} |")
    lines += ["", "## Ideal Response Paths", ""]
    for q in audit["questions"]:
        lines.append(f"**Q{q.get('q_id','')}** — {q.get('ideal_response_path','')}")
        lines.append("")
    lines += ["## Instructions for Student Data Evaluator", "",
              audit.get("next_agent_instructions", "")]
    Path(out_md).write_text("\n".join(lines))


def main():
    ap = argparse.ArgumentParser(description="Step 1: PDF -> Master Classification Table")
    ap.add_argument("pdf", help="Path to question paper PDF")
    ap.add_argument("--subject", required=True, help="e.g. 'CBSE Class X Maths Basic'")
    ap.add_argument("--marks-csv", required=True, help="Marks CSV (provides the canonical q_id list)")
    ap.add_argument("--mode", choices=["vision", "pdf-native"], default="vision",
                    help="vision = render pages to PNGs; pdf-native = send raw PDF base64")
    ap.add_argument("--stub", action="store_true", help="Skip LLM, generate synthetic audit")
    ap.add_argument("--out-dir", default=str(ROOT / "outputs"))
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_xlsx = out_dir / "master_classification.xlsx"
    out_md = out_dir / "paper_audit_report.md"
    out_json = out_dir / "master_classification.json"

    print(f"Step 1: analyzing paper '{args.pdf}' for subject '{args.subject}'")
    q_id_triples = read_csv_qids(args.marks_csv)
    q_ids = [qid for _, qid, _ in q_id_triples]
    print(f"  Loaded {len(q_ids)} question IDs from marks CSV")

    if args.stub:
        print("  Mode: STUB (no LLM call)")
        audit = stub_response(args.marks_csv)
    else:
        print(f"  Mode: {args.mode}")
        print(f"  PDF pages: {pdf_page_count(args.pdf)}")
        audit = call_llm(args.pdf, args.subject, args.mode, q_ids)

    out_json.write_text(json.dumps(audit, indent=2))
    write_excel(audit, out_xlsx)
    write_audit_md(audit, out_md)
    print(f"  Wrote {out_xlsx}")
    print(f"  Wrote {out_md}")
    print(f"  Wrote {out_json}")
    print(f"  {len(audit['questions'])} questions classified")


if __name__ == "__main__":
    main()
