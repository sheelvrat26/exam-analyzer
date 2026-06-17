# Exam Analyzer

A local desktop app that reads a question paper (PDF) and a marks spreadsheet (CSV), then produces three reports:

1. **Master Classification** — every question tagged by skill, cognitive level, complexity, and predicted error type.
2. **Per-Student Diagnostics** — for each student: strengths, weaknesses, a quick win, a long-term study plan, and a **question-by-question breakdown** showing exactly what went well, what went wrong, and how to fix it.
3. **Teacher Focus Report** — class-wide patterns and a concrete 2-week action plan.

Everything runs on your own Windows PC. No data leaves the machine. The AI runs locally through **LM Studio**.

---

## What you need

- A Windows PC (also works on Mac/Linux)
- About 30 minutes for the one-time setup
- Two free programs you'll install: **Python** and **LM Studio**

---

## Installation guide (Windows)

### Step 1 — Install Python (one-time, 5 min)

1. Open https://www.python.org/downloads/windows/ in your browser.
2. Click the big yellow **"Download Python 3.12"** (or 3.11) button.
3. Run the downloaded installer.
4. **IMPORTANT:** on the first screen of the installer, tick the checkbox that says **"Add Python to PATH"** at the bottom. Then click "Install Now".
5. When it finishes, click "Close".

To check it worked: open the Start menu, type `cmd`, press Enter. In the black window that opens, type `python --version` and press Enter. You should see something like `Python 3.12.x`. Close the window.

### Step 2 — Install LM Studio (one-time, 10 min)

LM Studio is the program that runs the AI on your computer.

1. Open https://lmstudio.ai in your browser.
2. Click **"Download for Windows"** and run the installer (just keep clicking Next).
3. Open LM Studio after install.
4. Inside LM Studio, click the **search/discover** icon on the left sidebar (it looks like a magnifying glass).
5. Search for a model. Good first choices (see [Which model should I use?](#which-model-should-i-use) below):
   - **`Qwen2.5-VL-7B-Instruct`** (recommended — reads PDF pages as images, ~6 GB to download)
   - **`Llama-3.2-11B-Vision-Instruct`** (alternative)
6. Click the download icon next to the model. Wait for it to finish (10-20 min depending on internet).
7. Click the **chat bubble** icon on the left, then the **"Select a model to load"** dropdown at the top — pick the model you just downloaded. Wait for it to say "Loaded".
8. Click the **green Developer icon** on the left sidebar (it looks like `</>`).
9. Toggle **"Status: Stopped" → "Status: Running"** at the top to start the local server.
10. Confirm the URL shown is `http://localhost:1234/v1`. Leave LM Studio running in the background.

### Step 3 — Download Exam Analyzer (one-time, 1 min)

1. On this GitHub page, click the green **"Code"** button at the top right.
2. Click **"Download ZIP"**.
3. Find the downloaded `.zip` in your Downloads folder. Right-click it → "Extract All" → choose where to save (e.g., `C:\Users\YourName\Documents\exam-analyzer`).
4. Open the extracted folder.

### Step 4 — One-time setup (one click, 3 min)

1. Inside the `exam-analyzer` folder, **double-click `setup.bat`**.
2. A black window appears and installs everything automatically. Wait for it to say `Setup complete.` Press any key to close.

That's it. The app is installed.

---

## Daily use

1. Open **LM Studio** and make sure the server is **Running** (Developer tab, top toggle).
2. In the `exam-analyzer` folder, **double-click `run.bat`**.
3. A black window opens and says `Exam Analyzer running at http://127.0.0.1:8000`. Your default browser will open automatically.
4. Drop in your **question paper PDF** + **student marks CSV** + the **subject name**.
5. Click **Run audit → Run diagnostics → Generate report** in order. Each step streams a live log. Click any student row in Step 2 to see the per-question breakdown.
6. Download the three Excel files from the buttons under each section.
7. When done, close the browser tab and close the black `run.bat` window.

---

## Marks CSV format

Your marks file should look like this (use Excel → "Save As" → CSV):

| Section | Question | Max Marks | Student1 | Student2 | Student3 |
|---|---|---|---|---|---|
| A | 1 | 1 | 1 | 0 | 1 |
| A | 2 | 1 | 1 | 1 | 0 |
| B | 21 a | 2 |  | 2 | 1 |
| B | 21 b | 2 | 1 |  |  |

Rules:
- First three columns must be exactly `Section`, `Question`, `Max Marks`.
- Every column after `Max Marks` is one student. Use their name as the column header.
- For optional questions where the student picks A *or* B (e.g. `21 a` / `21 b`), **leave the cell empty** for the option the student didn't attempt — the app treats empty as "ignored" and does not penalize.
- Question IDs can be any string. Optional pairs are auto-detected when two rows share a stem ending in ` a` and ` b` (e.g. `"21 a"`/`"21 b"`, `"36 with iii a"`/`"36 with iii b"`).

A sample file is in [`inputs/sample_marks.csv`](inputs/sample_marks.csv).

---

## Which model should I use?

LM Studio works with many AI models. For this app, you need one that can **read images** (because the app sends each PDF page as a picture).

| Model | Size | RAM needed | Quality | Speed |
|---|---|---|---|---|
| **Qwen2.5-VL-7B-Instruct** | ~6 GB | 12 GB | Great | Fast |
| **Llama-3.2-11B-Vision-Instruct** | ~8 GB | 16 GB | Great | Medium |
| **MiniCPM-V-2.6** | ~5 GB | 10 GB | Good | Fast |
| **Llama-3.2-90B-Vision** | ~50 GB | 64 GB+ | Excellent | Slow |

If your PC has 16 GB RAM, start with **Qwen2.5-VL-7B-Instruct**. If you have less than 8 GB free RAM, try MiniCPM-V-2.6.

To configure which model the app uses: open the `.env` file in the `exam-analyzer` folder (right-click → Open with → Notepad), and set `MODEL_NAME` to the model identifier shown in LM Studio's chat tab.

---

## Troubleshooting

**Q: The browser shows "This site can't be reached" when I run `run.bat`.**
Make sure the black `run.bat` window is still open. If it closed, double-click `run.bat` again. Then open http://127.0.0.1:8000 manually.

**Q: Step 1 fails with "Connection refused" or hangs forever.**
LM Studio's local server isn't running. Open LM Studio → Developer tab → toggle "Status" to **Running**. Confirm the URL is `http://localhost:1234/v1`. Try Step 1 again.

**Q: Step 1 finishes but the question classifications look wrong.**
The AI model you loaded may not be reading the PDF properly. Try:
1. A larger / better model (see the table above).
2. Tick the "Stub mode" checkbox to test the pipeline without LLM (gives fake data, but you'll know the app itself works).
3. Open the PDF in another viewer first to verify it's not corrupted.

**Q: `setup.bat` fails with "python is not recognized".**
Python wasn't added to PATH during install. Re-run the Python installer from Step 1, choose "Modify", and tick "Add Python to PATH".

**Q: I want to use a model that takes PDFs directly (not page images).**
In the web app, tick the "Send PDF natively" checkbox before running Step 1.

**Q: The app is slow on Step 2.**
Step 2 makes one AI call per student. For 25 students with a 7B model, expect 5-10 minutes. This is normal for local AI. You can watch progress in the live log.

**Q: I want to edit a question's classification by hand before Step 2.**
After Step 1 finishes, open `outputs/master_classification.json` in Notepad, make your edits, save, then run Step 2.

---

## Mac / Linux

Same workflow but use the `.sh` scripts:

```bash
./setup.sh    # one-time
./run.sh      # daily
```

You'll need Python 3.10+ already installed (`python3 --version` to check; install with Homebrew on Mac: `brew install python`).

---

## What's in the folder (for the curious)

```
exam-analyzer/
├── execution/         # The Python scripts that do the work
│   ├── analyze_paper.py       # Step 1
│   ├── analyze_students.py    # Step 2
│   ├── analyze_class.py       # Step 3
│   ├── run_pipeline.py        # Runs all 3 from command line
│   └── serve.py               # The web server
├── frontend/          # The web page (HTML/CSS/JS)
├── lib/               # Helpers — LM Studio client, PDF reader, Excel writer
├── prompts/           # The instructions sent to the AI for each step
├── inputs/            # Drop your PDF + CSV here (gitignored)
├── outputs/           # Generated Excel + JSON files appear here
├── setup.bat / .sh    # One-time install
├── run.bat / .sh      # Start the web app
├── .env.example       # Copy to .env to change model/URL settings
└── requirements.txt   # Python libraries used
```

---

## Privacy

This app never sends anything to the cloud. The PDF, the marks, and the generated reports all stay on your machine. The AI runs locally inside LM Studio.

---

## Need help?

Open an issue on this GitHub repo with a description of what you tried and what went wrong.
