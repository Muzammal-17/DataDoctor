from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
import pandas as pd
import numpy as np
import io
import uuid
import re
from datetime import datetime

app = Flask(__name__)
CORS(app)
app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024

DATASETS = {}


def normalize_missing_values(df):
    """
    Treat cells containing only whitespace (spaces, tabs, etc.) as missing.
    Re-infer numeric columns only when whitespace was the reason they were
    read as text. Keep identifier-like columns as text to preserve leading zeros.
    The input DataFrame is not modified.
    """
    result = df.copy(deep=True)

    identifier_tokens = ("id", "code", "zip", "postal", "phone")

    for col in result.columns:
        if not (
            pd.api.types.is_object_dtype(result[col])
            or pd.api.types.is_string_dtype(result[col])
        ):
            continue

        text_values = result[col].astype("string")
        blank_mask = text_values.str.fullmatch(r"\s*", na=False)
        had_whitespace_blanks = bool(blank_mask.any())

        if had_whitespace_blanks:
            result.loc[blank_mask, col] = np.nan

            # A numeric column containing whitespace-only cells can otherwise
            # be inferred by pandas as text, causing mean/median to use mode.
            # Split camelCase/PascalCase names so EmpID becomes emp_id.
            column_name = re.sub(
                r"(?<=[a-z0-9])(?=[A-Z])", "_", str(col)
            ).casefold()
            name_parts = {part for part in re.split(r"[^a-z0-9]+", column_name) if part}
            is_identifier = bool(name_parts.intersection(identifier_tokens))

            if not is_identifier:
                non_missing = result[col].dropna()
                numeric_values = pd.to_numeric(
                    non_missing, errors="coerce"
                )

                if (
                    not non_missing.empty
                    and numeric_values.notna().all()
                ):
                    result[col] = pd.to_numeric(
                        result[col], errors="coerce"
                    )

    return result


def preview(df, limit=12):
    part = df.head(limit).astype(object).where(
        pd.notna(df.head(limit)), None
    )

    return {
        "columns": [str(c) for c in part.columns],
        "rows": [
            [
                None if pd.isna(v)
                else v.item() if isinstance(v, np.generic)
                else v
                for v in row
            ]
            for row in part.itertuples(index=False, name=None)
        ],
        "total_rows": int(len(df)),
        "shown_rows": int(len(part))
    }


def duplicate_mask(df):
    """
    Detect duplicate rows while ignoring capitalization and
    leading/trailing spaces in text columns.

    The original DataFrame is not modified.
    """
    comparison_df = df.copy(deep=True)

    for col in comparison_df.columns:
        if (
            pd.api.types.is_object_dtype(comparison_df[col])
            or pd.api.types.is_string_dtype(comparison_df[col])
        ):
            comparison_df[col] = comparison_df[col].map(
                lambda value: (
                    value.strip().casefold()
                    if isinstance(value, str)
                    else value
                )
            )

    return comparison_df.duplicated(keep="first")


def _parse_date_value(value):
    """Validate supported date patterns without guessing ambiguous day/month order."""
    value = str(value).strip()
    if not value:
        return "invalid", None

    cleaned = re.sub(r"(?<=\d)(st|nd|rd|th)\b", "", value, flags=re.IGNORECASE)

    # YYYY-MM-DD or YYYY/MM/DD
    m = re.fullmatch(r"(\d{4})([-/])(\d{1,2})\2(\d{1,2})", cleaned)
    if m:
        year, sep, month, day = m.groups()
        try:
            datetime(int(year), int(month), int(day))
            return "valid", f"YYYY{sep}MM{sep}DD"
        except ValueError:
            return "invalid", None

    # DD-MM-YYYY or MM-DD-YYYY (and slash equivalents)
    m = re.fullmatch(r"(\d{1,2})([-/])(\d{1,2})\2(\d{4})", cleaned)
    if m:
        first_s, sep, second_s, year_s = m.groups()
        first, second, year = int(first_s), int(second_s), int(year_s)
        dmy = mdy = False
        try:
            datetime(year, second, first)
            dmy = True
        except ValueError:
            pass
        try:
            datetime(year, first, second)
            mdy = True
        except ValueError:
            pass
        if dmy and mdy:
            if first == second:
                return "valid", f"DD{sep}MM{sep}YYYY / MM{sep}DD{sep}YYYY (same date)"
            return "ambiguous", f"DD{sep}MM{sep}YYYY / MM{sep}DD{sep}YYYY"
        if dmy:
            return "valid", f"DD{sep}MM{sep}YYYY"
        if mdy:
            return "valid", f"MM{sep}DD{sep}YYYY"
        return "invalid", None

    for pattern, label in [
        ("%B %d %Y", "Month DD YYYY"),
        ("%b %d %Y", "Mon DD YYYY"),
        ("%d %B %Y", "DD Month YYYY"),
        ("%d %b %Y", "DD Mon YYYY"),
    ]:
        try:
            datetime.strptime(cleaned, pattern)
            return "valid", label
        except ValueError:
            pass
    return "invalid", None


def date_check(series):
    values = series.dropna().astype(str).str.strip()
    if values.empty:
        return None

    clues = values.str.contains(
        r"(?:\d{1,4}[-/]\d{1,2}[-/]\d{1,4})|"
        r"(?:\d{1,2}\s*(?:st|nd|rd|th)?\s+[A-Za-z]{3,9}\s+\d{4})|"
        r"(?:[A-Za-z]{3,9}\s+\d{1,2}(?:st|nd|rd|th)?\s+\d{4})",
        case=False, regex=True
    )
    if clues.mean() < 0.5:
        return None

    parsed = [_parse_date_value(v) for v in values.tolist()]
    statuses = [x[0] for x in parsed]
    formats = [x[1] for x in parsed]

    invalid = [v for v, s in zip(values.tolist(), statuses) if s == "invalid"]
    ambiguous = [v for v, s in zip(values.tolist(), statuses) if s == "ambiguous"]
    valid_formats = [fmt for status, fmt in parsed if status == "valid" and fmt]
    counts = pd.Series(valid_formats).value_counts().to_dict() if valid_formats else {}

    # Use the first valid date as the column's reference format. This avoids
    # choosing an arbitrary "most common" format when counts are tied.
    reference_format = valid_formats[0] if valid_formats else None

    inconsistent = [
        v for v, status, fmt in zip(values.tolist(), statuses, formats)
        if status == "valid" and fmt and reference_format and fmt != reference_format
        and "(same date)" not in fmt
    ]
    detected_formats = sorted({fmt for fmt in formats if fmt})
    separators = {
        "/" if "/" in v else "-" for v in values[clues]
        if "/" in v or "-" in v
    }

    return {
        # Keep legacy fields for compatibility with existing UI.
        "date_like_values": int(clues.sum()),
        "unparseable_date_values": len(invalid),
        "mixed_date_separators": len(separators) > 1,
        "examples": invalid[:5],
        # New explicit classifications.
        "valid_date_values": statuses.count("valid"),
        "invalid_date_values": len(invalid),
        "ambiguous_date_values": len(ambiguous),
        "inconsistent_format_values": len(inconsistent),
        "valid_examples": [v for v, s in zip(values.tolist(), statuses) if s == "valid"][:10],
        "invalid_examples": invalid[:10],
        "ambiguous_examples": ambiguous[:10],
        "inconsistent_format_examples": inconsistent[:10],
        "detected_formats": detected_formats,
        "format_counts": {str(k): int(v) for k, v in counts.items()},
        "issue_count": len(invalid) + len(ambiguous) + len(inconsistent),
    }


def analyze(df):
    rows, cols = df.shape

    missing = {
        str(c): int(df[c].isna().sum())
        for c in df.columns
    }

    # Use the same case-insensitive duplicate rule as cleaning.
    duplicates = int(duplicate_mask(df).sum())

    outliers = {}
    outlier_cells = 0

    for col in df.select_dtypes(include=[np.number]).columns:
        vals = df[col].dropna()

        if len(vals) < 4:
            outliers[str(col)] = 0
            continue

        q1 = vals.quantile(0.25)
        q3 = vals.quantile(0.75)
        iqr = q3 - q1

        count = (
            0 if iqr == 0
            else int(
                (
                    (vals < q1 - 1.5 * iqr)
                    | (vals > q3 + 1.5 * iqr)
                ).sum()
            )
        )

        outliers[str(col)] = count
        outlier_cells += count

    whitespace = {}
    casing = {}
    dates = {}
    issues = []

    for col in df.columns:
        if not (
            pd.api.types.is_object_dtype(df[col])
            or pd.api.types.is_string_dtype(df[col])
        ):
            continue

        s = df[col].dropna().astype(str)
        dc = date_check(df[col])

        count = int((s != s.str.strip()).sum())
        if count:
            whitespace[str(col)] = count
            issues.append({
                "column": str(col),
                "type": "leading/trailing whitespace",
                "count": count
            })

        if dc:
            dates[str(col)] = dc
            if dc["invalid_date_values"]:
                issues.append({
                    "column": str(col),
                    "type": "invalid dates",
                    "count": dc["invalid_date_values"],
                    "examples": dc["invalid_examples"]
                })
            if dc["ambiguous_date_values"]:
                issues.append({
                    "column": str(col),
                    "type": "ambiguous dates",
                    "count": dc["ambiguous_date_values"],
                    "examples": dc["ambiguous_examples"]
                })
            if dc["inconsistent_format_values"]:
                issues.append({
                    "column": str(col),
                    "type": "inconsistent date formats",
                    "count": dc["inconsistent_format_values"],
                    "examples": dc["inconsistent_format_examples"],
                    "detected_formats": dc["detected_formats"]
                })
        else:
            normalized = s.str.strip().str.casefold()
            variants = {}
            for value in normalized.unique():
                originals = sorted(set(s[normalized == value].str.strip().tolist()))
                if len(originals) > 1:
                    variants[value] = originals[:6]
            if variants:
                casing[str(col)] = variants
                issues.append({
                    "column": str(col),
                    "type": "inconsistent text casing",
                    "count": sum(len(v) - 1 for v in variants.values()),
                    "examples": variants
                })

    missing_cells = int(df.isna().sum().sum())
    cells = rows * max(cols, 1)

    score = max(
        0,
        min(
            100,
            100
            - (missing_cells / cells * 45 if cells else 0)
            - (duplicates / rows * 30 if rows else 0)
            - (outlier_cells / cells * 15 if cells else 0)
            - min(sum(x["count"] for x in issues) * 1.5, 10)
        )
    )

    return {
        "row_count": int(rows),
        "column_count": int(cols),
        "missing_cells": missing_cells,
        "missing_by_column": missing,
        "duplicate_rows": duplicates,
        "outlier_cells": outlier_cells,
        "outliers_by_column": outliers,
        "whitespace_by_column": whitespace,
        "inconsistent_case_by_column": casing,
        "date_format_checks": dates,
        "format_issues": issues,
        "format_issue_count": int(
            sum(x["count"] for x in issues)
        ),
        "quality_score": round(score, 1)
    }


def comparison(before, after):
    metrics = [
        ("missing_cells", "Missing cells"),
        ("duplicate_rows", "Duplicate rows"),
        ("outlier_cells", "Outlier cells"),
        ("format_issue_count", "Format issues")
    ]

    return [
        {
            "metric": label,
            "before": int(before[key]),
            "after": int(after[key]),
            "improved_by": int(before[key]) - int(after[key])
        }
        for key, label in metrics
    ]


@app.get("/api/health")
def health():
    return jsonify({
        "status": "ok",
        "message": "DataDoctor API is running"
    })


@app.post("/api/upload")
def upload():
    f = request.files.get("file")

    if not f or not f.filename or not f.filename.lower().endswith(".csv"):
        return jsonify({"error": "Please upload a CSV file."}), 400

    try:
        df = pd.read_csv(f)
        df = normalize_missing_values(df)

        if len(df.columns) == 0:
            return jsonify({"error": "CSV has no columns."}), 400

        key = str(uuid.uuid4())

        DATASETS[key] = {
            "filename": f.filename,
            "original": df.copy(deep=True),
            "cleaned": df.copy(deep=True),
            "actions": [],
            "created_at": datetime.now().isoformat(
                timespec="seconds"
            )
        }

        return jsonify({
            "dataset_id": key,
            "filename": f.filename,
            "analysis": analyze(df),
            "preview": preview(df),
            "message": "CSV uploaded successfully."
        })

    except Exception as exc:
        return jsonify({
            "error": f"Could not read CSV: {exc}"
        }), 400


@app.get("/api/analyze/<key>")
def get_analysis(key):
    d = DATASETS.get(key)

    if not d:
        return jsonify({
            "error": "Dataset not found. Please upload it again."
        }), 404

    a = analyze(d["original"])
    b = analyze(d["cleaned"])

    return jsonify({
        "original_analysis": a,
        "cleaned_analysis": b,
        "comparison": comparison(a, b),
        "preview": preview(d["cleaned"]),
        "actions": d["actions"]
    })


@app.post("/api/clean/<key>")
def clean(key):
    d = DATASETS.get(key)

    if not d:
        return jsonify({
            "error": "Dataset not found. Please upload it again."
        }), 404

    opts = request.get_json(silent=True) or {}

    df = normalize_missing_values(d["cleaned"])
    actions = []

    if opts.get("trim_spaces"):
        count = 0

        for col in df.select_dtypes(
            include=["object", "string"]
        ).columns:
            s = df[col].astype("string")
            count += int(
                (s.notna() & (s != s.str.strip())).sum()
            )
            df[col] = s.str.strip()

        actions.append({
            "action": "Trim leading/trailing spaces",
            "affected": count
        })

    if opts.get("normalize_case"):
        count = 0

        for col in df.select_dtypes(
            include=["object", "string"]
        ).columns:
            # Keep date strings (including text month names) unchanged.
            if date_check(df[col]) is not None:
                continue

            old = df[col].copy()

            df[col] = df[col].map(
                lambda value: (
                    value.lower()
                    if isinstance(value, str)
                    else value
                )
            )

            count += int(
                (
                    old.fillna("").astype(str)
                    != df[col].fillna("").astype(str)
                ).sum()
            )

        actions.append({
            "action": "Normalize text to lowercase",
            "affected": count
        })

    if opts.get("blank_to_missing"):
        count = 0

        for col in df.select_dtypes(
            include=["object", "string"]
        ).columns:
            mask = (
                df[col].astype("string")
                .str.strip()
                .eq("")
                .fillna(False)
            )

            count += int(mask.sum())
            df.loc[mask, col] = np.nan

        actions.append({
            "action": "Convert blank strings to missing values",
            "affected": count
        })

    if opts.get("remove_duplicates"):
        # Identify duplicates ignoring text case and surrounding spaces.
        duplicate_rows = duplicate_mask(df)
        removed_count = int(duplicate_rows.sum())

        # Keep the first occurrence and remove later matches.
        df = df.loc[~duplicate_rows].reset_index(drop=True)

        actions.append({
            "action": "Remove duplicate rows (case-insensitive)",
            "affected": removed_count
        })

    strategy = opts.get("missing_strategy", "none")

    if strategy == "drop_rows":
        n = len(df)
        df = df.dropna().reset_index(drop=True)

        actions.append({
            "action": "Drop rows containing missing values",
            "affected": n - len(df)
        })

    elif strategy in ("mean", "median", "mode"):
        count = 0

        for col in df.columns:
            n = int(df[col].isna().sum())

            if not n:
                continue

            if (
                strategy in ("mean", "median")
                and pd.api.types.is_numeric_dtype(df[col])
            ):
                value = (
                    df[col].mean()
                    if strategy == "mean"
                    else df[col].median()
                )
            else:
                modes = df[col].mode(dropna=True)
                value = modes.iloc[0] if not modes.empty else None

            if value is not None and not pd.isna(value):
                df[col] = df[col].fillna(value)
                count += n

        actions.append({
            "action": f"Fill missing values using {strategy}",
            "affected": count
        })

    elif strategy == "custom":
        raw_value = opts.get("custom_value")

        if raw_value is None or not str(raw_value).strip():
            return jsonify({
                "error": "Please enter a custom replacement value."
            }), 400

        replacement_text = str(raw_value).strip()
        count = 0

        for col in df.columns:
            missing_mask = df[col].isna()
            n = int(missing_mask.sum())

            if not n:
                continue

            # Keep numeric columns numeric when the entered value is numeric.
            if pd.api.types.is_numeric_dtype(df[col]):
                try:
                    numeric_value = float(replacement_text)
                    if numeric_value.is_integer():
                        numeric_value = int(numeric_value)
                    df[col] = df[col].fillna(numeric_value)
                except ValueError:
                    # A text label such as TBC makes this column a text column.
                    df[col] = df[col].astype(object).where(
                        df[col].notna(), replacement_text
                    )
            else:
                df[col] = df[col].astype(object).where(
                    df[col].notna(), replacement_text
                )

            count += n

        actions.append({
            "action": f"Replace missing values with '{replacement_text}'",
            "affected": count
        })

    if opts.get("cap_outliers"):
        count = 0

        for col in df.select_dtypes(
            include=[np.number]
        ).columns:
            vals = df[col].dropna()

            if len(vals) < 4:
                continue

            q1 = vals.quantile(0.25)
            q3 = vals.quantile(0.75)
            iqr = q3 - q1

            if iqr == 0:
                continue

            lo = q1 - 1.5 * iqr
            hi = q3 + 1.5 * iqr

            count += int(
                (
                    df[col].notna()
                    & ((df[col] < lo) | (df[col] > hi))
                ).sum()
            )

            df[col] = df[col].clip(lo, hi)

        actions.append({
            "action": "Cap numeric outliers using IQR bounds",
            "affected": count
        })

    d["cleaned"] = df
    d["actions"].extend(actions)

    a = analyze(d["original"])
    b = analyze(df)

    return jsonify({
        "message": "Cleaning applied",
        "actions": actions,
        "original_analysis": a,
        "cleaned_analysis": b,
        "comparison": comparison(a, b),
        "preview": preview(df)
    })


@app.get("/api/export/<key>")
def export(key):
    d = DATASETS.get(key)

    if not d:
        return jsonify({"error": "Dataset not found."}), 404

    buff = io.BytesIO()
    d["cleaned"].to_csv(
        buff, index=False, encoding="utf-8-sig"
    )
    buff.seek(0)

    name = (
        "cleaned_"
        + d["filename"].rsplit(".", 1)[0]
        + ".csv"
    )

    return send_file(
        buff,
        mimetype="text/csv",
        as_attachment=True,
        download_name=name
    )


@app.get("/api/report/<key>")
def report(key):
    d = DATASETS.get(key)

    if not d:
        return jsonify({"error": "Dataset not found."}), 404

    a = analyze(d["original"])
    b = analyze(d["cleaned"])

    return jsonify({
        "project": "DataDoctor - Automated Dataset Quality Analyzer",
        "generated_at": datetime.now().isoformat(
            timespec="seconds"
        ),
        "filename": d["filename"],
        "original_analysis": a,
        "cleaned_analysis": b,
        "comparison": comparison(a, b),
        "cleaning_actions": d["actions"],
        "notes": [
            "Whitespace-only cells are treated as missing values.",
            "Duplicate detection ignores text capitalization "
            "and leading/trailing spaces.",
            "Numeric outliers use the 1.5 x IQR rule.",
            "Date detection classifies valid, invalid, ambiguous, and inconsistent-format values.",
            "Ambiguous dates are not automatically converted; confirm the intended day/month order.",
            "Date-like columns are excluded from generic lowercase text normalisation.",
            *[
                f"Ambiguous dates detected in {column}: "
                f"{', '.join(checks.get('ambiguous_examples', []))}. "
                "Please verify their intended date format manually."
                for column, checks in b.get("date_format_checks", {}).items()
                if checks.get("ambiguous_date_values", 0) > 0
            ],
            "Quality score is an indicative project metric, "
            "not an industry standard."
        ]
    })


if __name__ == "__main__":
    app.run(debug=True, port=5000)