# DataDoctor – Project Summary

## Problem statement
Datasets from different sources may contain missing values, duplicates, unusual numeric values, and inconsistent text or date formats. Checking these manually takes time and can lead to errors. DataDoctor helps users inspect CSV files, highlight common quality issues, apply selected cleaning actions, and compare data before and after cleaning.

## Objective
Build a beginner-friendly web app for CSV quality checks, optional cleaning, visual summaries, and exportable reports.

## Stack
- Frontend: React, CSS, Plotly
- Backend: Python, Flask, Flask-CORS
- Data processing: pandas, NumPy
- Tools: VS Code, Node.js/npm, Python/pip, browser, CSV, REST API; Git/GitHub optional

## Modules
CSV upload/preview; quality analysis; format consistency checks; cleaning controls; before/after comparison; CSV export; JSON report.

## Testing checklist
Upload a CSV and a non-CSV; verify missing/duplicate/outlier counts; review whitespace, casing and date warnings; apply cleaning and compare results; export cleaned CSV and report; restart backend and observe in-memory limitation.
