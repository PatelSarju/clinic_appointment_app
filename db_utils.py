import hmac
import json
import secrets
# Imports Python's built-in datetime for generating time slot intervals
from datetime import datetime, time, timedelta
# Imports Python's built-in hashlib to securely hash admin passwords (no pip install needed)
import hashlib
# Imports re to sanitize clinic_id slugs (e.g., "Dr. Mehta Clinic" -> "mehta")
import re
# Imports Python's built-in SQLite library (no pip install needed)
import sqlite3
# Imports typing helpers to clearly label what our functions accept and return
from typing import Any, Dict, List, Optional
# Imports zoneinfo so slot filtering and expiry checks use IST instead of server UTC time
from zoneinfo import ZoneInfo

# Sets the filename for our local database (SQLite creates this file automatically)
DB_PATH = "clinic.db"

# Clinic timezone (India Standard Time)
CLINIC_TZ = ZoneInfo("Asia/Kolkata")

# Default morning & evening start/end times (24-hour HH:MM format) and slot interval
DEFAULT_MORNING_START = "10:00"
DEFAULT_MORNING_END = "13:00"
DEFAULT_EVENING_START = "16:00"
DEFAULT_EVENING_END = "19:00"
DEFAULT_SLOT_INTERVAL = 30

# Ordered list of days of the week
WEEKDAYS: List[str] = [
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
]

# Default branch-based pricing plans
DEFAULT_PLAN_NAME = "Basic (1 Branch - ₹2,500/yr)"
DEFAULT_MAX_BRANCHES = 1

SUBSCRIPTION_PLANS: Dict[str, int] = {
    "Basic (1 Branch - ₹2,500/yr)": 1,
    "Standard (2 Branches - ₹5,000/yr)": 2,
    "Pro (3 Branches - ₹7,500/yr)": 3,
    "Enterprise (5 Branches - ₹12,500/yr)": 5,
    "Unlimited Branches (₹35,000 / 5 yrs)": 999,
}

# Duration in days for each plan (5 years = 1825 days)
PLAN_DURATIONS: Dict[str, int] = {
    "Basic (1 Branch - ₹2,500/yr)": 365,
    "Standard (2 Branches - ₹5,000/yr)": 365,
    "Pro (3 Branches - ₹7,500/yr)": 365,
    "Enterprise (5 Branches - ₹12,500/yr)": 365,
    "Unlimited Branches (₹35,000 / 5 yrs)": 1825,
}


# Helper to return the weekday name (e.g., "Monday") for a YYYY-MM-DD date string
def get_weekday_name(date_str: str) -> str:
    try:
        return datetime.strptime(date_str.strip(), "%Y-%m-%d").strftime("%A")
    except ValueError:
        return ""


# Helper to check if a YYYY-MM-DD date string falls on a Sunday
def is_sunday(date_str: str) -> bool:
    return get_weekday_name(date_str) == "Sunday"


# Helper to build a default 7-day schedule dict (Mon–Sat open, Sun closed)
def default_weekly_schedule(
    morning_start: str = DEFAULT_MORNING_START,
    morning_end: str = DEFAULT_MORNING_END,
    evening_start: str = DEFAULT_EVENING_START,
    evening_end: str = DEFAULT_EVENING_END,
    is_closed_sunday: bool = True,
    sunday_morning_start: str = "",
    sunday_morning_end: str = "",
    sunday_evening_start: str = "",
    sunday_evening_end: str = "",
) -> Dict[str, Dict[str, Any]]:
    schedule: Dict[str, Dict[str, Any]] = {}
    for day in WEEKDAYS:
        if day == "Sunday":
            sm_open = bool(sunday_morning_start and sunday_morning_end)
            se_open = bool(sunday_evening_start and sunday_evening_end)
            schedule[day] = {
                "is_closed": bool(is_closed_sunday),
                "morning_open": sm_open if not is_closed_sunday else False,
                "morning_start": sunday_morning_start if sm_open else DEFAULT_MORNING_START,
                "morning_end": sunday_morning_end if sm_open else DEFAULT_MORNING_END,
                "evening_open": se_open if not is_closed_sunday else False,
                "evening_start": sunday_evening_start if se_open else DEFAULT_EVENING_START,
                "evening_end": sunday_evening_end if se_open else DEFAULT_EVENING_END,
            }
        else:
            m_open = bool(morning_start and morning_end)
            e_open = bool(evening_start and evening_end)
            schedule[day] = {
                "is_closed": not (m_open or e_open),
                "morning_open": m_open,
                "morning_start": morning_start if m_open else DEFAULT_MORNING_START,
                "morning_end": morning_end if m_open else DEFAULT_MORNING_END,
                "evening_open": e_open,
                "evening_start": evening_start if e_open else DEFAULT_EVENING_START,
                "evening_end": evening_end if e_open else DEFAULT_EVENING_END,
            }
    return schedule


# Helper to safely parse a branch's weekly_schedule_json (falls back to legacy columns)
def parse_weekly_schedule(branch: Optional[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    if not branch:
        return default_weekly_schedule()

    raw_json = (branch.get("weekly_schedule_json") or "").strip()
    if raw_json:
        try:
            parsed = json.loads(raw_json)
            if isinstance(parsed, dict) and all(day in parsed for day in WEEKDAYS):
                return parsed
        except (ValueError, TypeError):
            pass

    return default_weekly_schedule(
        morning_start=branch.get("morning_start") or DEFAULT_MORNING_START,
        morning_end=branch.get("morning_end") or DEFAULT_MORNING_END,
        evening_start=branch.get("evening_start") or DEFAULT_EVENING_START,
        evening_end=branch.get("evening_end") or DEFAULT_EVENING_END,
        is_closed_sunday=bool(branch.get("is_closed_sunday", 1)),
        sunday_morning_start=branch.get("sunday_morning_start") or "",
        sunday_morning_end=branch.get("sunday_morning_end") or "",
        sunday_evening_start=branch.get("sunday_evening_start") or "",
        sunday_evening_end=branch.get("sunday_evening_end") or "",
    )


# Helper to convert a clinic ID input into a clean lowercase URL-safe slug
def _clean_slug(raw_id: str) -> str:
    slug = re.sub(r"[^a-z0-9_-]", "", raw_id.strip().lower().replace(" ", "-"))
    return slug


# Helper to return today's date string in IST (YYYY-MM-DD)
def _today_ist_str() -> str:
    return datetime.now(CLINIC_TZ).strftime("%Y-%m-%d")


# Helper to calculate expiry date (+365 days by default from activation date)
def _calc_expiry_date(activation_date_str: str, days: int = 365) -> str:
    act_dt = datetime.strptime(activation_date_str.strip(), "%Y-%m-%d")
    return (act_dt + timedelta(days=days)).strftime("%Y-%m-%d")


# Generates a list of time slot strings between start_str and end_str at custom minute intervals
def generate_time_slots(
    start_str: str,
    end_str: str,
    interval_minutes: int = DEFAULT_SLOT_INTERVAL,
) -> List[str]:
    if not start_str or not end_str:
        return []
    try:
        step = max(5, min(120, int(interval_minutes or DEFAULT_SLOT_INTERVAL)))
        start_dt = datetime.strptime(start_str.strip(), "%H:%M")
        end_dt = datetime.strptime(end_str.strip(), "%H:%M")
    except (ValueError, TypeError):
        return []

    if end_dt < start_dt:
        return []

    slots: List[str] = []
    current = start_dt
    while current <= end_dt:
        slots.append(current.strftime("%I:%M %p"))
        current += timedelta(minutes=step)
    return slots


# Helper to convert HH:MM string to a datetime.time object for st.time_input
def str_to_time(time_str: str, fallback: str = "10:00") -> time:
    try:
        return datetime.strptime((time_str or fallback).strip(), "%H:%M").time()
    except ValueError:
        return datetime.strptime(fallback, "%H:%M").time()


# Helper to format a 24-hour HH:MM range into a readable string (e.g., "04:00 PM – 07:00 PM")
def format_time_range(start_str: str, end_str: str) -> str:
    if not start_str or not end_str:
        return "Not set"
    try:
        s = datetime.strptime(start_str.strip(), "%H:%M").strftime("%I:%M %p")
        e = datetime.strptime(end_str.strip(), "%H:%M").strftime("%I:%M %p")
        return f"{s} – {e}"
    except ValueError:
        return "Not set"


# Converts a plain-text password into a SHA-256 hash so it is never stored in plain text
def _hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


# Defines a helper function to open a connection to clinic.db
def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


# Creates multi-tenant tables: 'clinics', 'patients', 'appointments', 'branches', and 'app_settings'
def init_db() -> None:
    today_str = _today_ist_str()
    default_expiry = _calc_expiry_date(today_str, 365)

    with get_connection() as conn:
        # 1. Clinics table (includes subscription status, expiry, plan_name, and max_branches)
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS clinics (
                clinic_id TEXT PRIMARY KEY,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                clinic_name TEXT NOT NULL,
                doctor_name TEXT NOT NULL,
                tagline TEXT NOT NULL,
                logo_emoji TEXT DEFAULT '🏥',
                logo_path TEXT DEFAULT '',
                contact_number TEXT DEFAULT '',
                morning_start TEXT DEFAULT '10:00',
                morning_end TEXT DEFAULT '13:00',
                evening_start TEXT DEFAULT '16:00',
                evening_end TEXT DEFAULT '19:00',
                gdrive_folder_url TEXT DEFAULT '',
                is_active INTEGER DEFAULT 1,
                activation_date TEXT DEFAULT '',
                subscription_end TEXT DEFAULT '',
                plan_name TEXT DEFAULT 'Basic (1 Branch - ₹2,500/yr)',
                max_branches INTEGER DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

        # Safe migrations for existing clinic.db files (clinics table)
        clinic_cols = [
            row["name"] for row in conn.execute("PRAGMA table_info(clinics)").fetchall()
        ]
        if "is_active" not in clinic_cols:
            conn.execute("ALTER TABLE clinics ADD COLUMN is_active INTEGER DEFAULT 1")
        if "activation_date" not in clinic_cols:
            conn.execute("ALTER TABLE clinics ADD COLUMN activation_date TEXT DEFAULT ''")
            conn.execute(
                "UPDATE clinics SET activation_date = ? WHERE activation_date = '' OR activation_date IS NULL",
                (today_str,),
            )
        if "subscription_end" not in clinic_cols:
            conn.execute("ALTER TABLE clinics ADD COLUMN subscription_end TEXT DEFAULT ''")
            conn.execute(
                "UPDATE clinics SET subscription_end = ? WHERE subscription_end = '' OR subscription_end IS NULL",
                (default_expiry,),
            )
        if "plan_name" not in clinic_cols:
            conn.execute(
                "ALTER TABLE clinics ADD COLUMN plan_name TEXT DEFAULT 'Basic (1 Branch - ₹2,500/yr)'"
            )
        if "max_branches" not in clinic_cols:
            conn.execute("ALTER TABLE clinics ADD COLUMN max_branches INTEGER DEFAULT 1")

        # 2. Patients table (scoped by clinic_id)
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS patients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                clinic_id TEXT NOT NULL,
                patient_id TEXT NOT NULL,
                patient_name TEXT NOT NULL,
                age INTEGER NOT NULL,
                phone TEXT NOT NULL,
                doc_url TEXT DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(clinic_id, patient_id),
                FOREIGN KEY (clinic_id) REFERENCES clinics(clinic_id)
            )
            """
        )

        # 3. Appointments table (scoped by clinic_id)
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS appointments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                clinic_id TEXT NOT NULL,
                patient_id TEXT NOT NULL,
                patient_name TEXT NOT NULL,
                age INTEGER NOT NULL,
                phone TEXT NOT NULL,
                reason TEXT NOT NULL,
                appt_date TEXT NOT NULL,
                time_slot TEXT NOT NULL,
                branch_name TEXT DEFAULT 'Main Clinic',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(clinic_id, appt_date, time_slot, branch_name),
                FOREIGN KEY (clinic_id) REFERENCES clinics(clinic_id)
            )
            """
        )

        # 4. Branches table (scoped by clinic_id, includes 7-day schedule & custom slot interval)
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS branches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                clinic_id TEXT NOT NULL,
                branch_name TEXT NOT NULL,
                address TEXT NOT NULL,
                phone TEXT DEFAULT '',
                morning_start TEXT DEFAULT '10:00',
                morning_end TEXT DEFAULT '13:00',
                evening_start TEXT DEFAULT '16:00',
                evening_end TEXT DEFAULT '19:00',
                is_closed_sunday INTEGER DEFAULT 1,
                sunday_morning_start TEXT DEFAULT '',
                sunday_morning_end TEXT DEFAULT '',
                sunday_evening_start TEXT DEFAULT '',
                sunday_evening_end TEXT DEFAULT '',
                slot_interval_minutes INTEGER DEFAULT 30,
                weekly_schedule_json TEXT DEFAULT '',
                FOREIGN KEY (clinic_id) REFERENCES clinics(clinic_id)
            )
            """
        )

        # Safe migrations for existing clinic.db files (branches table)
        branch_cols = {
            row["name"] for row in conn.execute("PRAGMA table_info(branches)").fetchall()
        }
        branch_migrations = [
            ("is_closed_sunday", "INTEGER DEFAULT 1"),
            ("sunday_morning_start", "TEXT DEFAULT ''"),
            ("sunday_morning_end", "TEXT DEFAULT ''"),
            ("sunday_evening_start", "TEXT DEFAULT ''"),
            ("sunday_evening_end", "TEXT DEFAULT ''"),
            ("slot_interval_minutes", "INTEGER DEFAULT 30"),
            ("weekly_schedule_json", "TEXT DEFAULT ''"),
        ]
        for col_name, col_def in branch_migrations:
            if col_name not in branch_cols:
                conn.execute(f"ALTER TABLE branches ADD COLUMN {col_name} {col_def}")

        # 5. App-wide settings table (stores the rotatable registration password/code)
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS app_settings (
                setting_key TEXT PRIMARY KEY,
                setting_value TEXT NOT NULL
            )
            """
        )
        # Seed a random initial registration code if none exists yet
        reg_row = conn.execute(
            "SELECT setting_value FROM app_settings WHERE setting_key = 'registration_code'"
        ).fetchone()
        if not reg_row:
            default_code = f"REG-{secrets.randbelow(9000) + 1000}"
            conn.execute(
                "INSERT INTO app_settings (setting_key, setting_value) VALUES ('registration_code', ?)",
                (default_code,),
            )

        conn.commit()


# --- Subscription Status, Plans & Owner Panel Helpers ---

def get_all_clinics() -> List[Dict[str, Any]]:
    """Returns all registered clinics with their plan, status, and dates (for Owner Panel)."""
    init_db()
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT clinic_id, clinic_name, doctor_name, username, contact_number,
                   is_active, activation_date, subscription_end,
                   plan_name, max_branches, created_at
            FROM clinics
            ORDER BY created_at DESC
            """
        ).fetchall()
    return [dict(row) for row in rows]


def is_clinic_active(clinic_id: str) -> bool:
    """Returns True only if the clinic exists, is_active=1, and today <= subscription_end."""
    settings = get_clinic_settings(clinic_id)
    if not settings:
        return False
    if not settings.get("is_active", 1):
        return False
    sub_end = (settings.get("subscription_end") or "").strip()
    if sub_end:
        if _today_ist_str() > sub_end:
            return False
    return True


def set_clinic_subscription(
    clinic_id: str,
    is_active: int,
    activation_date: Optional[str] = None,
    subscription_end: Optional[str] = None,
) -> Dict[str, Any]:
    """Manually block/unblock a clinic or set custom activation/expiry dates."""
    init_db()
    clean_cid = _clean_slug(clinic_id)
    act_date = (activation_date or _today_ist_str()).strip()
    exp_date = (subscription_end or _calc_expiry_date(act_date, 365)).strip()

    with get_connection() as conn:
        cursor = conn.execute(
            """
            UPDATE clinics
            SET is_active = ?, activation_date = ?, subscription_end = ?
            WHERE clinic_id = ?
            """,
            (int(is_active), act_date, exp_date, clean_cid),
        )
        conn.commit()
    if cursor.rowcount == 0:
        return {"success": False, "message": f"Clinic '{clean_cid}' not found."}
    return {
        "success": True,
        "message": f"Clinic '{clean_cid}' updated (active={int(is_active)}, expires={exp_date}).",
    }


def renew_clinic_subscription(clinic_id: str, days: int = 365) -> Dict[str, Any]:
    """Reactivates a clinic for the given duration (365 or 1825 days) from today (IST)."""
    today_str = _today_ist_str()
    new_expiry = _calc_expiry_date(today_str, days)
    return set_clinic_subscription(
        clinic_id,
        is_active=1,
        activation_date=today_str,
        subscription_end=new_expiry,
    )


def update_clinic_plan(clinic_id: str, plan_name: str, max_branches: int) -> Dict[str, Any]:
    """Updates a clinic's subscription plan and branch limit (for Owner Panel)."""
    init_db()
    clean_cid = _clean_slug(clinic_id)
    with get_connection() as conn:
        cursor = conn.execute(
            "UPDATE clinics SET plan_name = ?, max_branches = ? WHERE clinic_id = ?",
            (plan_name.strip(), int(max_branches), clean_cid),
        )
        conn.commit()
    if cursor.rowcount == 0:
        return {"success": False, "message": f"Clinic '{clean_cid}' not found."}
    return {
        "success": True,
        "message": f"Updated '{clean_cid}' to {plan_name} (max {int(max_branches)} branch(es)).",
    }


def delete_clinic(clinic_id: str) -> Dict[str, Any]:
    """Permanently deletes a clinic and all its appointments, patients, and branches."""
    init_db()
    clean_cid = _clean_slug(clinic_id)
    with get_connection() as conn:
        conn.execute("DELETE FROM appointments WHERE clinic_id = ?", (clean_cid,))
        conn.execute("DELETE FROM patients WHERE clinic_id = ?", (clean_cid,))
        conn.execute("DELETE FROM branches WHERE clinic_id = ?", (clean_cid,))
        cursor = conn.execute("DELETE FROM clinics WHERE clinic_id = ?", (clean_cid,))
        conn.commit()
    if cursor.rowcount == 0:
        return {"success": False, "message": f"Clinic '{clean_cid}' not found."}
    return {
        "success": True,
        "message": f"Clinic '{clean_cid}' and all its data have been permanently removed.",
    }


# --- Registration Access Code Helpers (for /?panel=new_clinic) ---

def get_registration_code() -> str:
    """Returns the current registration access code stored in SQLite."""
    init_db()
    with get_connection() as conn:
        row = conn.execute(
            "SELECT setting_value FROM app_settings WHERE setting_key = 'registration_code'"
        ).fetchone()
    return row["setting_value"] if row else ""


def set_registration_code(new_code: str) -> Dict[str, Any]:
    """Updates the registration access code for /?panel=new_clinic."""
    init_db()
    clean_code = new_code.strip()
    if len(clean_code) < 4:
        return {
            "success": False,
            "message": "Registration code must be at least 4 characters.",
        }
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO app_settings (setting_key, setting_value)
            VALUES ('registration_code', ?)
            ON CONFLICT(setting_key) DO UPDATE SET setting_value = excluded.setting_value
            """,
            (clean_code,),
        )
        conn.commit()
    return {
        "success": True,
        "code": clean_code,
        "message": f"Registration access code updated to `{clean_code}`!",
    }


def verify_registration_code(entered_code: str) -> bool:
    """Constant-time check of the entered registration code."""
    expected = get_registration_code()
    if not expected or not entered_code:
        return False
    return hmac.compare_digest(entered_code.strip(), expected)


# --- Clinic Account / Multi-Tenant Auth & Settings ---

def register_clinic(
    clinic_id: str,
    username: str,
    password: str,
    clinic_name: str,
    doctor_name: str,
    contact_number: str = "",
    plan_name: str = DEFAULT_PLAN_NAME,
) -> Dict[str, Any]:
    init_db()
    clean_cid = _clean_slug(clinic_id)
    clean_user = username.strip().lower()

    if not clean_cid or len(clean_cid) < 3:
        return {"success": False, "message": "Clinic ID must be at least 3 letters/numbers (e.g., 'mehta')."}
    if not clean_user or len(clean_user) < 3:
        return {"success": False, "message": "Username must be at least 3 characters."}
    if len(password.strip()) < 4:
        return {"success": False, "message": "Password must be at least 4 characters."}
    if not clinic_name.strip() or not doctor_name.strip():
        return {"success": False, "message": "Clinic Name and Doctor Name are required."}
    if not contact_number.strip():
        return {"success": False, "message": "Contact Number is required."}

    # Look up branch limit and duration from the selected plan
    chosen_plan = plan_name if plan_name in SUBSCRIPTION_PLANS else DEFAULT_PLAN_NAME
    max_branches = SUBSCRIPTION_PLANS[chosen_plan]
    duration_days = PLAN_DURATIONS.get(chosen_plan, 365)

    act_date = _today_ist_str()
    exp_date = _calc_expiry_date(act_date, duration_days)

    with get_connection() as conn:
        try:
            conn.execute(
                """
                INSERT INTO clinics (
                    clinic_id, username, password_hash, clinic_name, doctor_name,
                    tagline, contact_number, is_active, activation_date, subscription_end,
                    plan_name, max_branches
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    clean_cid,
                    clean_user,
                    _hash_password(password.strip()),
                    clinic_name.strip(),
                    doctor_name.strip(),
                    "Gentle, Personalized Healthcare & Online Appointment Booking",
                    contact_number.strip(),
                    1,
                    act_date,
                    exp_date,
                    chosen_plan,
                    max_branches,
                ),
            )
            conn.commit()
            return {
                "success": True,
                "clinic_id": clean_cid,
                "message": (
                    f"Clinic '{clinic_name.strip()}' registered on **{chosen_plan}**! "
                    f"Active from {act_date} to {exp_date}. Share link: ?clinic={clean_cid}"
                ),
            }
        except sqlite3.IntegrityError:
            return {
                "success": False,
                "message": "That Clinic ID or Username is already taken. Please choose another.",
            }


def authenticate_doctor(username: str, password: str) -> Optional[Dict[str, Any]]:
    init_db()
    clean_user = username.strip().lower()
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM clinics WHERE username = ?",
            (clean_user,),
        ).fetchone()
    if row and _hash_password(password) == row["password_hash"]:
        return dict(row)
    return None


def get_clinic_settings(clinic_id: str) -> Optional[Dict[str, Any]]:
    init_db()
    clean_cid = _clean_slug(clinic_id)
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM clinics WHERE clinic_id = ?",
            (clean_cid,),
        ).fetchone()
    return dict(row) if row else None


def update_clinic_settings(
    clinic_id: str,
    clinic_name: str,
    doctor_name: str,
    tagline: str,
    logo_emoji: str,
    contact_number: str,
    morning_start: str,
    morning_end: str,
    evening_start: str,
    evening_end: str,
    gdrive_folder_url: str,
    logo_path: Optional[str] = None,
) -> Dict[str, Any]:
    init_db()
    clean_cid = _clean_slug(clinic_id)
    m_slots = generate_time_slots(morning_start, morning_end)
    e_slots = generate_time_slots(evening_start, evening_end)
    if not m_slots and not e_slots:
        return {
            "success": False,
            "message": "Invalid time range. Make sure end time is after start time.",
        }

    with get_connection() as conn:
        if logo_path is not None:
            conn.execute(
                """
                UPDATE clinics
                SET clinic_name = ?, doctor_name = ?, tagline = ?, logo_emoji = ?,
                    logo_path = ?, contact_number = ?, morning_start = ?, morning_end = ?,
                    evening_start = ?, evening_end = ?, gdrive_folder_url = ?
                WHERE clinic_id = ?
                """,
                (
                    clinic_name.strip(),
                    doctor_name.strip(),
                    tagline.strip(),
                    logo_emoji.strip() or "🏥",
                    logo_path,
                    contact_number.strip(),
                    morning_start.strip(),
                    morning_end.strip(),
                    evening_start.strip(),
                    evening_end.strip(),
                    gdrive_folder_url.strip(),
                    clean_cid,
                ),
            )
        else:
            conn.execute(
                """
                UPDATE clinics
                SET clinic_name = ?, doctor_name = ?, tagline = ?, logo_emoji = ?,
                    contact_number = ?, morning_start = ?, morning_end = ?,
                    evening_start = ?, evening_end = ?, gdrive_folder_url = ?
                WHERE clinic_id = ?
                """,
                (
                    clinic_name.strip(),
                    doctor_name.strip(),
                    tagline.strip(),
                    logo_emoji.strip() or "🏥",
                    contact_number.strip(),
                    morning_start.strip(),
                    morning_end.strip(),
                    evening_start.strip(),
                    evening_end.strip(),
                    gdrive_folder_url.strip(),
                    clean_cid,
                ),
            )
        conn.commit()
    return {
        "success": True,
        "message": "Clinic settings updated successfully!",
    }


def update_admin_password(
    clinic_id: str,
    current_password: str,
    new_password: str,
) -> Dict[str, Any]:
    init_db()
    clean_cid = _clean_slug(clinic_id)
    with get_connection() as conn:
        row = conn.execute(
            "SELECT password_hash FROM clinics WHERE clinic_id = ?",
            (clean_cid,),
        ).fetchone()
        if not row or _hash_password(current_password) != row["password_hash"]:
            return {
                "success": False,
                "message": "Current password is incorrect. Password was not updated.",
            }
        if len(new_password.strip()) < 4:
            return {
                "success": False,
                "message": "New password must be at least 4 characters long.",
            }
        conn.execute(
            "UPDATE clinics SET password_hash = ? WHERE clinic_id = ?",
            (_hash_password(new_password.strip()), clean_cid),
        )
        conn.commit()
    return {
        "success": True,
        "message": "Password updated successfully!",
    }


# --- Branch Management (Scoped by clinic_id + Plan Limit + 7-Day Schedule + Slot Interval) ---

def get_branches(clinic_id: str) -> List[Dict[str, Any]]:
    init_db()
    clean_cid = _clean_slug(clinic_id)
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM branches WHERE clinic_id = ? ORDER BY id",
            (clean_cid,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_branch_by_name(clinic_id: str, branch_name: str) -> Optional[Dict[str, Any]]:
    init_db()
    clean_cid = _clean_slug(clinic_id)
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM branches WHERE clinic_id = ? AND branch_name = ?",
            (clean_cid, branch_name.strip()),
        ).fetchone()
    return dict(row) if row else None


def is_branch_closed_on_date(
    clinic_id: str,
    date_str: str,
    branch_name: Optional[str] = None,
) -> bool:
    """Returns True if the branch is closed on the weekday of date_str."""
    day_name = get_weekday_name(date_str)
    if not day_name:
        return True

    if branch_name and branch_name.strip() and branch_name != "Main Clinic":
        branch = get_branch_by_name(clinic_id, branch_name)
        if branch:
            schedule = parse_weekly_schedule(branch)
            day_cfg = schedule.get(day_name, {})
            if bool(day_cfg.get("is_closed", True)):
                return True
            has_m = bool(day_cfg.get("morning_open") and day_cfg.get("morning_start") and day_cfg.get("morning_end"))
            has_e = bool(day_cfg.get("evening_open") and day_cfg.get("evening_start") and day_cfg.get("evening_end"))
            return not (has_m or has_e)

    # Fallback when no branch rows exist: closed only on Sunday
    return day_name == "Sunday"


def is_branch_closed_on_sunday(clinic_id: str, branch_name: Optional[str] = None) -> bool:
    """Legacy helper retained for compatibility."""
    if branch_name and branch_name.strip() and branch_name != "Main Clinic":
        branch = get_branch_by_name(clinic_id, branch_name)
        if branch:
            schedule = parse_weekly_schedule(branch)
            return bool(schedule.get("Sunday", {}).get("is_closed", True))
    return True


def _validate_weekly_schedule(
    weekly_schedule: Dict[str, Dict[str, Any]],
    interval_minutes: int,
) -> Optional[str]:
    """Validates interval and per-day time ranges. Returns error message string or None."""
    try:
        iv = int(interval_minutes)
        if iv < 5 or iv > 120:
            return "Slot interval must be between 5 and 120 minutes."
    except (ValueError, TypeError):
        return "Please enter a valid number of minutes for the slot interval."

    any_open_slot = False
    for day in WEEKDAYS:
        cfg = weekly_schedule.get(day, {})
        if bool(cfg.get("is_closed", False)):
            continue
        m_open = bool(cfg.get("morning_open", False))
        e_open = bool(cfg.get("evening_open", False))
        if m_open:
            m_slots = generate_time_slots(
                cfg.get("morning_start", ""),
                cfg.get("morning_end", ""),
                interval_minutes=iv,
            )
            if not m_slots:
                return f"Invalid Morning time range on {day}. End time must be after start time."
            any_open_slot = True
        if e_open:
            e_slots = generate_time_slots(
                cfg.get("evening_start", ""),
                cfg.get("evening_end", ""),
                interval_minutes=iv,
            )
            if not e_slots:
                return f"Invalid Evening time range on {day}. End time must be after start time."
            any_open_slot = True

    if not any_open_slot:
        return "Please keep at least one day and session (Morning or Evening) open."
    return None


def add_branch(
    clinic_id: str,
    branch_name: str,
    address: str,
    phone: str = "",
    morning_start: str = DEFAULT_MORNING_START,
    morning_end: str = DEFAULT_MORNING_END,
    evening_start: str = DEFAULT_EVENING_START,
    evening_end: str = DEFAULT_EVENING_END,
    is_closed_sunday: int = 1,
    sunday_morning_start: str = "",
    sunday_morning_end: str = "",
    sunday_evening_start: str = "",
    sunday_evening_end: str = "",
    slot_interval_minutes: int = DEFAULT_SLOT_INTERVAL,
    weekly_schedule: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    init_db()
    clean_cid = _clean_slug(clinic_id)
    if not branch_name.strip() or not address.strip():
        return {"success": False, "message": "Branch name and address are required."}

    # Enforce plan branch limit on the backend
    settings = get_clinic_settings(clean_cid)
    max_allowed = int(settings.get("max_branches", DEFAULT_MAX_BRANCHES)) if settings else DEFAULT_MAX_BRANCHES
    current_count = len(get_branches(clean_cid))
    if current_count >= max_allowed:
        return {
            "success": False,
            "message": (
                f"Branch limit reached! Your current plan allows up to {max_allowed} branch(es). "
                "Please upgrade your plan to add another branch."
            ),
        }

    final_schedule = weekly_schedule or default_weekly_schedule(
        morning_start=morning_start,
        morning_end=morning_end,
        evening_start=evening_start,
        evening_end=evening_end,
        is_closed_sunday=bool(is_closed_sunday),
        sunday_morning_start=sunday_morning_start,
        sunday_morning_end=sunday_morning_end,
        sunday_evening_start=sunday_evening_start,
        sunday_evening_end=sunday_evening_end,
    )

    err = _validate_weekly_schedule(final_schedule, slot_interval_minutes)
    if err:
        return {"success": False, "message": err}

    mon_cfg = final_schedule.get("Monday", {})
    sun_cfg = final_schedule.get("Sunday", {})
    clean_interval = int(slot_interval_minutes)

    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO branches (
                clinic_id, branch_name, address, phone,
                morning_start, morning_end, evening_start, evening_end,
                is_closed_sunday, sunday_morning_start, sunday_morning_end,
                sunday_evening_start, sunday_evening_end,
                slot_interval_minutes, weekly_schedule_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                clean_cid,
                branch_name.strip(),
                address.strip(),
                phone.strip(),
                mon_cfg.get("morning_start", "") if (not mon_cfg.get("is_closed") and mon_cfg.get("morning_open")) else "",
                mon_cfg.get("morning_end", "") if (not mon_cfg.get("is_closed") and mon_cfg.get("morning_open")) else "",
                mon_cfg.get("evening_start", "") if (not mon_cfg.get("is_closed") and mon_cfg.get("evening_open")) else "",
                mon_cfg.get("evening_end", "") if (not mon_cfg.get("is_closed") and mon_cfg.get("evening_open")) else "",
                1 if sun_cfg.get("is_closed", True) else 0,
                sun_cfg.get("morning_start", "") if (not sun_cfg.get("is_closed") and sun_cfg.get("morning_open")) else "",
                sun_cfg.get("morning_end", "") if (not sun_cfg.get("is_closed") and sun_cfg.get("morning_open")) else "",
                sun_cfg.get("evening_start", "") if (not sun_cfg.get("is_closed") and sun_cfg.get("evening_open")) else "",
                sun_cfg.get("evening_end", "") if (not sun_cfg.get("is_closed") and sun_cfg.get("evening_open")) else "",
                clean_interval,
                json.dumps(final_schedule),
            ),
        )
        conn.commit()
    return {"success": True, "message": f"Branch '{branch_name.strip()}' added."}


def update_branch(
    clinic_id: str,
    branch_id: int,
    branch_name: str,
    address: str,
    phone: str = "",
    morning_start: str = DEFAULT_MORNING_START,
    morning_end: str = DEFAULT_MORNING_END,
    evening_start: str = DEFAULT_EVENING_START,
    evening_end: str = DEFAULT_EVENING_END,
    is_closed_sunday: int = 1,
    sunday_morning_start: str = "",
    sunday_morning_end: str = "",
    sunday_evening_start: str = "",
    sunday_evening_end: str = "",
    slot_interval_minutes: int = DEFAULT_SLOT_INTERVAL,
    weekly_schedule: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    init_db()
    clean_cid = _clean_slug(clinic_id)
    if not branch_name.strip() or not address.strip():
        return {"success": False, "message": "Branch name and address are required."}

    final_schedule = weekly_schedule or default_weekly_schedule(
        morning_start=morning_start,
        morning_end=morning_end,
        evening_start=evening_start,
        evening_end=evening_end,
        is_closed_sunday=bool(is_closed_sunday),
        sunday_morning_start=sunday_morning_start,
        sunday_morning_end=sunday_morning_end,
        sunday_evening_start=sunday_evening_start,
        sunday_evening_end=sunday_evening_end,
    )

    err = _validate_weekly_schedule(final_schedule, slot_interval_minutes)
    if err:
        return {"success": False, "message": err}

    mon_cfg = final_schedule.get("Monday", {})
    sun_cfg = final_schedule.get("Sunday", {})
    clean_interval = int(slot_interval_minutes)

    with get_connection() as conn:
        cursor = conn.execute(
            """
            UPDATE branches
            SET branch_name = ?, address = ?, phone = ?,
                morning_start = ?, morning_end = ?, evening_start = ?, evening_end = ?,
                is_closed_sunday = ?, sunday_morning_start = ?, sunday_morning_end = ?,
                sunday_evening_start = ?, sunday_evening_end = ?,
                slot_interval_minutes = ?, weekly_schedule_json = ?
            WHERE id = ? AND clinic_id = ?
            """,
            (
                branch_name.strip(),
                address.strip(),
                phone.strip(),
                mon_cfg.get("morning_start", "") if (not mon_cfg.get("is_closed") and mon_cfg.get("morning_open")) else "",
                mon_cfg.get("morning_end", "") if (not mon_cfg.get("is_closed") and mon_cfg.get("morning_open")) else "",
                mon_cfg.get("evening_start", "") if (not mon_cfg.get("is_closed") and mon_cfg.get("evening_open")) else "",
                mon_cfg.get("evening_end", "") if (not mon_cfg.get("is_closed") and mon_cfg.get("evening_open")) else "",
                1 if sun_cfg.get("is_closed", True) else 0,
                sun_cfg.get("morning_start", "") if (not sun_cfg.get("is_closed") and sun_cfg.get("morning_open")) else "",
                sun_cfg.get("morning_end", "") if (not sun_cfg.get("is_closed") and sun_cfg.get("morning_open")) else "",
                sun_cfg.get("evening_start", "") if (not sun_cfg.get("is_closed") and sun_cfg.get("evening_open")) else "",
                sun_cfg.get("evening_end", "") if (not sun_cfg.get("is_closed") and sun_cfg.get("evening_open")) else "",
                clean_interval,
                json.dumps(final_schedule),
                int(branch_id),
                clean_cid,
            ),
        )
        conn.commit()
    if cursor.rowcount == 0:
        return {"success": False, "message": "Branch not found."}
    return {"success": True, "message": f"Updated '{branch_name.strip()}' successfully!"}


def delete_branch(clinic_id: str, branch_id: int) -> Dict[str, Any]:
    init_db()
    clean_cid = _clean_slug(clinic_id)
    with get_connection() as conn:
        cursor = conn.execute(
            "DELETE FROM branches WHERE id = ? AND clinic_id = ?",
            (int(branch_id), clean_cid),
        )
        conn.commit()
    if cursor.rowcount == 0:
        return {"success": False, "message": "Branch not found."}
    return {"success": True, "message": "Branch removed."}


# Returns the generated slots for a branch using that weekday's schedule and custom interval
def get_all_slots(
    clinic_id: str,
    branch_name: Optional[str] = None,
    appt_date: Optional[str] = None,
) -> List[str]:
    day_name = get_weekday_name(appt_date) if appt_date else "Monday"

    if branch_name and branch_name.strip() and branch_name != "Main Clinic":
        branch = get_branch_by_name(clinic_id, branch_name)
        if branch:
            interval = int(branch.get("slot_interval_minutes") or DEFAULT_SLOT_INTERVAL)
            schedule = parse_weekly_schedule(branch)
            day_cfg = schedule.get(day_name, {})
            if bool(day_cfg.get("is_closed", False)):
                return []
            slots: List[str] = []
            if day_cfg.get("morning_open"):
                slots.extend(
                    generate_time_slots(
                        day_cfg.get("morning_start", ""),
                        day_cfg.get("morning_end", ""),
                        interval_minutes=interval,
                    )
                )
            if day_cfg.get("evening_open"):
                slots.extend(
                    generate_time_slots(
                        day_cfg.get("evening_start", ""),
                        day_cfg.get("evening_end", ""),
                        interval_minutes=interval,
                    )
                )
            return slots

    # Fallback to clinic default hours (default clinics without branch rows are closed Sundays)
    if day_name == "Sunday":
        return []

    settings = get_clinic_settings(clinic_id)
    if not settings:
        return []
    m = generate_time_slots(settings.get("morning_start", ""), settings.get("morning_end", ""))
    e = generate_time_slots(settings.get("evening_start", ""), settings.get("evening_end", ""))
    return m + e


# --- Patient & Appointment Functions (Strictly Scoped by clinic_id) ---

def get_patient_by_id(clinic_id: str, patient_id: str) -> Optional[Dict[str, Any]]:
    init_db()
    clean_cid = _clean_slug(clinic_id)
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM patients WHERE clinic_id = ? AND patient_id = ?",
            (clean_cid, patient_id.strip().upper()),
        ).fetchone()
    return dict(row) if row else None


def update_patient_doc_url(clinic_id: str, patient_id: str, doc_url: str) -> Dict[str, Any]:
    init_db()
    clean_cid = _clean_slug(clinic_id)
    clean_pid = patient_id.strip().upper()
    clean_url = doc_url.strip()

    with get_connection() as conn:
        cursor = conn.execute(
            "UPDATE patients SET doc_url = ? WHERE clinic_id = ? AND patient_id = ?",
            (clean_url, clean_cid, clean_pid),
        )
        conn.commit()
        if cursor.rowcount == 0:
            return {"success": False, "message": f"Patient ID '{clean_pid}' not found."}
    return {"success": True, "message": f"Google Doc link saved for {clean_pid}."}


def register_new_patient(
    clinic_id: str,
    patient_name: str,
    age: int,
    phone: str,
) -> Dict[str, Any]:
    init_db()
    clean_cid = _clean_slug(clinic_id)
    clean_name = patient_name.strip()
    clean_phone = phone.strip()

    with get_connection() as conn:
        existing = conn.execute(
            """
            SELECT * FROM patients
            WHERE clinic_id = ? AND phone = ? AND LOWER(patient_name) = LOWER(?)
            """,
            (clean_cid, clean_phone, clean_name),
        ).fetchone()

        if existing:
            return {
                "success": True,
                "already_exists": True,
                "patient_id": existing["patient_id"],
                "patient_name": existing["patient_name"],
                "age": existing["age"],
                "phone": existing["phone"],
                "message": (
                    f"You are already registered! Reusing your existing "
                    f"Patient ID: {existing['patient_id']}."
                ),
            }

        row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM patients WHERE clinic_id = ?",
            (clean_cid,),
        ).fetchone()
        next_num = (row["cnt"] or 0) + 1
        new_patient_id = f"PAT{next_num:03d}"

        while conn.execute(
            "SELECT 1 FROM patients WHERE clinic_id = ? AND patient_id = ?",
            (clean_cid, new_patient_id),
        ).fetchone():
            next_num += 1
            new_patient_id = f"PAT{next_num:03d}"

        conn.execute(
            """
            INSERT INTO patients (clinic_id, patient_id, patient_name, age, phone)
            VALUES (?, ?, ?, ?, ?)
            """,
            (clean_cid, new_patient_id, clean_name, int(age), clean_phone),
        )
        conn.commit()

    return {
        "success": True,
        "already_exists": False,
        "patient_id": new_patient_id,
        "patient_name": clean_name,
        "age": int(age),
        "phone": clean_phone,
        "message": f"Registered as new patient! Your Patient ID is {new_patient_id}.",
    }


def get_available_slots(
    clinic_id: str,
    appt_date: str,
    branch_name: str = "Main Clinic",
) -> List[str]:
    init_db()
    clean_cid = _clean_slug(clinic_id)
    clean_date = appt_date.strip()
    clean_branch = branch_name.strip()

    if is_branch_closed_on_date(clean_cid, clean_date, clean_branch):
        return []

    active_slots = get_all_slots(clean_cid, clean_branch, appt_date=clean_date)
    if not active_slots:
        return []

    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT time_slot FROM appointments
            WHERE clinic_id = ? AND appt_date = ? AND branch_name = ?
            """,
            (clean_cid, clean_date, clean_branch),
        ).fetchall()
    booked_slots = {row["time_slot"] for row in rows}
    open_slots = [slot for slot in active_slots if slot not in booked_slots]

    now_ist = datetime.now(CLINIC_TZ)
    today_str = now_ist.strftime("%Y-%m-%d")

    if clean_date == today_str:
        now_time = now_ist.time()
        open_slots = [
            slot
            for slot in open_slots
            if datetime.strptime(slot, "%I:%M %p").time() > now_time
        ]

    return open_slots


def book_appointment(
    clinic_id: str,
    reason: str,
    appt_date: str,
    time_slot: str,
    branch_name: str = "Main Clinic",
    patient_id: Optional[str] = None,
    patient_name: Optional[str] = None,
    age: Optional[int] = None,
    phone: Optional[str] = None,
) -> Dict[str, Any]:
    init_db()
    clean_cid = _clean_slug(clinic_id)
    clean_branch = branch_name.strip() or "Main Clinic"
    day_name = get_weekday_name(appt_date)

    if is_branch_closed_on_date(clean_cid, appt_date, clean_branch):
        return {
            "success": False,
            "message": f"{clean_branch} is closed on {day_name}s. Please choose another date.",
        }

    active_slots = get_all_slots(clean_cid, clean_branch, appt_date=appt_date)
    if time_slot not in active_slots:
        return {"success": False, "message": f"Invalid slot for {clean_branch}. Choose from: {active_slots}"}

    clean_pid = (patient_id or "").strip().upper()

    if clean_pid:
        if len(clean_pid) > 6:
            return {
                "success": False,
                "message": "Patient ID must be a maximum of 6 characters (e.g., 200305 or PAT001).",
            }

        existing = get_patient_by_id(clean_cid, clean_pid)
        if existing:
            final_patient_id = existing["patient_id"]
            final_name = existing["patient_name"]
            final_age = existing["age"]
            final_phone = existing["phone"]
            is_new = False
        else:
            if not patient_name or age is None or not phone:
                return {
                    "success": False,
                    "message": (
                        f"Patient ID '{clean_pid}' is not registered yet. "
                        "Please fill in Full Name, Age, and Phone Number to create it."
                    ),
                }
            with get_connection() as conn:
                conn.execute(
                    """
                    INSERT INTO patients (clinic_id, patient_id, patient_name, age, phone)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (clean_cid, clean_pid, patient_name.strip(), int(age), phone.strip()),
                )
                conn.commit()
            final_patient_id = clean_pid
            final_name = patient_name.strip()
            final_age = int(age)
            final_phone = phone.strip()
            is_new = True
    else:
        if not patient_name or age is None or not phone:
            return {
                "success": False,
                "message": "Please provide Full Name, Age, and Phone Number.",
            }
        reg = register_new_patient(clean_cid, patient_name, int(age), phone)
        final_patient_id = reg["patient_id"]
        final_name = reg["patient_name"]
        final_age = reg["age"]
        final_phone = reg["phone"]
        is_new = not reg.get("already_exists", False)

    with get_connection() as conn:
        try:
            cursor = conn.execute(
                """
                INSERT INTO appointments (
                    clinic_id, patient_id, patient_name, age, phone,
                    reason, appt_date, time_slot, branch_name
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    clean_cid,
                    final_patient_id,
                    final_name,
                    final_age,
                    final_phone,
                    reason.strip(),
                    appt_date.strip(),
                    time_slot.strip(),
                    clean_branch,
                ),
            )
            conn.commit()
            status_note = (
                f"Registered with Patient ID: {final_patient_id}."
                if is_new
                else f"Welcome back ({final_patient_id})."
            )
            return {
                "success": True,
                "booking_id": cursor.lastrowid,
                "patient_id": final_patient_id,
                "is_new_patient": is_new,
                "message": (
                    f"Appointment confirmed for {final_name} at **{clean_branch}** on {appt_date} at {time_slot} "
                    f"(Booking ID: #{cursor.lastrowid}). {status_note}"
                ),
            }
        except sqlite3.IntegrityError:
            return {
                "success": False,
                "message": f"Sorry, {time_slot} on {appt_date} at {clean_branch} is already booked. Please pick another slot.",
            }


def get_patient_appointments(clinic_id: str, patient_id: str) -> List[Dict[str, Any]]:
    init_db()
    clean_cid = _clean_slug(clinic_id)
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM appointments
            WHERE clinic_id = ? AND patient_id = ?
            ORDER BY appt_date, time_slot
            """,
            (clean_cid, patient_id.strip().upper()),
        ).fetchall()
    return [dict(row) for row in rows]


def update_appointment(
    clinic_id: str,
    booking_id: int,
    patient_id: str,
    new_date: str,
    new_time_slot: str,
    new_branch_name: Optional[str] = None,
    new_reason: Optional[str] = None,
) -> Dict[str, Any]:
    init_db()
    clean_cid = _clean_slug(clinic_id)
    clean_pid = patient_id.strip().upper()

    with get_connection() as conn:
        existing = conn.execute(
            "SELECT * FROM appointments WHERE clinic_id = ? AND id = ? AND patient_id = ?",
            (clean_cid, int(booking_id), clean_pid),
        ).fetchone()
        if not existing:
            return {
                "success": False,
                "message": f"Booking ID #{booking_id} not found for Patient ID {clean_pid}.",
            }

        final_branch = (
            new_branch_name.strip()
            if new_branch_name and new_branch_name.strip()
            else (existing["branch_name"] or "Main Clinic")
        )
        day_name = get_weekday_name(new_date)

        if is_branch_closed_on_date(clean_cid, new_date, final_branch):
            return {
                "success": False,
                "message": f"{final_branch} is closed on {day_name}s. Please choose another date.",
            }

        active_slots = get_all_slots(clean_cid, final_branch, appt_date=new_date)
        if new_time_slot not in active_slots:
            return {"success": False, "message": f"Invalid slot for {final_branch}. Choose from: {active_slots}"}

        final_reason = (
            new_reason.strip() if new_reason and new_reason.strip() else existing["reason"]
        )

        try:
            conn.execute(
                """
                UPDATE appointments
                SET appt_date = ?, time_slot = ?, branch_name = ?, reason = ?
                WHERE clinic_id = ? AND id = ? AND patient_id = ?
                """,
                (
                    new_date.strip(),
                    new_time_slot.strip(),
                    final_branch,
                    final_reason,
                    clean_cid,
                    int(booking_id),
                    clean_pid,
                ),
            )
            conn.commit()
            return {
                "success": True,
                "message": (
                    f"Booking #{booking_id} for {clean_pid} updated to **{final_branch}** on "
                    f"{new_date} at {new_time_slot} (Reason: {final_reason})."
                ),
            }
        except sqlite3.IntegrityError:
            return {
                "success": False,
                "message": f"Sorry, {new_time_slot} on {new_date} at {final_branch} is already booked. Please pick another slot.",
            }


def delete_appointment(clinic_id: str, booking_id: int, patient_id: str) -> Dict[str, Any]:
    init_db()
    clean_cid = _clean_slug(clinic_id)
    clean_pid = patient_id.strip().upper()

    with get_connection() as conn:
        cursor = conn.execute(
            "DELETE FROM appointments WHERE clinic_id = ? AND id = ? AND patient_id = ?",
            (clean_cid, int(booking_id), clean_pid),
        )
        conn.commit()
        if cursor.rowcount == 0:
            return {
                "success": False,
                "message": f"Booking ID #{booking_id} not found for Patient ID {clean_pid}.",
            }
        return {
            "success": True,
            "message": f"Booking #{booking_id} for {clean_pid} has been cancelled and the slot is now free.",
        }


def get_all_appointments(clinic_id: str) -> List[Dict[str, Any]]:
    init_db()
    clean_cid = _clean_slug(clinic_id)
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM appointments WHERE clinic_id = ? ORDER BY appt_date, time_slot",
            (clean_cid,),
        ).fetchall()
    return [dict(row) for row in rows]





