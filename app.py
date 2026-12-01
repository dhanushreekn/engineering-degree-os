import json
import os
import re
import urllib.error
import urllib.request
from datetime import date, datetime
from typing import Dict, List, Optional, Tuple

import pandas as pd
import streamlit as st

# ==============================================================================
# PAGE CONFIGURATION & STYLING
# ==============================================================================
st.set_page_config(
    page_title="MY ENGINEERING DEGREE OS",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
        .main .block-container {
            padding-top: 1.5rem;
            padding-bottom: 2.5rem;
        }
        .os-header {
            background: linear-gradient(135deg, #0f172a 0%, #1e3a8a 60%, #2563eb 100%);
            padding: 1.35rem 1.75rem;
            border-radius: 14px;
            color: #ffffff;
            margin-bottom: 1.25rem;
            box-shadow: 0 4px 16px rgba(15, 23, 42, 0.12);
        }
        .os-header h1 {
            margin: 0;
            font-size: 1.65rem;
            font-weight: 700;
            letter-spacing: 0.3px;
            color: #ffffff;
        }
        .os-header p {
            margin: 0.3rem 0 0 0;
            font-size: 0.95rem;
            color: #dbeafe;
        }
        .metric-card {
            background-color: #ffffff;
            border: 1px solid #e2e8f0;
            border-left: 4px solid #2563eb;
            border-radius: 10px;
            padding: 0.9rem 1.05rem;
            margin-bottom: 0.75rem;
            box-shadow: 0 1px 4px rgba(15, 23, 42, 0.04);
        }
        .metric-card .label {
            font-size: 0.78rem;
            font-weight: 600;
            text-transform: uppercase;
            color: #64748b;
            letter-spacing: 0.4px;
        }
        .metric-card .value {
            font-size: 1.35rem;
            font-weight: 700;
            color: #0f172a;
            margin-top: 0.2rem;
        }
        .metric-card .sub {
            font-size: 0.8rem;
            color: #475569;
            margin-top: 0.15rem;
        }
        .info-card {
            background-color: #f8fafc;
            border: 1px solid #e2e8f0;
            border-radius: 10px;
            padding: 1rem 1.2rem;
            margin-bottom: 0.75rem;
        }
        .badge {
            display: inline-block;
            padding: 0.2rem 0.6rem;
            border-radius: 999px;
            font-size: 0.75rem;
            font-weight: 600;
        }
        .badge-completed { background: #dcfce7; color: #166534; }
        .badge-progress { background: #dbeafe; color: #1e40af; }
        .badge-notstarted { background: #f1f5f9; color: #475569; }
        .badge-leave { background: #fef3c7; color: #92400e; }
        .badge-exam { background: #fee2e2; color: #991b1b; }
    </style>
    """,
    unsafe_allow_html=True,
)

# ==============================================================================
# CONSTANTS & CSV REGISTRY
# ==============================================================================
DATA_DIR = "data"

CSV_SPECS: Dict[str, Dict[str, object]] = {
    "semesters": {
        "primary": "semesters.csv",
        "aliases": ["semester.csv", "semesters_1_8.csv", "semester_overview.csv"],
        "template_cols": [
            "semester",
            "academic_year",
            "term",
            "status",
            "start_date",
            "end_date",
            "total_credits",
            "notes",
        ],
    },
    "courses": {
        "primary": "courses.csv",
        "aliases": ["courses_syllabus.csv", "syllabus.csv", "subjects.csv"],
        "template_cols": [
            "semester",
            "course_code",
            "course_title",
            "credits",
            "category",
            "syllabus_topics",
            "status",
            "instructor",
        ],
    },
    "university_syllabus": {
        "primary": "university_syllabus.csv",
        "aliases": [
            "programme_overview.csv",
            "program_overview.csv",
            "degree_overview.csv",
            "university_overview.csv",
        ],
        "template_cols": [
            "field",
            "details",
            "syllabus_source",
            "reference_url",
            "regulation",
            "notes",
        ],
    },
    "calendar": {
        "primary": "calendar.csv",
        "aliases": [
            "academic_calendar.csv",
            "academic_leave_calendar.csv",
            "leave_calendar.csv",
            "events.csv",
            "holidays.csv",
        ],
        "template_cols": [
            "academic_year",
            "semester",
            "event_date",
            "end_date",
            "event_title",
            "event_type",
            "is_leave",
            "notes",
        ],
    },
    "assessments": {
        "primary": "assessments.csv",
        "aliases": ["internal_assessments.csv", "exams.csv", "ia_schedule.csv"],
        "template_cols": [
            "semester",
            "course_code",
            "course_title",
            "assessment_type",
            "title",
            "date",
            "max_marks",
            "scored_marks",
            "weightage",
            "status",
            "notes",
        ],
    },
    "scorecard": {
        "primary": "scorecard.csv",
        "aliases": ["scores.csv", "marks.csv", "grades.csv", "results.csv"],
        "template_cols": [
            "semester",
            "course_code",
            "course_title",
            "credits",
            "internal_marks",
            "external_marks",
            "marks_obtained",
            "max_marks",
            "percentage",
            "grade",
            "status",
        ],
    },
    "plan_checklist": {
        "primary": "plan_checklist.csv",
        "aliases": ["checklist.csv", "plan.csv", "study_plan.csv"],
        "template_cols": [
            "task",
            "category",
            "target_date",
            "status",
            "notes",
        ],
    },
}

NAV_ITEMS = [
    "Dashboard",
    "Semesters 1-8",
    "Courses & Syllabus",
    "University Syllabus",
    "Academic / Leave Calendar",
    "Internal Assessments",
    "Status Tracker",
    "Scorecard",
    "Plan & Checklist",
    "Ask Degree AI",
    "Data Admin",
]

# ==============================================================================
# HELPER FUNCTIONS (SAFE CSV LOADING, COLUMN MATCHING, FORMATTING)
# ==============================================================================
def normalize_col_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(name).strip().lower()).strip("_")


def find_col(df: pd.DataFrame, candidates: List[str]) -> Optional[str]:
    if df is None or df.empty and len(df.columns) == 0:
        return None
    norm_map = {normalize_col_name(c): c for c in df.columns}
    for cand in candidates:
        nc = normalize_col_name(cand)
        if nc in norm_map:
            return norm_map[nc]
    # Partial fallback match
    for cand in candidates:
        nc = normalize_col_name(cand)
        for k, orig in norm_map.items():
            if nc in k:
                return orig
    return None


def resolve_csv_path(key: str) -> Tuple[str, bool]:
    spec = CSV_SPECS[key]
    primary = os.path.join(DATA_DIR, str(spec["primary"]))
    if os.path.exists(primary):
        return primary, True
    for alias in spec["aliases"]:
        candidate = os.path.join(DATA_DIR, str(alias))
        if os.path.exists(candidate):
            return candidate, True
    # Case-insensitive directory scan fallback
    if os.path.isdir(DATA_DIR):
        all_names = [str(spec["primary"]).lower()] + [str(a).lower() for a in spec["aliases"]]
        for fname in os.listdir(DATA_DIR):
            if fname.lower() in all_names:
                return os.path.join(DATA_DIR, fname), True
    return primary, False


def load_csv_safe(key: str) -> Tuple[pd.DataFrame, bool, str, Optional[str]]:
    path, exists = resolve_csv_path(key)
    if not exists:
        return (
            pd.DataFrame(),
            False,
            path,
            f"Missing CSV file: `{path}`. Showing empty view without crashing.",
        )
    try:
        df = pd.read_csv(path)
        df.columns = [str(c).strip() for c in df.columns]
        return df, True, path, None
    except pd.errors.EmptyDataError:
        return (
            pd.DataFrame(),
            True,
            path,
            f"CSV file `{path}` is currently empty (no headers or rows).",
        )
    except Exception as exc:
        return (
            pd.DataFrame(),
            False,
            path,
            f"Could not read `{path}`: {exc}",
        )


def save_csv_safe(df: pd.DataFrame, path: str) -> Tuple[bool, str]:
    try:
        os.makedirs(os.path.dirname(path) or DATA_DIR, exist_ok=True)
        df.to_csv(path, index=False)
        return True, f"Saved successfully to `{path}`."
    except Exception as exc:
        return False, f"Failed to save `{path}`: {exc}"


def extract_sem_num(val) -> Optional[int]:
    if pd.isna(val):
        return None
    s = str(val).strip()
    m = re.search(r"\b([1-8])\b", s)
    if m:
        return int(m.group(1))
    m2 = re.search(r"([1-8])", s)
    if m2:
        return int(m2.group(1))
    return None


def normalize_status(val) -> str:
    if pd.isna(val):
        return "Not Started"
    s = str(val).strip().lower()
    if any(k in s for k in ["complete", "done", "passed", "cleared", "finished", "submitted"]):
        return "Completed"
    if any(k in s for k in ["progress", "ongoing", "current", "active", "running", "studying"]):
        return "In Progress"
    if any(k in s for k in ["not started", "pending", "upcoming", "todo", "planned", "new"]):
        return "Not Started"
    return str(val).strip().title() if s else "Not Started"


def parse_date_series(series: pd.Series) -> pd.Series:
    parsed = pd.to_datetime(series, errors="coerce")
    if parsed.isna().sum() > 0:
        alt = pd.to_datetime(series, errors="coerce", dayfirst=True)
        parsed = parsed.fillna(alt)
    return parsed


def safe_numeric(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def render_metric_card(label: str, value: str, sub: str = "", border_color: str = "#2563eb"):
    st.markdown(
        f"""
        <div class="metric-card" style="border-left-color: {border_color};">
            <div class="label">{label}</div>
            <div class="value">{value}</div>
            <div class="sub">{sub}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_header(title: str, subtitle: str):
    st.markdown(
        f"""
        <div class="os-header">
            <h1>{title}</h1>
            <p>{subtitle}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def get_gemini_api_key() -> Optional[str]:
    env_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if env_key:
        return env_key
    try:
        secret_key = str(st.secrets.get("GEMINI_API_KEY", "")).strip()
        if secret_key:
            return secret_key
    except Exception:
        pass
    return None


def load_all_datasets() -> Dict[str, Dict[str, object]]:
    datasets: Dict[str, Dict[str, object]] = {}
    for key in CSV_SPECS:
        df, exists, path, warn = load_csv_safe(key)
        datasets[key] = {
            "df": df,
            "exists": exists,
            "path": path,
            "warning": warn,
        }
    return datasets


def compute_scorecard_metrics(score_df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame, Optional[float]]:
    if score_df.empty:
        return pd.DataFrame(), pd.DataFrame(), None

    df = score_df.copy()
    sem_col = find_col(df, ["semester", "sem", "semester_no"])
    code_col = find_col(df, ["course_code", "code", "subject_code"])
    title_col = find_col(df, ["course_title", "title", "course_name", "subject", "course"])
    obt_col = find_col(df, ["marks_obtained", "obtained_marks", "scored_marks", "total_marks", "score", "marks"])
    max_col = find_col(df, ["max_marks", "maximum_marks", "total_max", "out_of"])
    int_col = find_col(df, ["internal_marks", "ia_marks", "internal"])
    ext_col = find_col(df, ["external_marks", "ese_marks", "external"])
    pct_col = find_col(df, ["percentage", "percent", "pct"])
    grade_col = find_col(df, ["grade", "letter_grade", "result_grade"])

    df["_sem_num"] = df[sem_col].apply(extract_sem_num) if sem_col else None

    if obt_col:
        df["_obtained"] = safe_numeric(df[obt_col])
    elif int_col or ext_col:
        i_vals = safe_numeric(df[int_col]).fillna(0) if int_col else 0
        e_vals = safe_numeric(df[ext_col]).fillna(0) if ext_col else 0
        df["_obtained"] = i_vals + e_vals
    else:
        df["_obtained"] = pd.Series([float("nan")] * len(df))

    df["_max"] = safe_numeric(df[max_col]) if max_col else pd.Series([float("nan")] * len(df))

    if pct_col:
        df["_pct"] = safe_numeric(df[pct_col])
    else:
        df["_pct"] = pd.Series([float("nan")] * len(df))

    # Fill missing percentage wherever obtained & max are available
    mask_calc = df["_pct"].isna() & df["_obtained"].notna() & df["_max"].notna() & (df["_max"] > 0)
    df.loc[mask_calc, "_pct"] = (df.loc[mask_calc, "_obtained"] / df.loc[mask_calc, "_max"]) * 100.0

    # Derive simple percentage grade only if grade column is missing
    def pct_to_grade_label(p: float) -> str:
        if pd.isna(p):
            return "—"
        if p >= 90:
            return "O / A+"
        if p >= 80:
            return "A+"
        if p >= 70:
            return "A"
        if p >= 60:
            return "B+"
        if p >= 50:
            return "B"
        if p >= 40:
            return "C / Pass"
        return "F"

    if grade_col:
        df["_grade"] = df[grade_col].fillna("—").astype(str)
    else:
        df["_grade"] = df["_pct"].apply(pct_to_grade_label)

    # Semester summary
    sem_rows = []
    if sem_col and df["_sem_num"].notna().any():
        for sem_val, grp in df.dropna(subset=["_sem_num"]).groupby("_sem_num"):
            tot_obt = grp["_obtained"].sum(min_count=1)
            tot_max = grp["_max"].sum(min_count=1)
            if pd.notna(tot_obt) and pd.notna(tot_max) and tot_max > 0:
                sem_pct = (tot_obt / tot_max) * 100.0
            elif grp["_pct"].notna().any():
                sem_pct = grp["_pct"].mean()
            else:
                sem_pct = float("nan")
            sem_rows.append(
                {
                    "Semester": f"Semester {int(sem_val)}",
                    "_sem_num": int(sem_val),
                    "Courses Graded": len(grp),
                    "Marks Obtained": round(float(tot_obt), 2) if pd.notna(tot_obt) else None,
                    "Max Marks": round(float(tot_max), 2) if pd.notna(tot_max) else None,
                    "Semester Percentage (%)": round(float(sem_pct), 2) if pd.notna(sem_pct) else None,
                    "Percentage Band": pct_to_grade_label(sem_pct),
                }
            )
    sem_summary = pd.DataFrame(sem_rows).sort_values("_sem_num") if sem_rows else pd.DataFrame()

    # Overall percentage
    tot_obt_all = df["_obtained"].sum(min_count=1)
    tot_max_all = df["_max"].sum(min_count=1)
    if pd.notna(tot_obt_all) and pd.notna(tot_max_all) and tot_max_all > 0:
        overall_pct = round(float((tot_obt_all / tot_max_all) * 100.0), 2)
    elif df["_pct"].notna().any():
        overall_pct = round(float(df["_pct"].mean()), 2)
    else:
        overall_pct = None

    # Clean display metadata columns
    df["_code_disp"] = df[code_col].astype(str) if code_col else "—"
    df["_title_disp"] = df[title_col].astype(str) if title_col else "—"
    return df, sem_summary, overall_pct


# ==============================================================================
# PAGE VIEWS
# ==============================================================================
def page_dashboard(datasets: Dict[str, Dict[str, object]]):
    render_header(
        "MY ENGINEERING DEGREE OS",
        "Executive Student Dashboard • Semesters 1–8 Overview",
    )

    missing_warnings = [v["warning"] for v in datasets.values() if not v["exists"] and v["warning"]]
    if missing_warnings:
        with st.expander(f"Data Folder Notices ({len(missing_warnings)} missing file(s))", expanded=False):
            for w in missing_warnings:
                st.warning(w)

    sem_df = datasets["semesters"]["df"]
    course_df = datasets["courses"]["df"]
    cal_df = datasets["calendar"]["df"]
    assess_df = datasets["assessments"]["df"]
    score_df = datasets["scorecard"]["df"]
    plan_df = datasets["plan_checklist"]["df"]

    today = pd.Timestamp(date.today())

    # 1. Current Semester
    current_sem_str = "Not Set"
    current_sem_sub = "Add semesters.csv to track"
    if not sem_df.empty:
        s_status_col = find_col(sem_df, ["status", "state"])
        s_sem_col = find_col(sem_df, ["semester", "sem", "semester_name", "name"])
        s_ay_col = find_col(sem_df, ["academic_year", "year", "ay"])
        if s_sem_col:
            active_rows = pd.DataFrame()
            if s_status_col:
                active_rows = sem_df[
                    sem_df[s_status_col].astype(str).str.lower().str.contains("progress|current|active|ongoing", na=False)
                ]
            if not active_rows.empty:
                row = active_rows.iloc[0]
                sem_num = extract_sem_num(row[s_sem_col])
                current_sem_str = f"Semester {sem_num}" if sem_num else str(row[s_sem_col])
                current_sem_sub = str(row[s_ay_col]) if s_ay_col and pd.notna(row[s_ay_col]) else "Active Semester"
            else:
                comp_rows = (
                    sem_df[sem_df[s_status_col].astype(str).str.lower().str.contains("complete|done", na=False)]
                    if s_status_col
                    else pd.DataFrame()
                )
                if not comp_rows.empty:
                    nums = comp_rows[s_sem_col].apply(extract_sem_num).dropna()
                    nxt = min(int(nums.max()) + 1, 8) if not nums.empty else 1
                    current_sem_str = f"Semester {nxt}"
                    current_sem_sub = "Next active semester"
                else:
                    first_num = extract_sem_num(sem_df[s_sem_col].iloc[0])
                    current_sem_str = f"Semester {first_num}" if first_num else str(sem_df[s_sem_col].iloc[0])
                    current_sem_sub = "From semesters.csv"
    elif not course_df.empty:
        c_sem_col = find_col(course_df, ["semester", "sem"])
        c_status_col = find_col(course_df, ["status"])
        if c_sem_col and c_status_col:
            in_prog = course_df[course_df[c_status_col].apply(normalize_status) == "In Progress"]
            if not in_prog.empty:
                nums = in_prog[c_sem_col].apply(extract_sem_num).dropna()
                if not nums.empty:
                    current_sem_str = f"Semester {int(nums.mode().iloc[0])}"
                    current_sem_sub = "Inferred from active courses"

    # 2. Degree Completion & Credits
    deg_pct_str = "0%"
    deg_pct_sub = "No courses loaded"
    credits_str = "0"
    credits_sub = "No credit data"
    if not course_df.empty:
        c_status_col = find_col(course_df, ["status", "completion_status"])
        c_cred_col = find_col(course_df, ["credits", "credit", "credit_hours"])
        statuses = course_df[c_status_col].apply(normalize_status) if c_status_col else pd.Series(["Not Started"] * len(course_df))
        total_courses = len(course_df)
        completed_courses = int((statuses == "Completed").sum())
        if c_cred_col:
            creds = safe_numeric(course_df[c_cred_col]).fillna(0)
            total_credits = float(creds.sum())
            completed_credits = float(creds[statuses == "Completed"].sum())
            credits_str = f"{completed_credits:g} / {total_credits:g}"
            credits_sub = "Completed / Total Credits"
            pct = (completed_credits / total_credits * 100.0) if total_credits > 0 else (completed_courses / total_courses * 100.0)
        else:
            credits_str = f"{completed_courses} / {total_courses}"
            credits_sub = "Completed / Total Courses"
            pct = (completed_courses / total_courses * 100.0) if total_courses > 0 else 0.0
        deg_pct_str = f"{pct:.1f}%"
        deg_pct_sub = f"{completed_courses} of {total_courses} courses completed"
    elif not sem_df.empty:
        s_status_col = find_col(sem_df, ["status"])
        if s_status_col:
            comp_sems = int((sem_df[s_status_col].apply(normalize_status) == "Completed").sum())
            deg_pct_str = f"{(comp_sems / 8.0) * 100:.1f}%"
            deg_pct_sub = f"{comp_sems} of 8 semesters completed"

    # 3. Next Assessment
    next_assess_str = "None Upcoming"
    next_assess_sub = "No upcoming assessments"
    if not assess_df.empty:
        a_date_col = find_col(assess_df, ["date", "assessment_date", "exam_date", "due_date"])
        a_title_col = find_col(assess_df, ["title", "assessment_title", "assessment_type", "type", "course_title", "course_code"])
        a_course_col = find_col(assess_df, ["course_code", "course_title", "course"])
        if a_date_col:
            tmp_a = assess_df.copy()
            tmp_a["_dt"] = parse_date_series(tmp_a[a_date_col])
            upcoming_a = tmp_a[tmp_a["_dt"] >= today].sort_values("_dt")
            if not upcoming_a.empty:
                r = upcoming_a.iloc[0]
                dt_val = r["_dt"]
                days_left = int((dt_val - today).days)
                label_txt = str(r[a_title_col]) if a_title_col and pd.notna(r[a_title_col]) else "Assessment"
                course_txt = f" ({r[a_course_col]})" if a_course_col and pd.notna(r[a_course_col]) and a_course_col != a_title_col else ""
                next_assess_str = dt_val.strftime("%d %b %Y")
                next_assess_sub = f"{label_txt}{course_txt} • in {days_left}d"

    # 4. Next Holiday / Leave
    next_leave_str = "None Upcoming"
    next_leave_sub = "No upcoming holidays/leaves"
    if not cal_df.empty:
        e_date_col = find_col(cal_df, ["event_date", "date", "start_date"])
        e_title_col = find_col(cal_df, ["event_title", "title", "event", "description", "name"])
        e_type_col = find_col(cal_df, ["event_type", "type", "category"])
        e_leave_col = find_col(cal_df, ["is_leave", "leave", "holiday"])
        if e_date_col:
            tmp_c = cal_df.copy()
            tmp_c["_dt"] = parse_date_series(tmp_c[e_date_col])
            # Identify holiday/leave events
            leave_mask = pd.Series([False] * len(tmp_c))
            if e_type_col:
                leave_mask = leave_mask | tmp_c[e_type_col].astype(str).str.lower().str.contains("holiday|leave|break|vacation|off", na=False)
            if e_title_col:
                leave_mask = leave_mask | tmp_c[e_title_col].astype(str).str.lower().str.contains("holiday|leave|break|vacation", na=False)
            if e_leave_col:
                leave_mask = leave_mask | tmp_c[e_leave_col].astype(str).str.lower().isin(["yes", "true", "1", "y", "holiday", "leave"])
            upcoming_leaves = tmp_c[(tmp_c["_dt"] >= today) & leave_mask].sort_values("_dt")
            if not upcoming_leaves.empty:
                r = upcoming_leaves.iloc[0]
                dt_val = r["_dt"]
                days_left = int((dt_val - today).days)
                title_txt = str(r[e_title_col]) if e_title_col and pd.notna(r[e_title_col]) else "Holiday / Leave"
                next_leave_str = dt_val.strftime("%d %b %Y")
                next_leave_sub = f"{title_txt} • in {days_left}d"

    # 5. Score Summary
    score_str = "N/A"
    score_sub = "No scores recorded"
    _, sem_summary_df, overall_pct = compute_scorecard_metrics(score_df)
    if overall_pct is not None:
        score_str = f"{overall_pct:.2f}%"
        score_sub = f"Across {len(sem_summary_df)} semester(s)" if not sem_summary_df.empty else "Overall average %"

    # Top KPI Row
    c1, c2, c3 = st.columns(3)
    with c1:
        render_metric_card("Current Semester", current_sem_str, current_sem_sub, "#2563eb")
    with c2:
        render_metric_card("Degree Completion", deg_pct_str, deg_pct_sub, "#16a34a")
    with c3:
        render_metric_card("Completed Credits", credits_str, credits_sub, "#0891b2")

    c4, c5, c6 = st.columns(3)
    with c4:
        render_metric_card("Next Assessment", next_assess_str, next_assess_sub, "#dc2626")
    with c5:
        render_metric_card("Next Holiday / Leave", next_leave_str, next_leave_sub, "#d97706")
    with c6:
        render_metric_card("Overall Score Summary", score_str, score_sub, "#7c3aed")

    st.markdown("---")

    # Semester Progress Chart & Breakdown
    left_col, right_col = st.columns([1.35, 1])

    with left_col:
        st.subheader("Semester Progress Chart (Semesters 1–8)")
        chart_rows = []
        if not course_df.empty:
            c_sem_col = find_col(course_df, ["semester", "sem"])
            c_status_col = find_col(course_df, ["status"])
            if c_sem_col:
                tmp = course_df.copy()
                tmp["_sem"] = tmp[c_sem_col].apply(extract_sem_num)
                tmp["_st"] = tmp[c_status_col].apply(normalize_status) if c_status_col else "Not Started"
                for s in range(1, 9):
                    sub = tmp[tmp["_sem"] == s]
                    comp = int((sub["_st"] == "Completed").sum())
                    prog = int((sub["_st"] == "In Progress").sum())
                    nots = int((sub["_st"] == "Not Started").sum())
                    total = len(sub)
                    pct = round((comp / total) * 100, 1) if total > 0 else 0.0
                    chart_rows.append(
                        {
                            "Semester": f"Sem {s}",
                            "Completed": comp,
                            "In Progress": prog,
                            "Not Started": nots,
                            "Completion %": pct,
                        }
                    )
        if chart_rows:
            chart_df = pd.DataFrame(chart_rows).set_index("Semester")
            st.bar_chart(chart_df[["Completed", "In Progress", "Not Started"]], use_container_width=True)
            st.dataframe(chart_df, use_container_width=True)
        elif not sem_df.empty:
            s_sem_col = find_col(sem_df, ["semester", "sem"])
            s_status_col = find_col(sem_df, ["status"])
            if s_sem_col:
                rows = []
                for s in range(1, 9):
                    match = sem_df[sem_df[s_sem_col].apply(extract_sem_num) == s]
                    st_val = normalize_status(match.iloc[0][s_status_col]) if (not match.empty and s_status_col) else "Not Started"
                    pct_val = 100 if st_val == "Completed" else (50 if st_val == "In Progress" else 0)
                    rows.append({"Semester": f"Sem {s}", "Progress %": pct_val, "Status": st_val})
                rdf = pd.DataFrame(rows).set_index("Semester")
                st.bar_chart(rdf[["Progress %"]], use_container_width=True)
        else:
            st.info("Add `courses.csv` or `semesters.csv` in the `data/` folder to view semester progress.")

    with right_col:
        st.subheader("Score & Checklist Snapshot")
        if not sem_summary_df.empty:
            st.caption("Semester Percentage Summary")
            st.bar_chart(sem_summary_df.set_index("Semester")[["Semester Percentage (%)"]], use_container_width=True)
        else:
            st.info("No scorecard data available yet.")

        st.markdown("#### Active Plan & Checklist")
        if not plan_df.empty:
            p_status_col = find_col(plan_df, ["status"])
            p_task_col = find_col(plan_df, ["task", "title", "item", "name"])
            p_date_col = find_col(plan_df, ["target_date", "date", "due_date"])
            if p_status_col:
                pending = plan_df[plan_df[p_status_col].apply(normalize_status) != "Completed"]
            else:
                pending = plan_df
            if not pending.empty:
                show_cols = [c for c in [p_task_col, p_date_col, p_status_col] if c]
                st.dataframe(pending[show_cols].head(6) if show_cols else pending.head(6), use_container_width=True, hide_index=True)
            else:
                st.success("All checklist items are completed!")
        else:
            st.info("No checklist items found in `data/plan_checklist.csv`.")


def page_semesters(datasets: Dict[str, Dict[str, object]]):
    render_header("Semesters 1–8", "Browse semester timelines, course loads, credits, and outcomes")

    sem_df = datasets["semesters"]["df"]
    course_df = datasets["courses"]["df"]
    score_df = datasets["scorecard"]["df"]

    if not datasets["semesters"]["exists"]:
        st.warning(datasets["semesters"]["warning"])

    # Build unified 1-8 overview
    sem_col = find_col(sem_df, ["semester", "sem", "semester_name"]) if not sem_df.empty else None
    ay_col = find_col(sem_df, ["academic_year", "year", "ay"]) if not sem_df.empty else None
    term_col = find_col(sem_df, ["term", "season", "session"]) if not sem_df.empty else None
    st_col = find_col(sem_df, ["status", "state"]) if not sem_df.empty else None
    start_col = find_col(sem_df, ["start_date", "start"]) if not sem_df.empty else None
    end_col = find_col(sem_df, ["end_date", "end"]) if not sem_df.empty else None
    notes_col = find_col(sem_df, ["notes", "remarks", "description"]) if not sem_df.empty else None

    c_sem_col = find_col(course_df, ["semester", "sem"]) if not course_df.empty else None
    c_cred_col = find_col(course_df, ["credits", "credit"]) if not course_df.empty else None
    c_st_col = find_col(course_df, ["status"]) if not course_df.empty else None

    _, sem_score_summary, _ = compute_scorecard_metrics(score_df)

    overview_rows = []
    for s in range(1, 9):
        row_info = {
            "Semester Number": s,
            "Semester": f"Semester {s}",
            "Academic Year": "—",
            "Term": "—",
            "Status": "Not Started",
            "Courses": 0,
            "Completed Courses": 0,
            "Total Credits": 0.0,
            "Percentage (%)": None,
            "Start Date": "—",
            "End Date": "—",
            "Notes": "",
        }
        if sem_col:
            m = sem_df[sem_df[sem_col].apply(extract_sem_num) == s]
            if not m.empty:
                r = m.iloc[0]
                if ay_col and pd.notna(r[ay_col]):
                    row_info["Academic Year"] = str(r[ay_col])
                if term_col and pd.notna(r[term_col]):
                    row_info["Term"] = str(r[term_col])
                if st_col and pd.notna(r[st_col]):
                    row_info["Status"] = normalize_status(r[st_col])
                if start_col and pd.notna(r[start_col]):
                    row_info["Start Date"] = str(r[start_col])
                if end_col and pd.notna(r[end_col]):
                    row_info["End Date"] = str(r[end_col])
                if notes_col and pd.notna(r[notes_col]):
                    row_info["Notes"] = str(r[notes_col])

        if c_sem_col:
            cm = course_df[course_df[c_sem_col].apply(extract_sem_num) == s]
            row_info["Courses"] = len(cm)
            if not cm.empty and c_st_col:
                row_info["Completed Courses"] = int((cm[c_st_col].apply(normalize_status) == "Completed").sum())
                if row_info["Status"] == "Not Started":
                    if row_info["Completed Courses"] == len(cm) and len(cm) > 0:
                        row_info["Status"] = "Completed"
                    elif (cm[c_st_col].apply(normalize_status) == "In Progress").any() or row_info["Completed Courses"] > 0:
                        row_info["Status"] = "In Progress"
            if not cm.empty and c_cred_col:
                row_info["Total Credits"] = round(float(safe_numeric(cm[c_cred_col]).fillna(0).sum()), 1)

        if not sem_score_summary.empty:
            sm = sem_score_summary[sem_score_summary["_sem_num"] == s]
            if not sm.empty:
                row_info["Percentage (%)"] = sm.iloc[0]["Semester Percentage (%)"]

        overview_rows.append(row_info)

    ov_df = pd.DataFrame(overview_rows)

    # Filters
    f1, f2, f3 = st.columns(3)
    with f1:
        selected_sems = st.multiselect(
            "Filter by Semester",
            options=[f"Semester {i}" for i in range(1, 9)],
            default=[f"Semester {i}" for i in range(1, 9)],
        )
    with f2:
        status_opts = ["All", "Not Started", "In Progress", "Completed"]
        selected_status = st.selectbox("Filter by Status", status_opts)
    with f3:
        ay_opts = ["All"] + sorted([a for a in ov_df["Academic Year"].unique() if a != "—"])
        selected_ay = st.selectbox("Filter by Academic Year", ay_opts)

    filtered = ov_df[ov_df["Semester"].isin(selected_sems)]
    if selected_status != "All":
        filtered = filtered[filtered["Status"] == selected_status]
    if selected_ay != "All":
        filtered = filtered[filtered["Academic Year"] == selected_ay]

    st.dataframe(
        filtered.drop(columns=["Semester Number"]),
        use_container_width=True,
        hide_index=True,
    )

    st.markdown("---")
    st.subheader("Detailed Semester Drill-Down")
    detail_sem_label = st.selectbox("Select a Semester to inspect details", [f"Semester {i}" for i in range(1, 9)])
    detail_sem_num = extract_sem_num(detail_sem_label)

    sel_row = ov_df[ov_df["Semester Number"] == detail_sem_num].iloc[0]
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Status", sel_row["Status"])
    m2.metric("Courses", f"{sel_row['Completed Courses']} / {sel_row['Courses']}")
    m3.metric("Total Credits", f"{sel_row['Total Credits']:g}")
    m4.metric("Semester %", f"{sel_row['Percentage (%)']}%" if pd.notna(sel_row["Percentage (%)"]) else "N/A")

    if c_sem_col:
        sem_courses = course_df[course_df[c_sem_col].apply(extract_sem_num) == detail_sem_num]
        st.markdown(f"**Courses in {detail_sem_label}**")
        if not sem_courses.empty:
            st.dataframe(sem_courses, use_container_width=True, hide_index=True)
        else:
            st.info(f"No courses recorded for {detail_sem_label}.")


def page_courses(datasets: Dict[str, Dict[str, object]]):
    render_header("Courses & Syllabus", "Explore course codes, credits, syllabus topics, and completion status")

    if not datasets["courses"]["exists"]:
        st.warning(datasets["courses"]["warning"])

    df = datasets["courses"]["df"]
    if df.empty:
        st.info("No course data found. Add or import `data/courses.csv` via **Data Admin**.")
        return

    sem_col = find_col(df, ["semester", "sem"])
    code_col = find_col(df, ["course_code", "code", "subject_code"])
    title_col = find_col(df, ["course_title", "title", "course_name", "subject"])
    cred_col = find_col(df, ["credits", "credit"])
    topic_col = find_col(df, ["syllabus_topics", "topics", "syllabus", "modules", "units"])
    status_col = find_col(df, ["status", "completion_status"])

    work = df.copy()
    work["_sem_num"] = work[sem_col].apply(extract_sem_num) if sem_col else None
    work["_status_norm"] = work[status_col].apply(normalize_status) if status_col else "Not Started"

    c1, c2, c3 = st.columns(3)
    with c1:
        sem_options = ["All Semesters"] + [f"Semester {i}" for i in range(1, 9)]
        sel_sem = st.selectbox("Semester", sem_options)
    with c2:
        sel_status = st.selectbox("Status", ["All", "Not Started", "In Progress", "Completed"])
    with c3:
        search_q = st.text_input("Search course code, title, or syllabus topic", "").strip().lower()

    if sel_sem != "All Semesters" and sem_col:
        s_num = extract_sem_num(sel_sem)
        work = work[work["_sem_num"] == s_num]
    if sel_status != "All":
        work = work[work["_status_norm"] == sel_status]
    if search_q:
        mask = pd.Series([False] * len(work), index=work.index)
        for col in [code_col, title_col, topic_col]:
            if col:
                mask = mask | work[col].astype(str).str.lower().str.contains(search_q, na=False)
        work = work[mask]

    # Metrics
    tot_courses = len(work)
    tot_creds = float(safe_numeric(work[cred_col]).fillna(0).sum()) if cred_col else 0.0
    comp_count = int((work["_status_norm"] == "Completed").sum())
    k1, k2, k3 = st.columns(3)
    k1.metric("Matching Courses", tot_courses)
    k2.metric("Matching Credits", f"{tot_creds:g}")
    k3.metric("Completed in Filter", f"{comp_count} / {tot_courses}")

    # Clean table view
    display_cols = [c for c in [sem_col, code_col, title_col, cred_col, status_col, topic_col] if c]
    extra_cols = [c for c in df.columns if c not in display_cols]
    st.dataframe(work[display_cols + extra_cols], use_container_width=True, hide_index=True)

    # Expandable syllabus topic cards
    if topic_col:
        st.markdown("---")
        st.subheader("Syllabus Topics Breakdown")
        for _, row in work.iterrows():
            code_txt = str(row[code_col]) if code_col and pd.notna(row[code_col]) else "Course"
            title_txt = str(row[title_col]) if title_col and pd.notna(row[title_col]) else ""
            sem_txt = f"Sem {int(row['_sem_num'])}" if pd.notna(row["_sem_num"]) else ""
            cred_txt = f"{row[cred_col]} Cr" if cred_col and pd.notna(row[cred_col]) else ""
            st_txt = row["_status_norm"]
            header = f"{code_txt} — {title_txt}  |  {sem_txt}  •  {cred_txt}  •  [{st_txt}]"
            with st.expander(header):
                raw_topics = str(row[topic_col]) if pd.notna(row[topic_col]) else "No syllabus topics listed."
                parts = [p.strip() for p in re.split(r"[;\n|]+", raw_topics) if p.strip()]
                if len(parts) > 1:
                    for p in parts:
                        st.markdown(f"- {p}")
                else:
                    st.write(raw_topics)


def page_university_syllabus(datasets: Dict[str, Dict[str, object]]):
    render_header("University Syllabus", "Programme overview, degree structure, and official syllabus references")

    if not datasets["university_syllabus"]["exists"]:
        st.warning(datasets["university_syllabus"]["warning"])

    df = datasets["university_syllabus"]["df"]
    course_df = datasets["courses"]["df"]

    if df.empty:
        st.info("No university syllabus overview found in `data/university_syllabus.csv`. You can create or upload it in **Data Admin**.")
    else:
        field_col = find_col(df, ["field", "key", "attribute", "section", "title", "topic", "parameter"])
        val_col = find_col(df, ["details", "value", "description", "overview", "content"])
        src_col = find_col(df, ["syllabus_source", "source", "reference", "reference_url", "url", "link"])
        reg_col = find_col(df, ["regulation", "scheme", "university", "board"])

        st.subheader("Programme Overview")
        if field_col and val_col:
            cols = st.columns(2)
            for idx, (_, row) in enumerate(df.iterrows()):
                with cols[idx % 2]:
                    label = str(row[field_col]) if pd.notna(row[field_col]) else "Overview"
                    val = str(row[val_col]) if pd.notna(row[val_col]) else "—"
                    sub_parts = []
                    if src_col and pd.notna(row[src_col]) and str(row[src_col]).strip():
                        sub_parts.append(f"Source: {row[src_col]}")
                    if reg_col and pd.notna(row[reg_col]) and str(row[reg_col]).strip():
                        sub_parts.append(f"Regulation: {row[reg_col]}")
                    render_metric_card(label, val, " | ".join(sub_parts), "#1e3a8a")
        else:
            st.dataframe(df, use_container_width=True, hide_index=True)

        # Dedicated Syllabus Source / Reference section
        st.markdown("---")
        st.subheader("Syllabus Source & Official References")
        ref_cols = [c for c in df.columns if any(k in normalize_col_name(c) for k in ["source", "reference", "url", "link", "regulation", "scheme", "notes"])]
        if ref_cols:
            ref_view_cols = ([field_col] if field_col else []) + ref_cols
            ref_view_cols = list(dict.fromkeys([c for c in ref_view_cols if c in df.columns]))
            ref_df = df[ref_view_cols].dropna(how="all")
            st.dataframe(ref_df, use_container_width=True, hide_index=True)

            # Render clickable URLs if found anywhere in source/reference columns
            urls = []
            for c in ref_cols:
                for val in df[c].dropna().astype(str):
                    found = re.findall(r"https?://\S+", val)
                    urls.extend(found)
            if urls:
                st.markdown("**Quick Reference Links:**")
                for u in dict.fromkeys(urls):
                    st.markdown(f"- [{u}]({u})")
        else:
            st.info("No dedicated `syllabus_source` or `reference` column found in `university_syllabus.csv`.")

    # Also summarize curriculum structure from courses.csv if available
    if not course_df.empty:
        st.markdown("---")
        st.subheader("Curriculum Credit Distribution (from Courses)")
        c_sem_col = find_col(course_df, ["semester", "sem"])
        c_cred_col = find_col(course_df, ["credits", "credit"])
        if c_sem_col:
            tmp = course_df.copy()
            tmp["_sem"] = tmp[c_sem_col].apply(extract_sem_num)
            tmp["_cred"] = safe_numeric(tmp[c_cred_col]).fillna(0) if c_cred_col else 0
            grp = (
                tmp.dropna(subset=["_sem"])
                .groupby("_sem")
                .agg(Courses=("_sem", "count"), Credits=("_cred", "sum"))
                .reset_index()
            )
            grp["Semester"] = grp["_sem"].apply(lambda x: f"Semester {int(x)}")
            st.dataframe(grp[["Semester", "Courses", "Credits"]], use_container_width=True, hide_index=True)


def page_calendar(datasets: Dict[str, Dict[str, object]]):
    render_header("Academic / Leave Calendar", "Track university schedules, holidays, breaks, and academic milestones")

    if not datasets["calendar"]["exists"]:
        st.warning(datasets["calendar"]["warning"])

    df = datasets["calendar"]["df"]
    if df.empty:
        st.info("No calendar events found. Add `data/calendar.csv` via **Data Admin**.")
        return

    ay_col = find_col(df, ["academic_year", "year", "ay"])
    sem_col = find_col(df, ["semester", "sem"])
    date_col = find_col(df, ["event_date", "date", "start_date"])
    title_col = find_col(df, ["event_title", "title", "event", "name"])
    type_col = find_col(df, ["event_type", "type", "category"])
    leave_col = find_col(df, ["is_leave", "leave", "holiday"])

    work = df.copy()
    if date_col:
        work["_dt"] = parse_date_series(work[date_col])
    else:
        work["_dt"] = pd.NaT

    f1, f2, f3 = st.columns(3)
    with f1:
        ay_opts = ["All Academic Years"] + (sorted(work[ay_col].dropna().astype(str).unique().tolist()) if ay_col else [])
        sel_ay = st.selectbox("Academic Year", ay_opts)
    with f2:
        sem_vals = sorted([f"Semester {int(x)}" for x in work[sem_col].apply(extract_sem_num).dropna().unique()]) if sem_col else []
        sem_opts = ["All Semesters"] + sem_vals
        sel_sem = st.selectbox("Semester", sem_opts)
    with f3:
        type_opts = ["All Event Types"] + (sorted(work[type_col].dropna().astype(str).unique().tolist()) if type_col else [])
        sel_type = st.selectbox("Event Type", type_opts)

    if sel_ay != "All Academic Years" and ay_col:
        work = work[work[ay_col].astype(str) == sel_ay]
    if sel_sem != "All Semesters" and sem_col:
        target_s = extract_sem_num(sel_sem)
        work = work[work[sem_col].apply(extract_sem_num) == target_s]
    if sel_type != "All Event Types" and type_col:
        work = work[work[type_col].astype(str) == sel_type]

    today = pd.Timestamp(date.today())
    upcoming_cnt = int((work["_dt"] >= today).sum()) if date_col else 0

    leave_mask = pd.Series([False] * len(work), index=work.index)
    if type_col:
        leave_mask = leave_mask | work[type_col].astype(str).str.lower().str.contains("holiday|leave|break|vacation", na=False)
    if title_col:
        leave_mask = leave_mask | work[title_col].astype(str).str.lower().str.contains("holiday|leave|break|vacation", na=False)
    if leave_col:
        leave_mask = leave_mask | work[leave_col].astype(str).str.lower().isin(["yes", "true", "1", "y"])

    k1, k2, k3 = st.columns(3)
    k1.metric("Filtered Events", len(work))
    k2.metric("Upcoming Events", upcoming_cnt)
    k3.metric("Holidays / Leaves", int(leave_mask.sum()))

    only_leaves = st.checkbox("Show only Holidays / Leaves")
    if only_leaves:
        work = work[leave_mask]

    if date_col:
        work = work.sort_values("_dt", na_position="last")

    st.dataframe(work.drop(columns=["_dt"]), use_container_width=True, hide_index=True)


def page_assessments(datasets: Dict[str, Dict[str, object]]):
    render_header("Internal Assessments", "Manage IA1, IA2, assignments, lab evaluations, project reviews, and exams")

    if not datasets["assessments"]["exists"]:
        st.warning(datasets["assessments"]["warning"])

    df = datasets["assessments"]["df"]
    if df.empty:
        st.info("No assessment records found. Add `data/assessments.csv` via **Data Admin**.")
        return

    sem_col = find_col(df, ["semester", "sem"])
    course_col = find_col(df, ["course_code", "course_title", "course", "subject"])
    type_col = find_col(df, ["assessment_type", "type", "category", "component"])
    date_col = find_col(df, ["date", "assessment_date", "due_date", "exam_date"])
    max_col = find_col(df, ["max_marks", "maximum_marks", "out_of"])
    obt_col = find_col(df, ["scored_marks", "marks_obtained", "obtained", "score", "marks"])
    status_col = find_col(df, ["status", "completion_status"])

    work = df.copy()
    if date_col:
        work["_dt"] = parse_date_series(work[date_col])
    else:
        work["_dt"] = pd.NaT

    f1, f2, f3, f4 = st.columns(4)
    with f1:
        sem_opts = ["All Semesters"] + [f"Semester {i}" for i in range(1, 9)]
        sel_sem = st.selectbox("Semester", sem_opts)
    with f2:
        type_vals = sorted(work[type_col].dropna().astype(str).unique().tolist()) if type_col else []
        sel_type = st.selectbox("Assessment Type", ["All Types"] + type_vals)
    with f3:
        course_vals = sorted(work[course_col].dropna().astype(str).unique().tolist()) if course_col else []
        sel_course = st.selectbox("Course", ["All Courses"] + course_vals)
    with f4:
        sel_status = st.selectbox("Status", ["All", "Not Started", "In Progress", "Completed"])

    if sel_sem != "All Semesters" and sem_col:
        work = work[work[sem_col].apply(extract_sem_num) == extract_sem_num(sel_sem)]
    if sel_type != "All Types" and type_col:
        work = work[work[type_col].astype(str) == sel_type]
    if sel_course != "All Courses" and course_col:
        work = work[work[course_col].astype(str) == sel_course]
    if sel_status != "All" and status_col:
        work = work[work[status_col].apply(normalize_status) == sel_status]

    # Metrics
    today = pd.Timestamp(date.today())
    upcoming_n = int((work["_dt"] >= today).sum()) if date_col else 0
    avg_pct = "N/A"
    if obt_col and max_col:
        o = safe_numeric(work[obt_col])
        m = safe_numeric(work[max_col])
        valid = o.notna() & m.notna() & (m > 0)
        if valid.any():
            avg_pct = f"{(o[valid].sum() / m[valid].sum()) * 100:.1f}%"

    m1, m2, m3 = st.columns(3)
    m1.metric("Total Assessments", len(work))
    m2.metric("Upcoming", upcoming_n)
    m3.metric("Scored Average %", avg_pct)

    # Quick category tabs
    tab_all, tab_ia, tab_assign, tab_lab, tab_proj, tab_exam = st.tabs(
        ["All", "IA1 / IA2", "Assignments", "Lab Evaluations", "Project Reviews", "Exams"]
    )

    def show_filtered_tab(pattern: Optional[str]):
        sub = work
        if pattern and type_col:
            sub = work[work[type_col].astype(str).str.lower().str.contains(pattern, na=False)]
        if date_col:
            sub = sub.sort_values("_dt", na_position="last")
        st.dataframe(sub.drop(columns=["_dt"]), use_container_width=True, hide_index=True)

    with tab_all:
        show_filtered_tab(None)
    with tab_ia:
        show_filtered_tab("ia|internal")
    with tab_assign:
        show_filtered_tab("assign")
    with tab_lab:
        show_filtered_tab("lab|practical")
    with tab_proj:
        show_filtered_tab("project|review|seminar")
    with tab_exam:
        show_filtered_tab("exam|end sem|ese|university|mid")


def page_status_tracker(datasets: Dict[str, Dict[str, object]]):
    render_header("Status Tracker", "Track Not Started, In Progress, and Completed items across your degree")

    course_info = datasets["courses"]
    assess_info = datasets["assessments"]
    plan_info = datasets["plan_checklist"]

    if not course_info["exists"]:
        st.warning(course_info["warning"])

    source_choice = st.radio(
        "Select dataset to track",
        ["Courses", "Internal Assessments", "Plan & Checklist"],
        horizontal=True,
    )

    if source_choice == "Courses":
        info = course_info
    elif source_choice == "Internal Assessments":
        info = assess_info
    else:
        info = plan_info

    df = info["df"]
    if df.empty:
        st.info(f"No rows available in `{info['path']}`.")
        return

    status_col = find_col(df, ["status", "completion_status", "state"])
    work = df.copy()
    work["_norm_status"] = work[status_col].apply(normalize_status) if status_col else "Not Started"

    ns_df = work[work["_norm_status"] == "Not Started"]
    ip_df = work[work["_norm_status"] == "In Progress"]
    cp_df = work[work["_norm_status"] == "Completed"]
    total = len(work)

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        render_metric_card("Total Items", str(total), source_choice, "#0f172a")
    with c2:
        render_metric_card("Not Started", str(len(ns_df)), f"{(len(ns_df)/total*100):.1f}%" if total else "0%", "#64748b")
    with c3:
        render_metric_card("In Progress", str(len(ip_df)), f"{(len(ip_df)/total*100):.1f}%" if total else "0%", "#2563eb")
    with c4:
        render_metric_card("Completed", str(len(cp_df)), f"{(len(cp_df)/total*100):.1f}%" if total else "0%", "#16a34a")

    if total > 0:
        st.progress(len(cp_df) / total, text=f"Completion Progress: {len(cp_df)} / {total} ({len(cp_df)/total*100:.1f}%)")

    chart_data = pd.DataFrame(
        {"Count": [len(ns_df), len(ip_df), len(cp_df)]},
        index=["Not Started", "In Progress", "Completed"],
    )
    st.bar_chart(chart_data, use_container_width=True)

    t1, t2, t3 = st.tabs([f"Not Started ({len(ns_df)})", f"In Progress ({len(ip_df)})", f"Completed ({len(cp_df)})"])
    with t1:
        st.dataframe(ns_df.drop(columns=["_norm_status"]), use_container_width=True, hide_index=True)
    with t2:
        st.dataframe(ip_df.drop(columns=["_norm_status"]), use_container_width=True, hide_index=True)
    with t3:
        st.dataframe(cp_df.drop(columns=["_norm_status"]), use_container_width=True, hide_index=True)


def page_scorecard(datasets: Dict[str, Dict[str, object]]):
    render_header("Scorecard", "Semester percentages and recorded grades directly from your scores")

    if not datasets["scorecard"]["exists"]:
        st.warning(datasets["scorecard"]["warning"])

    df = datasets["scorecard"]["df"]
    if df.empty:
        st.info("No scorecard records found. Add `data/scorecard.csv` via **Data Admin**.")
        return

    enriched_df, sem_summary, overall_pct = compute_scorecard_metrics(df)

    st.caption(
        "Note: Semester percentages are calculated directly from recorded marks/percentages. "
        "No university CGPA/SGPA conversion formula is applied."
    )

    # Summary KPIs
    best_sem = "N/A"
    if not sem_summary.empty and sem_summary["Semester Percentage (%)"].notna().any():
        best_row = sem_summary.loc[sem_summary["Semester Percentage (%)"].idxmax()]
        best_sem = f"{best_row['Semester']} ({best_row['Semester Percentage (%)']}%)"

    k1, k2, k3 = st.columns(3)
    k1.metric("Overall Percentage", f"{overall_pct:.2f}%" if overall_pct is not None else "N/A")
    k2.metric("Semesters Recorded", len(sem_summary))
    k3.metric("Highest Semester %", best_sem)

    if not sem_summary.empty:
        st.subheader("Semester-wise Percentage Summary")
        col_tbl, col_cht = st.columns([1.2, 1])
        with col_tbl:
            st.dataframe(
                sem_summary.drop(columns=["_sem_num"]),
                use_container_width=True,
                hide_index=True,
            )
        with col_cht:
            if sem_summary["Semester Percentage (%)"].notna().any():
                st.bar_chart(
                    sem_summary.set_index("Semester")[["Semester Percentage (%)"]],
                    use_container_width=True,
                )

    st.markdown("---")
    st.subheader("Course-wise Scores & Grades")
    sem_col = find_col(df, ["semester", "sem"])
    if sem_col and enriched_df["_sem_num"].notna().any():
        sems = sorted(enriched_df["_sem_num"].dropna().unique().astype(int).tolist())
        sel_sem = st.selectbox("Filter Scorecard by Semester", ["All Semesters"] + [f"Semester {s}" for s in sems])
        if sel_sem != "All Semesters":
            enriched_df = enriched_df[enriched_df["_sem_num"] == extract_sem_num(sel_sem)]

    display_df = enriched_df.copy()
    if "_pct" in display_df.columns:
        display_df["Calculated %"] = display_df["_pct"].round(2)
    if "_grade" in display_df.columns and not find_col(df, ["grade", "letter_grade", "result_grade"]):
        display_df["Grade Band"] = display_df["_grade"]

    internal_cols = [c for c in ["_sem_num", "_obtained", "_max", "_pct", "_grade", "_code_disp", "_title_disp"] if c in display_df.columns]
    st.dataframe(display_df.drop(columns=internal_cols), use_container_width=True, hide_index=True)


def page_plan_checklist(datasets: Dict[str, Dict[str, object]]):
    render_header("Plan & Checklist", "Create, edit, and save personal engineering milestones to data/plan_checklist.csv")

    info = datasets["plan_checklist"]
    path = os.path.join(DATA_DIR, "plan_checklist.csv")
    if info["exists"]:
        path = str(info["path"])
    else:
        st.warning("`data/plan_checklist.csv` was not found yet. Add an item below to create and save it.")

    df = info["df"].copy()
    expected_cols = ["task", "category", "target_date", "status", "notes"]
    if df.empty and len(df.columns) == 0:
        df = pd.DataFrame(columns=expected_cols)
    else:
        for col in expected_cols:
            if not find_col(df, [col]):
                df[col] = ""

    task_col = find_col(df, ["task", "title", "item", "name"]) or "task"
    cat_col = find_col(df, ["category", "type", "area"]) or "category"
    date_col = find_col(df, ["target_date", "date", "due_date"]) or "target_date"
    status_col = find_col(df, ["status", "state"]) or "status"
    notes_col = find_col(df, ["notes", "note", "remarks", "details"]) or "notes"

    with st.expander("➕ Add New Checklist Item", expanded=df.empty):
        with st.form("add_checklist_form", clear_on_submit=True):
            c1, c2 = st.columns(2)
            with c1:
                new_task = st.text_input("Task / Milestone Title *")
                new_cat = st.selectbox(
                    "Category",
                    ["Academics", "Exam Prep", "Assignment / Lab", "Project", "Internship / Placement", "Certification", "Personal", "Other"],
                )
            with c2:
                new_date = st.date_input("Target Date", value=date.today())
                new_status = st.selectbox("Status", ["Not Started", "In Progress", "Completed"])
            new_notes = st.text_area("Notes", height=80)
            submitted = st.form_submit_button("Add & Save Item", type="primary")

            if submitted:
                if not new_task.strip():
                    st.error("Please enter a task/milestone title.")
                else:
                    new_row = {col: "" for col in df.columns}
                    new_row[task_col] = new_task.strip()
                    new_row[cat_col] = new_cat
                    new_row[date_col] = new_date.strftime("%Y-%m-%d")
                    new_row[status_col] = new_status
                    new_row[notes_col] = new_notes.strip()
                    updated = pd.concat([df, pd.DataFrame([new_row])], ignore_index=True)
                    ok, msg = save_csv_safe(updated, path)
                    if ok:
                        st.success(msg)
                        st.rerun()
                    else:
                        st.error(msg)

    st.markdown("### Edit Checklist")
    if not df.empty:
        f1, f2 = st.columns(2)
        with f1:
            cats = sorted(df[cat_col].dropna().astype(str).unique().tolist())
            sel_cat = st.selectbox("Filter by Category", ["All"] + cats)
        with f2:
            sts = sorted(df[status_col].dropna().astype(str).unique().tolist())
            sel_st = st.selectbox("Filter by Status", ["All"] + sts)

        view_mask = pd.Series([True] * len(df), index=df.index)
        if sel_cat != "All":
            view_mask = view_mask & (df[cat_col].astype(str) == sel_cat)
        if sel_st != "All":
            view_mask = view_mask & (df[status_col].astype(str) == sel_st)

        if sel_cat == "All" and sel_st == "All":
            status_options = list(dict.fromkeys(["Not Started", "In Progress", "Completed"] + sts))
            cat_options = list(
                dict.fromkeys(
                    ["Academics", "Exam Prep", "Assignment / Lab", "Project", "Internship / Placement", "Certification", "Personal", "Other"]
                    + cats
                )
            )
            edited_df = st.data_editor(
                df,
                num_rows="dynamic",
                use_container_width=True,
                column_config={
                    status_col: st.column_config.SelectboxColumn("Status", options=status_options, required=False),
                    cat_col: st.column_config.SelectboxColumn("Category", options=cat_options, required=False),
                },
                key="checklist_editor",
            )
            if st.button("💾 Save Checklist Changes", type="primary"):
                ok, msg = save_csv_safe(edited_df, path)
                if ok:
                    st.success(msg)
                    st.rerun()
                else:
                    st.error(msg)
        else:
            st.info("Clear filters (`All`) above to edit/delete rows directly in the table.")
            st.dataframe(df[view_mask], use_container_width=True, hide_index=True)
    else:
        st.info("Your checklist is empty. Add your first item above!")


def build_local_ai_answer(question: str, datasets: Dict[str, Dict[str, object]]) -> str:
    q = question.lower().strip()
    sem_df = datasets["semesters"]["df"]
    course_df = datasets["courses"]["df"]
    assess_df = datasets["assessments"]["df"]
    cal_df = datasets["calendar"]["df"]
    score_df = datasets["scorecard"]["df"]
    plan_df = datasets["plan_checklist"]["df"]
    univ_df = datasets["university_syllabus"]["df"]

    today = pd.Timestamp(date.today())
    answers: List[str] = []

    # Current semester / semester status
    if any(k in q for k in ["current semester", "which semester", "semester status", "semesters"]):
        if not sem_df.empty:
            s_col = find_col(sem_df, ["semester", "sem"])
            st_col = find_col(sem_df, ["status"])
            if s_col and st_col:
                active = sem_df[sem_df[st_col].astype(str).str.lower().str.contains("progress|current|active", na=False)]
                if not active.empty:
                    answers.append(f"**Current Semester:** {active.iloc[0][s_col]} (Status: {active.iloc[0][st_col]}).")
                else:
                    comp = sem_df[sem_df[st_col].apply(normalize_status) == "Completed"]
                    answers.append(f"**Semesters Completed:** {len(comp)} out of {len(sem_df)} listed semesters.")
        elif not course_df.empty:
            c_sem = find_col(course_df, ["semester", "sem"])
            c_st = find_col(course_df, ["status"])
            if c_sem and c_st:
                ip = course_df[course_df[c_st].apply(normalize_status) == "In Progress"]
                if not ip.empty:
                    answers.append(f"**Active Semester (from courses):** Semester {ip[c_sem].apply(extract_sem_num).mode().iloc[0]}.")

    # Credits / progress / completion
    if any(k in q for k in ["credit", "progress", "completion", "how many courses", "completed", "in progress", "not started"]):
        if not course_df.empty:
            c_st = find_col(course_df, ["status"])
            c_cred = find_col(course_df, ["credits", "credit"])
            c_title = find_col(course_df, ["course_title", "title", "course_code"])
            statuses = course_df[c_st].apply(normalize_status) if c_st else pd.Series(["Not Started"] * len(course_df))
            comp_n = int((statuses == "Completed").sum())
            ip_n = int((statuses == "In Progress").sum())
            ns_n = int((statuses == "Not Started").sum())
            msg = f"**Course Progress:** {comp_n} Completed, {ip_n} In Progress, {ns_n} Not Started (Total: {len(course_df)})."
            if c_cred:
                creds = safe_numeric(course_df[c_cred]).fillna(0)
                msg += f" Credits completed: **{creds[statuses == 'Completed'].sum():g} / {creds.sum():g}**."
            if "in progress" in q and ip_n > 0 and c_title:
                names = ", ".join(course_df.loc[statuses == "In Progress", c_title].astype(str).head(8).tolist())
                msg += f"\n\nCourses currently In Progress: {names}."
            answers.append(msg)

    # Upcoming assessments / exams / IA
    if any(k in q for k in ["assessment", "exam", "ia1", "ia2", "test", "assignment", "lab", "project", "due", "next"]):
        if not assess_df.empty:
            d_col = find_col(assess_df, ["date", "assessment_date", "due_date"])
            t_col = find_col(assess_df, ["title", "assessment_type", "type"])
            c_col = find_col(assess_df, ["course_code", "course_title", "course"])
            if d_col:
                tmp = assess_df.copy()
                tmp["_dt"] = parse_date_series(tmp[d_col])
                up = tmp[tmp["_dt"] >= today].sort_values("_dt").head(5)
                if not up.empty:
                    lines = []
                    for _, r in up.iterrows():
                        lbl = str(r[t_col]) if t_col and pd.notna(r[t_col]) else "Assessment"
                        crs = f" ({r[c_col]})" if c_col and pd.notna(r[c_col]) else ""
                        lines.append(f"- **{r['_dt'].strftime('%d %b %Y')}**: {lbl}{crs}")
                    answers.append("**Upcoming Assessments:**\n" + "\n".join(lines))
                else:
                    answers.append("No upcoming assessments found after today's date in `assessments.csv`.")

    # Holidays / leaves / calendar
    if any(k in q for k in ["holiday", "leave", "break", "vacation", "calendar", "event"]):
        if not cal_df.empty:
            d_col = find_col(cal_df, ["event_date", "date", "start_date"])
            t_col = find_col(cal_df, ["event_title", "title", "event"])
            tp_col = find_col(cal_df, ["event_type", "type"])
            lv_col = find_col(cal_df, ["is_leave", "leave", "holiday"])
            if d_col:
                tmp = cal_df.copy()
                tmp["_dt"] = parse_date_series(tmp[d_col])
                up = tmp[tmp["_dt"] >= today].sort_values("_dt")
                if any(k in q for k in ["holiday", "leave", "break", "vacation"]):
                    mask = pd.Series([False] * len(up), index=up.index)
                    if tp_col:
                        mask = mask | up[tp_col].astype(str).str.lower().str.contains("holiday|leave|break|vacation", na=False)
                    if t_col:
                        mask = mask | up[t_col].astype(str).str.lower().str.contains("holiday|leave|break|vacation", na=False)
                    if lv_col:
                        mask = mask | up[lv_col].astype(str).str.lower().isin(["yes", "true", "1", "y"])
                    up = up[mask]
                up = up.head(5)
                if not up.empty:
                    lines = [
                        f"- **{r['_dt'].strftime('%d %b %Y')}**: {r[t_col] if t_col and pd.notna(r[t_col]) else 'Event'}"
                        for _, r in up.iterrows()
                    ]
                    answers.append("**Upcoming Calendar / Leave Dates:**\n" + "\n".join(lines))

    # Scores / percentage / grades
    if any(k in q for k in ["score", "percentage", "marks", "grade", "result", "gpa"]):
        _, sem_sum, overall_pct = compute_scorecard_metrics(score_df)
        if overall_pct is not None:
            lines = [f"**Overall Percentage:** {overall_pct:.2f}% (calculated from recorded marks; no CGPA formula invented)."]
            if not sem_sum.empty:
                for _, r in sem_sum.iterrows():
                    if pd.notna(r["Semester Percentage (%)"]):
                        lines.append(f"- {r['Semester']}: **{r['Semester Percentage (%)']}%** ({r['Percentage Band']})")
            answers.append("\n".join(lines))
        else:
            answers.append("No scored marks or percentages found in `scorecard.csv`.")

    # Checklist / plan
    if any(k in q for k in ["checklist", "plan", "todo", "task"]):
        if not plan_df.empty:
            st_col = find_col(plan_df, ["status"])
            t_col = find_col(plan_df, ["task", "title", "item"])
            pending = plan_df[plan_df[st_col].apply(normalize_status) != "Completed"] if st_col else plan_df
            if not pending.empty and t_col:
                items = "\n".join([f"- {x}" for x in pending[t_col].astype(str).head(6).tolist()])
                answers.append(f"**Pending Checklist Items ({len(pending)}):**\n{items}")
            else:
                answers.append("All items in your Plan & Checklist are marked Completed!")

    # Specific course lookup by code or keyword
    if not course_df.empty:
        c_code = find_col(course_df, ["course_code", "code"])
        c_title = find_col(course_df, ["course_title", "title", "subject"])
        c_top = find_col(course_df, ["syllabus_topics", "topics", "syllabus"])
        c_st = find_col(course_df, ["status"])
        matched_rows = []
        tokens = [w for w in re.findall(r"[a-z0-9]{3,}", q) if w not in {"what", "when", "which", "where", "about", "course", "syllabus", "status", "the", "are", "for", "with"}]
        if tokens:
            for _, r in course_df.iterrows():
                blob = " ".join([str(r[c]) for c in [c_code, c_title] if c and pd.notna(r[c])]).lower()
                if any(tok in blob for tok in tokens):
                    matched_rows.append(r)
        if matched_rows:
            lines = []
            for r in matched_rows[:4]:
                code_s = str(r[c_code]) if c_code and pd.notna(r[c_code]) else ""
                tit_s = str(r[c_title]) if c_title and pd.notna(r[c_title]) else ""
                st_s = str(r[c_st]) if c_st and pd.notna(r[c_st]) else "N/A"
                top_s = str(r[c_top]) if c_top and pd.notna(r[c_top]) else "N/A"
                lines.append(f"- **{code_s} {tit_s}** [{st_s}] — Topics: {top_s[:180]}")
            answers.append("**Matching Courses Found:**\n" + "\n".join(lines))

    # University syllabus reference
    if any(k in q for k in ["university", "programme", "program", "regulation", "reference", "source"]) and not univ_df.empty:
        answers.append(f"**University Syllabus Info:** {len(univ_df)} overview row(s) loaded from `university_syllabus.csv`.")

    if not answers:
        summary_parts = [
            f"- Courses loaded: {len(course_df)}",
            f"- Semesters loaded: {len(sem_df)}",
            f"- Assessments loaded: {len(assess_df)}",
            f"- Calendar events loaded: {len(cal_df)}",
            f"- Scorecard rows loaded: {len(score_df)}",
            f"- Checklist items loaded: {len(plan_df)}",
        ]
        return (
            "I couldn't find an exact keyword match in your local CSV files, but here is your current data summary:\n"
            + "\n".join(summary_parts)
            + "\n\nTry asking about **current semester**, **completed credits**, **next assessment**, **next holiday**, **semester percentage**, **checklist**, or a specific **course code/name**."
        )

    return "\n\n".join(answers)


def call_gemini_with_csv_context(api_key: str, question: str, datasets: Dict[str, Dict[str, object]]) -> str:
    context_chunks = []
    for name, info in datasets.items():
        df = info["df"]
        if isinstance(df, pd.DataFrame) and not df.empty:
            sample = df.head(40).to_csv(index=False)
            context_chunks.append(f"### {name}.csv ({len(df)} rows)\n{sample}")
        else:
            context_chunks.append(f"### {name}.csv\n(empty or missing)")

    prompt = (
        f"You are an academic assistant for 'MY ENGINEERING DEGREE OS'. Today's date is {date.today().isoformat()}.\n"
        "Answer the student's question accurately using ONLY the CSV data below. "
        "Do NOT invent any university CGPA formula; only compute percentages if marks are present.\n\n"
        + "\n".join(context_chunks)
        + f"\n\nStudent Question: {question}"
    )

    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    payload = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode("utf-8")
    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    candidates = data.get("candidates", [])
    if candidates:
        parts = candidates[0].get("content", {}).get("parts", [])
        if parts:
            return parts[0].get("text", "No response text returned.")
    return "Gemini returned an empty response."


def page_ask_degree_ai(datasets: Dict[str, Dict[str, object]]):
    render_header("Ask Degree AI", "Ask questions about your courses, exams, holidays, scores, and checklist")

    api_key = get_gemini_api_key()
    if not api_key:
        st.warning("AI API not connected")
        st.caption("Using local CSV-powered question answering. Set `GEMINI_API_KEY` in environment variables or Streamlit secrets to enable Gemini.")
    else:
        st.success("Gemini AI API connected")

    st.markdown("**Quick Questions:**")
    quick_qs = [
        "What is my current semester and degree progress?",
        "When is my next assessment?",
        "When is the next holiday or leave?",
        "Which courses are currently in progress?",
        "What is my semester-wise percentage?",
        "What tasks are pending on my checklist?",
    ]
    q_cols = st.columns(3)
    chosen_quick = None
    for idx, qq in enumerate(quick_qs):
        if q_cols[idx % 3].button(qq, use_container_width=True):
            chosen_quick = qq

    user_q = st.text_input("Ask a question about your degree data:", value=chosen_quick or "")

    if user_q.strip():
        with st.spinner("Analyzing your degree CSV data..."):
            if not api_key:
                ans = build_local_ai_answer(user_q, datasets)
                st.markdown("### Answer (Local CSV Mode)")
                st.markdown(ans)
            else:
                try:
                    ans = call_gemini_with_csv_context(api_key, user_q, datasets)
                    st.markdown("### Answer (Gemini AI)")
                    st.markdown(ans)
                except Exception as exc:
                    st.warning(f"AI API request failed ({exc}). Falling back to local CSV mode.")
                    ans = build_local_ai_answer(user_q, datasets)
                    st.markdown("### Answer (Local CSV Mode)")
                    st.markdown(ans)


def page_data_admin(datasets: Dict[str, Dict[str, object]]):
    render_header("Data Admin", "Inspect, edit, upload, initialize, and save CSV files inside data/")

    os.makedirs(DATA_DIR, exist_ok=True)

    # Show status of standard CSVs
    st.subheader("Expected CSV Status")
    status_rows = []
    missing_keys = []
    for key, spec in CSV_SPECS.items():
        info = datasets[key]
        df = info["df"]
        status_rows.append(
            {
                "Dataset": key,
                "Resolved File": info["path"],
                "Status": "Loaded" if info["exists"] else "Missing",
                "Rows": len(df) if info["exists"] else 0,
                "Columns": len(df.columns) if info["exists"] else 0,
            }
        )
        if not info["exists"]:
            missing_keys.append(key)

    st.dataframe(pd.DataFrame(status_rows), use_container_width=True, hide_index=True)

    if missing_keys:
        with st.expander("Initialize Missing Template CSVs"):
            sel_init = st.selectbox("Select a missing dataset to initialize with empty headers", missing_keys)
            if st.button("Create Empty Template CSV"):
                target_path = os.path.join(DATA_DIR, str(CSV_SPECS[sel_init]["primary"]))
                empty_df = pd.DataFrame(columns=list(CSV_SPECS[sel_init]["template_cols"]))
                ok, msg = save_csv_safe(empty_df, target_path)
                if ok:
                    st.success(msg)
                    st.rerun()
                else:
                    st.error(msg)

    st.markdown("---")
    st.subheader("Edit Existing CSV Files")

    csv_files = sorted([f for f in os.listdir(DATA_DIR) if f.lower().endswith(".csv")]) if os.path.isdir(DATA_DIR) else []
    if not csv_files:
        st.warning("No `.csv` files found inside the `data/` folder yet. Upload a CSV or initialize a template above.")
    else:
        selected_file = st.selectbox("Choose a CSV file to edit", csv_files)
        full_path = os.path.join(DATA_DIR, selected_file)

        try:
            edit_df = pd.read_csv(full_path)
        except pd.errors.EmptyDataError:
            edit_df = pd.DataFrame()
        except Exception as exc:
            st.error(f"Error reading `{full_path}`: {exc}")
            edit_df = pd.DataFrame()

        st.caption(f"Editing `{full_path}` • {len(edit_df)} rows × {len(edit_df.columns)} columns")

        if len(edit_df.columns) == 0:
            st.info("This CSV file has no columns yet. Upload a CSV below or add columns.")
        else:
            edited_table = st.data_editor(
                edit_df,
                num_rows="dynamic",
                use_container_width=True,
                key=f"admin_editor_{selected_file}",
            )

            col_save, col_dl = st.columns([1, 1])
            with col_save:
                if st.button("💾 Save Updated CSV", type="primary"):
                    ok, msg = save_csv_safe(edited_table, full_path)
                    if ok:
                        st.success(msg)
                        st.rerun()
                    else:
                        st.error(msg)
            with col_dl:
                st.download_button(
                    label="⬇️ Download CSV Backup",
                    data=edited_table.to_csv(index=False).encode("utf-8"),
                    file_name=selected_file,
                    mime="text/csv",
                )

    st.markdown("---")
    st.subheader("Upload / Replace a CSV File")
    uploaded = st.file_uploader("Upload CSV to save into `data/`", type=["csv"])
    if uploaded is not None:
        target_name = st.text_input("Target filename in `data/`", value=uploaded.name)
        if st.button("Upload & Save to data/"):
            try:
                up_df = pd.read_csv(uploaded)
                save_path = os.path.join(DATA_DIR, os.path.basename(target_name.strip() or uploaded.name))
                ok, msg = save_csv_safe(up_df, save_path)
                if ok:
                    st.success(msg)
                    st.rerun()
                else:
                    st.error(msg)
            except Exception as exc:
                st.error(f"Invalid CSV upload: {exc}")


# ==============================================================================
# MAIN APPLICATION & SIDEBAR NAVIGATION
# ==============================================================================
def main():
    datasets = load_all_datasets()

    with st.sidebar:
        st.markdown("## 🎓 MY ENGINEERING DEGREE OS")
        st.caption("B.E. / B.Tech Degree Manager • Sem 1–8")
        st.markdown("---")

        page = st.radio("Navigation", NAV_ITEMS, label_visibility="collapsed")

        st.markdown("---")
        loaded_cnt = sum(1 for v in datasets.values() if v["exists"])
        st.caption(f"📂 Data Folder: `{DATA_DIR}/` ({loaded_cnt}/{len(CSV_SPECS)} core CSVs)")

        if st.button("🔄 Refresh CSV Data", use_container_width=True):
            st.rerun()

    if page == "Dashboard":
        page_dashboard(datasets)
    elif page == "Semesters 1-8":
        page_semesters(datasets)
    elif page == "Courses & Syllabus":
        page_courses(datasets)
    elif page == "University Syllabus":
        page_university_syllabus(datasets)
    elif page == "Academic / Leave Calendar":
        page_calendar(datasets)
    elif page == "Internal Assessments":
        page_assessments(datasets)
    elif page == "Status Tracker":
        page_status_tracker(datasets)
    elif page == "Scorecard":
        page_scorecard(datasets)
    elif page == "Plan & Checklist":
        page_plan_checklist(datasets)
    elif page == "Ask Degree AI":
        page_ask_degree_ai(datasets)
    elif page == "Data Admin":
        page_data_admin(datasets)


if __name__ == "__main__":
    main()