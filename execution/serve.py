import asyncio
import json
import os
import shutil
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import FileResponse, StreamingResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).parent.parent
PY = sys.executable

JOBS_DIR = ROOT / "jobs"
JOBS_DIR.mkdir(exist_ok=True)
FRONTEND_DIR = ROOT / "frontend"

app = FastAPI(title="Paper Analyzer")

JOBS = {}


def job_dir(job_id: str) -> Path:
    return JOBS_DIR / job_id


def job_inputs(job_id: str) -> Path:
    d = job_dir(job_id) / "inputs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def job_outputs(job_id: str) -> Path:
    d = job_dir(job_id) / "outputs"
    d.mkdir(parents=True, exist_ok=True)
    return d


@app.get("/")
def index():
    f = FRONTEND_DIR / "index.html"
    if not f.exists():
        return HTMLResponse("<h1>frontend/index.html missing</h1>", status_code=500)
    return FileResponse(f)


@app.post("/api/upload")
async def upload(pdf: UploadFile = File(...),
                 marks_csv: UploadFile = File(...),
                 subject: str = Form(...)):
    if not pdf.filename.lower().endswith(".pdf"):
        raise HTTPException(400, "pdf must be a .pdf file")
    if not marks_csv.filename.lower().endswith(".csv"):
        raise HTTPException(400, "marks_csv must be a .csv file")
    job_id = uuid.uuid4().hex[:12]
    inputs = job_inputs(job_id)
    pdf_path = inputs / "paper.pdf"
    csv_path = inputs / "marks.csv"
    pdf_path.write_bytes(await pdf.read())
    csv_path.write_bytes(await marks_csv.read())
    JOBS[job_id] = {"subject": subject, "pdf": str(pdf_path), "csv": str(csv_path),
                    "status": "ready", "steps": {}}
    return {"job_id": job_id}


async def run_step(job_id: str, script: str, extra_args: list, step_key: str):
    if job_id not in JOBS:
        raise HTTPException(404, "unknown job")
    job = JOBS[job_id]
    out_dir = job_outputs(job_id)
    args = [PY, str(ROOT / "execution" / script),
            "--subject", job["subject"],
            "--marks-csv", job["csv"],
            "--out-dir", str(out_dir)] + extra_args
    job["steps"][step_key] = {"status": "running", "log": []}

    async def stream():
        proc = await asyncio.create_subprocess_exec(
            *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        while True:
            line = await proc.stdout.readline()
            if not line:
                break
            text = line.decode(errors="replace").rstrip()
            job["steps"][step_key]["log"].append(text)
            yield f"data: {json.dumps({'log': text})}\n\n"
        rc = await proc.wait()
        job["steps"][step_key]["status"] = "done" if rc == 0 else "error"
        job["steps"][step_key]["returncode"] = rc
        yield f"data: {json.dumps({'done': True, 'returncode': rc})}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream")


@app.post("/api/{job_id}/step1")
async def step1(job_id: str, mode: str = Form("vision"), stub: bool = Form(False)):
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "unknown job")
    extra = [job["pdf"], "--mode", mode]
    if stub:
        extra.append("--stub")
    return await run_step(job_id, "analyze_paper.py", extra, "step1")


@app.post("/api/{job_id}/step2")
async def step2(job_id: str, stub: bool = Form(False)):
    extra = ["--stub"] if stub else []
    return await run_step(job_id, "analyze_students.py", extra, "step2")


@app.post("/api/{job_id}/step3")
async def step3(job_id: str, stub: bool = Form(False)):
    extra = ["--stub"] if stub else []
    return await run_step(job_id, "analyze_class.py", extra, "step3")


@app.get("/api/{job_id}/status")
def status(job_id: str):
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "unknown job")
    out = job_outputs(job_id)
    files = {}
    for name in ["master_classification.xlsx", "master_classification.json",
                 "paper_audit_report.md", "student_diagnostics.xlsx",
                 "student_diagnostics.json", "teacher_focus.xlsx", "teacher_focus.json"]:
        f = out / name
        if f.exists():
            files[name] = {"size": f.stat().st_size}
    return {"job_id": job_id, "subject": job["subject"], "steps": job["steps"], "files": files}


@app.get("/api/{job_id}/result/{kind}")
def result(job_id: str, kind: str):
    if kind not in ("master", "students", "class"):
        raise HTTPException(400, "kind must be master|students|class")
    out = job_outputs(job_id)
    name = {"master": "master_classification.json",
            "students": "student_diagnostics.json",
            "class": "teacher_focus.json"}[kind]
    f = out / name
    if not f.exists():
        raise HTTPException(404, f"{name} not yet generated")
    return JSONResponse(json.loads(f.read_text()))


@app.get("/api/{job_id}/download/{filename}")
def download(job_id: str, filename: str):
    out = job_outputs(job_id)
    f = out / filename
    if not f.exists() or ".." in filename or "/" in filename:
        raise HTTPException(404, "not found")
    return FileResponse(f, filename=filename)


if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


def main():
    import uvicorn
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8000"))
    print(f"Paper Analyzer running at http://{host}:{port}")
    uvicorn.run("execution.serve:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    main()
