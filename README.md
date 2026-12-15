# DataDoctor – Automated Dataset Quality Analyzer (Enhanced)

MCA mini-project: React + Plotly frontend, Flask + pandas + NumPy backend.

## Features
- CSV upload and preview
- Missing values by column and exact duplicate rows
- Numeric outlier detection using the 1.5 × IQR rule
- Leading/trailing whitespace detection
- Inconsistent text casing detection (for example, `IT`, `it`, `It`)
- Heuristic date-format checks for mixed separators and unparseable date-like values
- Original and cleaned quality scores plus a before/after comparison table
- Cleaning controls: trim spaces, lowercase text, blank strings to missing, remove duplicates, missing-value strategies, cap outliers
- Cleaning activity log and affected cell/row counts
- Cleaned CSV export and detailed JSON report
- Sample CSV and Windows launch helper scripts

## Requirements
Python 3.10+ and Node.js 18+ (Node.js 20 LTS recommended).

## Run backend
```bash
cd backend
python -m venv .venv
```
Activate with ` .venv\Scripts\Activate.ps1 ` on PowerShell, ` .venv\Scripts\activate.bat ` on Command Prompt, or `source .venv/bin/activate` on macOS/Linux. Then run:
```bash
pip install -r requirements.txt
python app.py
```
Backend: `http://127.0.0.1:5000`.

## Run frontend in a second terminal
```bash
cd frontend
npm install
npm run dev
```
Open the Vite URL printed in the terminal, usually `http://localhost:5173`.

## Test
Upload `sample_data.csv` from the project root. It includes missing values, duplicates, whitespace, casing variants, high numeric values, and inconsistent date-like values.

## Limitations / responsible use
- This is a local student project. Data is held in memory and cleared when Flask restarts.
- Upload size is limited to 25 MB.
- Date detection is heuristic; ambiguous dates such as `03/04/2026` need human review.
- Lowercasing may alter meaningful names or labels. Row deletion, filling missing values, and outlier capping can change data meaning. Keep a backup.
- Quality score is an indicative project metric, not a formal industry standard.
- Production use would need authentication, persistent storage, and stronger validation.
