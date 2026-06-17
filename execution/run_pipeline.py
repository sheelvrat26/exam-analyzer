import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
PY = sys.executable


def run(script, args):
    cmd = [PY, str(ROOT / "execution" / script)] + args
    print(f"\n>>> {' '.join(cmd)}\n")
    res = subprocess.run(cmd)
    if res.returncode != 0:
        sys.exit(res.returncode)


def main():
    ap = argparse.ArgumentParser(description="Run the full paper-analysis pipeline")
    ap.add_argument("pdf", help="Question paper PDF")
    ap.add_argument("--marks-csv", required=True)
    ap.add_argument("--subject", required=True)
    ap.add_argument("--mode", choices=["vision", "pdf-native"], default="vision")
    ap.add_argument("--stub", action="store_true")
    ap.add_argument("--out-dir", default=str(ROOT / "outputs"))
    ap.add_argument("--skip-step1", action="store_true",
                    help="Reuse existing master_classification.json (manual edits preserved)")
    ap.add_argument("--checkpoint", action="store_true",
                    help="Pause after Step 1 for manual review")
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    common = ["--subject", args.subject, "--marks-csv", args.marks_csv, "--out-dir", str(out_dir)]
    if args.stub:
        common.append("--stub")

    if not args.skip_step1:
        run("analyze_paper.py", [args.pdf, "--mode", args.mode] + common)
        if args.checkpoint:
            print("\n*** CHECKPOINT ***")
            print(f"Review the master classification at: {out_dir / 'master_classification.xlsx'}")
            print(f"Edit {out_dir / 'master_classification.json'} if you want to override classifications.")
            input("Press Enter to continue with Step 2...")

    run("analyze_students.py", common)
    run("analyze_class.py", common)

    print("\nDone.")
    print(f"  {out_dir / 'master_classification.xlsx'}")
    print(f"  {out_dir / 'student_diagnostics.xlsx'}")
    print(f"  {out_dir / 'teacher_focus.xlsx'}")


if __name__ == "__main__":
    main()
