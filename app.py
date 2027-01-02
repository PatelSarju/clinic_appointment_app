# Imports OS, hmac, and secrets helpers
import hmac
import os
import secrets
# Imports datetime and ZoneInfo so "today" always follows India Standard Time (IST)
from datetime import datetime
from zoneinfo import ZoneInfo
# Imports pandas to display tables cleanly
import pandas as pd
# Imports Streamlit to build the web interface
import streamlit as st
from dotenv import load_dotenv

# Imports all database helper functions from your db_utils.py file
from db_utils import (
    DEFAULT_EVENING_END,
    DEFAULT_EVENING_START,
    DEFAULT_MAX_BRANCHES,
    DEFAULT_MORNING_END,
    DEFAULT_MORNING_START,
    DEFAULT_SLOT_INTERVAL,
    PLAN_DURATIONS,
    SUBSCRIPTION_PLANS,
    WEEKDAYS,
    add_branch,
    authenticate_doctor,
    book_appointment,
    default_weekly_schedule,
    delete_appointment,
    delete_branch,
    delete_clinic,
    format_time_range,
    get_all_appointments,
    get_all_clinics,
    get_available_slots,
    get_branches,
    get_clinic_settings,
    get_patient_appointments,
    get_patient_by_id,
    get_registration_code,
    get_weekday_name,
    init_db,
    is_branch_closed_on_date,
    is_clinic_active,
    parse_weekly_schedule,
    register_clinic,
    renew_clinic_subscription,
    set_clinic_subscription,
    set_registration_code,
    str_to_time,
    update_admin_password,
    update_appointment,
    update_branch,
    update_clinic_plan,
    update_clinic_settings,
    update_patient_doc_url,
    verify_registration_code,
)

load_dotenv()

# Base URL used when showing newly registered doctors their full clinic portal link
APP_BASE_URL = "https://clinic-appointment-booking-app.streamlit.app"
USER_MANUAL_URL = "https://docs.google.com/document/d/15OACj6GN6w9M8siSTiQtfVWBtBGzKg1quR4c96QCLf8/edit?tab=t.0#heading=h.ukj5ixvwwamk"

# Owner contact info shown on the default landing page for clinics wanting to purchase
# OWNER_CONTACT_NAME = "Sarju Patel"
# OWNER_CONTACT_PHONE = "+91 70166 23526"
# OWNER_CONTACT_EMAIL = "sarjupatel2907@gmail.com"

# Current date in India Standard Time (IST)
today_ist = datetime.now(ZoneInfo("Asia/Kolkata")).date()

# Ensures all SQLite tables exist
init_db()

# Reads the clinic slug and panel mode from URL query parameters
url_clinic_id = st.query_params.get("clinic", "").strip()
url_panel = st.query_params.get("panel", "").strip().lower()

# Owner Panel is ONLY visible at /?panel=owner
show_owner_panel = (not url_clinic_id) and (url_panel == "owner")
# New Clinic Registration form is ONLY visible at /?panel=new_clinic
show_new_clinic_panel = (not url_clinic_id) and (url_panel == "new_clinic")

settings = get_clinic_settings(url_clinic_id) if url_clinic_id else None

active_clinic_id = settings["clinic_id"] if settings else ""
clinic_name = settings["clinic_name"] if settings else "Clinic Appointment Portal"
doctor_name = settings["doctor_name"] if settings else ""
tagline = settings["tagline"] if settings else "Multi-Clinic Online Booking & Management System"
logo_emoji = settings["logo_emoji"] if settings else "🏥"
logo_path = (settings.get("logo_path", "") or "") if settings else ""
contact_number = (settings.get("contact_number", "") or "") if settings else ""
morning_start = (settings.get("morning_start") or DEFAULT_MORNING_START) if settings else DEFAULT_MORNING_START
morning_end = (settings.get("morning_end") or DEFAULT_MORNING_END) if settings else DEFAULT_MORNING_END
evening_start = (settings.get("evening_start") or DEFAULT_EVENING_START) if settings else DEFAULT_EVENING_START
evening_end = (settings.get("evening_end") or DEFAULT_EVENING_END) if settings else DEFAULT_EVENING_END
gdrive_folder_url = (settings.get("gdrive_folder_url", "") or "") if settings else ""
sub_end = ((settings.get("subscription_end") or "").strip()) if settings else ""

is_valid_active_clinic = bool(settings and is_clinic_active(active_clinic_id))

# Sets the browser tab title, icon, and wide layout dynamically
st.set_page_config(
    page_title=clinic_name,
    page_icon=logo_emoji,
    layout="wide",
)

branches = get_branches(active_clinic_id) if is_valid_active_clinic else []
branch_names = [b["branch_name"] for b in branches]

# Applies a clean medical theme
st.markdown(
    """
    <style>
    .stApp {
        background-color: #F4F9F9;
        color: #1A3C40;
    }
    .clinic-banner {
        background: linear-gradient(135deg, #0D6E6E 0%, #1B8A7A 100%);
        color: white;
        padding: 1.4rem 2rem;
        border-radius: 14px;
        margin-bottom: 1.2rem;
        box-shadow: 0 4px 14px rgba(13, 110, 110, 0.15);
    }
    .clinic-banner h1 {
        margin: 0;
        font-size: 2rem;
        color: #FFFFFF;
    }
    .clinic-banner p {
        margin: 0.35rem 0 0 0;
        font-size: 1rem;
        color: #E0F5F2;
    }
    div.stButton > button[kind="primary"],
    div.stFormSubmitButton > button[kind="primary"] {
        background-color: #0D6E6E;
        color: white;
        border: none;
        border-radius: 8px;
        padding: 0.5rem 1.2rem;
        font-weight: 600;
    }
    div.stButton > button[kind="primary"]:hover,
    div.stFormSubmitButton > button[kind="primary"]:hover {
        background-color: #095252;
        color: white;
    }
    section[data-testid="stSidebar"] {
        background-color: #EBF5F4;
        border-right: 1px solid #CBE4E0;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# Renders the dynamic top banner
has_logo_img = bool(is_valid_active_clinic and logo_path and os.path.exists(logo_path))
if is_valid_active_clinic:
    if has_logo_img:
        bcol_logo, bcol_text = st.columns([1, 7], vertical_alignment="center")
        with bcol_logo:
            st.image(logo_path, width=95)
        with bcol_text:
            st.markdown(
                f"""
                <div class="clinic-banner" style="margin-bottom: 0;">
                    <h1>{clinic_name}</h1>
                    <p><strong>{doctor_name}</strong> &nbsp;|&nbsp; {tagline}</p>
                </div>
                """,
                unsafe_allow_html=True,
            )
        st.write("")
    else:
        st.markdown(
            f"""
            <div class="clinic-banner">
                <h1>{logo_emoji} {clinic_name}</h1>
                <p><strong>{doctor_name}</strong> &nbsp;|&nbsp; {tagline}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
else:
    st.markdown(
        """
        <div class="clinic-banner">
            <h1>🏥 Clinic Appointment Portal</h1>
            <p>Multi-Clinic Online Booking &amp; Management System</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

# Builds the sidebar dynamically for the active view
with st.sidebar:
    if is_valid_active_clinic:
        if has_logo_img:
            st.image(logo_path, width=100)
        st.markdown(f"### {logo_emoji} Clinic Info")
        st.markdown(f"**Clinic:** {clinic_name}")
        st.markdown(f"**Doctor:** {doctor_name}")
        if contact_number:
            st.markdown(f"**Contact:** {contact_number}")
        st.markdown("**Today:** " + today_ist.strftime("%d %b %Y"))

        if branches:
            st.divider()
            st.markdown("### 📍 Our Branches & Hours")
            for b in branches:
                b_interval = int(b.get("slot_interval_minutes") or DEFAULT_SLOT_INTERVAL)
                schedule = parse_weekly_schedule(b)
                lines = [f"**{b['branch_name']}**", b["address"]]
                if b.get("phone"):
                    lines.append(f"📞 {b['phone']}")
                lines.append(f"⏱️ Slot Interval: **{b_interval} min**")
                for day in WEEKDAYS:
                    short_day = day[:3]
                    d_cfg = schedule.get(day, {})
                    if bool(d_cfg.get("is_closed", True)):
                        lines.append(f"**{short_day}:** Closed")
                    else:
                        parts = []
                        if d_cfg.get("morning_open") and d_cfg.get("morning_start") and d_cfg.get("morning_end"):
                            parts.append(f"M: {format_time_range(d_cfg['morning_start'], d_cfg['morning_end'])}")
                        if d_cfg.get("evening_open") and d_cfg.get("evening_start") and d_cfg.get("evening_end"):
                            parts.append(f"E: {format_time_range(d_cfg['evening_start'], d_cfg['evening_end'])}")
                        lines.append(f"**{short_day}:** {' | '.join(parts)}" if parts else f"**{short_day}:** Closed")
                st.markdown("\n\n".join(lines))
                st.markdown("")
        else:
            st.markdown("**Closed:** Sundays")
            st.markdown(f"**Morning:** {format_time_range(morning_start, morning_end)}")
            st.markdown(f"**Evening:** {format_time_range(evening_start, evening_end)}")

        st.divider()
        st.caption(f"Booking link: `?clinic={active_clinic_id}`")
    elif show_owner_panel:
        st.markdown("### 🛡️ Owner Mode")
        st.markdown("**Today:** " + today_ist.strftime("%d %b %Y"))
        st.caption("Registered Clinics Overview")
    elif show_new_clinic_panel:
        st.markdown("### ➕ New Clinic Setup")
        st.markdown("**Today:** " + today_ist.strftime("%d %b %Y"))
        st.caption("Paid clinic registration portal.")
    else:
        st.markdown("### 🏥 Portal Info")
        st.markdown("**Today:** " + today_ist.strftime("%d %b %Y"))
        st.markdown("**Sales & Support:**")
        st.markdown(f"📞 {os.getenv('OWNER_CONTACT_PHONE')}")
        st.markdown(f"📧 {os.getenv('OWNER_CONTACT_EMAIL')}")
        st.divider()
        st.caption("Already registered? Use your clinic link as (`clinic-appointment-app.streamlit.app?clinic=clinic-id`).")


# Helper to render per-day (Monday–Sunday) open/closed + morning/evening controls for a branch
def _render_weekly_schedule_inputs(
    prefix: str,
    initial_schedule: dict,
) -> dict:
    updated_schedule = {}
    st.markdown("**Weekly Schedule (Mon–Sun)**")
    st.caption("Check a day to mark the branch closed. Uncheck to set custom Morning and Evening hours.")
    for day in WEEKDAYS:
        d_cfg = initial_schedule.get(day, {})
        is_closed = st.checkbox(
            f"Closed on {day}",
            value=bool(d_cfg.get("is_closed", day == "Sunday")),
            key=f"{prefix}_closed_{day}",
        )
        if not is_closed:
            dcol_m, dcol_e = st.columns(2)
            with dcol_m:
                m_open = st.checkbox(
                    f"{day} Morning Open",
                    value=bool(d_cfg.get("morning_open", True)),
                    key=f"{prefix}_mopen_{day}",
                )
                mc1, mc2 = st.columns(2)
                with mc1:
                    m_start = st.time_input(
                        f"{day[:3]} M. Start",
                        value=str_to_time(d_cfg.get("morning_start"), DEFAULT_MORNING_START),
                        key=f"{prefix}_ms_{day}",
                        disabled=not m_open,
                    )
                with mc2:
                    m_end = st.time_input(
                        f"{day[:3]} M. End",
                        value=str_to_time(d_cfg.get("morning_end"), DEFAULT_MORNING_END),
                        key=f"{prefix}_me_{day}",
                        disabled=not m_open,
                    )
            with dcol_e:
                e_open = st.checkbox(
                    f"{day} Evening Open",
                    value=bool(d_cfg.get("evening_open", True)),
                    key=f"{prefix}_eopen_{day}",
                )
                ec1, ec2 = st.columns(2)
                with ec1:
                    e_start = st.time_input(
                        f"{day[:3]} E. Start",
                        value=str_to_time(d_cfg.get("evening_start"), DEFAULT_EVENING_START),
                        key=f"{prefix}_es_{day}",
                        disabled=not e_open,
                    )
                with ec2:
                    e_end = st.time_input(
                        f"{day[:3]} E. End",
                        value=str_to_time(d_cfg.get("evening_end"), DEFAULT_EVENING_END),
                        key=f"{prefix}_ee_{day}",
                        disabled=not e_open,
                    )
            updated_schedule[day] = {
                "is_closed": False,
                "morning_open": m_open,
                "morning_start": m_start.strftime("%H:%M") if m_open else "",
                "morning_end": m_end.strftime("%H:%M") if m_open else "",
                "evening_open": e_open,
                "evening_start": e_start.strftime("%H:%M") if e_open else "",
                "evening_end": e_end.strftime("%H:%M") if e_open else "",
            }
        else:
            updated_schedule[day] = {
                "is_closed": True,
                "morning_open": False,
                "morning_start": "",
                "morning_end": "",
                "evening_open": False,
                "evening_start": "",
                "evening_end": "",
            }
    return updated_schedule


# =====================================================================
# VIEW 1: NEW CLINIC REGISTRATION ONLY (/?panel=new_clinic)
#         Protected by the rotatable Registration Access Code
# =====================================================================
if show_new_clinic_panel:
    st.subheader("➕ Register a New Paid Clinic")
    st.caption("Enter the Registration Access Code provided by the portal administrator.")

    with st.expander("🔐 Access Code & New Clinic Form", expanded=True):
        entered_reg_code = st.text_input(
            "Registration Access Code",
            type="password",
            key="new_clinic_access_code",
        )

        if entered_reg_code:
            if not verify_registration_code(entered_reg_code):
                st.error("Invalid or expired Registration Access Code.")
            else:
                st.success("Access granted. Fill in the details below to register your clinic.")
                with st.form("new_clinic_register_form", clear_on_submit=True):
                    rc1, rc2 = st.columns(2)
                    with rc1:
                        new_cid = st.text_input("Clinic ID (URL slug) *", placeholder="e.g., mehta")
                        new_cname = st.text_input("Clinic Name *", placeholder="e.g., Mehta Clinic")
                        new_dname = st.text_input("Doctor Name & Degree *", placeholder="e.g., Dr. Mehta (M.B.B.S.)")
                    with rc2:
                        new_user = st.text_input("Login Username *", placeholder="e.g., drmehta")
                        new_pwd = st.text_input("Login Password *", type="password")
                        new_phone = st.text_input("Contact Number *", placeholder="e.g., +91 98765 43210")

                    selected_plan = st.selectbox(
                        "How many branches do you want? (Select Plan) *",
                        options=list(SUBSCRIPTION_PLANS.keys()),
                        index=0,
                    )
                    reg_submitted = st.form_submit_button("Create Clinic Account", type="primary")

                if reg_submitted:
                    if not new_phone.strip():
                        st.error("Contact Number is required.")
                    else:
                        reg_res = register_clinic(
                            new_cid,
                            new_user,
                            new_pwd,
                            new_cname,
                            new_dname,
                            new_phone,
                            plan_name=selected_plan,
                        )
                        if reg_res["success"]:
                            clinic_url = f"{APP_BASE_URL}/?clinic={reg_res['clinic_id']}"
                            st.success(reg_res["message"])
                            st.markdown("### 🔗 Your Clinic Portal Link")
                            st.code(clinic_url, language=None)
                            lcol1, lcol2 = st.columns(2)
                            with lcol1:
                                st.link_button(
                                    "🚀 Open My Clinic Portal",
                                    clinic_url,
                                    type="primary",
                                    use_container_width=True,
                                )
                            with lcol2:
                                st.link_button(
                                    "📘 Open / Download User Manual",
                                    USER_MANUAL_URL,
                                    use_container_width=True,
                                )
                            st.caption(
                                "Bookmark this URL and share it with your patients for online booking. "
                                "Use the **Doctor Admin Dashboard** tab at this same link to log in."
                            )
                        else:
                            st.error(reg_res["message"])


# =====================================================================
# VIEW 2: OWNER / SUPER ADMIN PANEL ONLY (/?panel=owner)
#         Shows registered clinic details & registration code manager
# =====================================================================
elif show_owner_panel:
    st.subheader("🛡️ Owner / Super Admin Portal")
    st.caption("View and manage registered clinics, plans, subscriptions, and registration access code.")

    with st.expander("🛡️ Owner Panel (Registered Clinics & Subscriptions)", expanded=True):
        owner_pwd = st.text_input(
            "Owner Master Password",
            type="password",
            key="owner_master_pwd",
        )

        try:
            expected_owner_pwd = st.secrets.get("SUPER_ADMIN_PASSWORD", "")
        except Exception:
            expected_owner_pwd = ""

        if owner_pwd:
            if not expected_owner_pwd:
                st.error("Set SUPER_ADMIN_PASSWORD in Streamlit Secrets (Settings → Secrets) first.")
            elif not hmac.compare_digest(owner_pwd, expected_owner_pwd):
                st.error("Incorrect owner password.")
            else:
                oh_col1, oh_col2 = st.columns([4, 1])
                with oh_col1:
                    st.success("Owner access granted.")
                with oh_col2:
                    if st.button("🔄 Refresh", key="owner_refresh_btn", use_container_width=True):
                        st.rerun()

                # Manage the rotatable Registration Access Code for /?panel=new_clinic
                with st.expander("🔑 Manage New Clinic Registration Code (/?panel=new_clinic)", expanded=False):
                    current_reg_code = get_registration_code()
                    st.markdown(f"**Current Registration Code:** `{current_reg_code}`")
                    st.caption(
                        "Share `/?panel=new_clinic` and this code with a paying doctor. "
                        "Rotate it afterward so the old code cannot be reused."
                    )

                    rc_col1, rc_col2 = st.columns([3, 1.5])
                    with rc_col1:
                        with st.form("update_reg_code_form", clear_on_submit=True):
                            manual_code = st.text_input(
                                "Set Custom Code (min 4 chars)",
                                placeholder="e.g., CLINIC-2026",
                            )
                            save_manual = st.form_submit_button("Update Code", type="primary")
                        if save_manual:
                            code_res = set_registration_code(manual_code)
                            if code_res["success"]:
                                st.success(code_res["message"])
                                st.rerun()
                            else:
                                st.error(code_res["message"])
                    with rc_col2:
                        st.write("")
                        st.write("")
                        if st.button("🎲 Generate Random", key="gen_rand_reg_code", use_container_width=True):
                            random_code = f"REG-{secrets.randbelow(9000) + 1000}"
                            set_registration_code(random_code)
                            st.rerun()

                all_clinics = get_all_clinics()

                if not all_clinics:
                    st.info("No clinics registered yet.")
                else:
                    today_str = today_ist.isoformat()
                    st.metric("Total Registered Clinics", len(all_clinics))

                    # Summary table showing every doctor's contact, plan, status & expiry date
                    summary_rows = []
                    for c in all_clinics:
                        exp_str = (c.get("subscription_end") or "").strip()
                        days_left = None
                        if exp_str:
                            try:
                                exp_date = datetime.strptime(exp_str, "%Y-%m-%d").date()
                                days_left = (exp_date - today_ist).days
                            except ValueError:
                                days_left = None

                        if not bool(c.get("is_active", 1)):
                            st_label = "🔴 Blocked"
                        elif exp_str and today_str > exp_str:
                            st_label = "🟠 Expired"
                        else:
                            st_label = "🟢 Active"

                        summary_rows.append(
                            {
                                "Clinic": c["clinic_name"],
                                "Doctor": c["doctor_name"],
                                "Contact": c.get("contact_number") or "N/A",
                                "Plan": c.get("plan_name") or "Basic",
                                "Status": st_label,
                                "Activated": c.get("activation_date") or "N/A",
                                "Expires": exp_str or "N/A",
                                "Days Left": f"{days_left} days" if days_left is not None else "N/A",
                            }
                        )
                    st.dataframe(pd.DataFrame(summary_rows), use_container_width=True, hide_index=True)

                    plan_keys = list(SUBSCRIPTION_PLANS.keys())

                    for c in all_clinics:
                        cid = c["clinic_id"]
                        exp = (c.get("subscription_end") or "").strip()
                        is_expired = bool(exp and today_str > exp)
                        active_flag = bool(c.get("is_active", 1))
                        cur_plan = c.get("plan_name") or plan_keys[0]
                        p_idx = plan_keys.index(cur_plan) if cur_plan in plan_keys else 0
                        cur_br_used = len(get_branches(cid))
                        cur_br_max = int(c.get("max_branches", DEFAULT_MAX_BRANCHES))

                        if not active_flag:
                            status_badge = "🔴 Blocked"
                        elif is_expired:
                            status_badge = "🟠 Expired"
                        else:
                            status_badge = "🟢 Active"

                        with st.container(border=True):
                            c1, c2, c3, c4 = st.columns([3, 3, 1.5, 1.5])
                            with c1:
                                st.markdown(f"**{c['clinic_name']}** (`?clinic={cid}`)")
                                st.caption(
                                    f"{c['doctor_name']} | 📞 {c.get('contact_number') or 'N/A'} | User: `{c['username']}`"
                                )
                            with c2:
                                st.markdown(f"**Status:** {status_badge}")
                                st.caption(
                                    f"Branches: `{cur_br_used}/{cur_br_max}` | "
                                    f"Activated: `{c.get('activation_date') or 'N/A'}` | "
                                    f"Expires: `{exp or 'N/A'}`"
                                )
                            with c3:
                                if active_flag:
                                    if st.button("Block", key=f"owner_blk_{cid}", use_container_width=True):
                                        set_clinic_subscription(
                                            cid,
                                            is_active=0,
                                            activation_date=c.get("activation_date"),
                                            subscription_end=exp,
                                        )
                                        st.rerun()
                                else:
                                    if st.button("Unblock", key=f"owner_unblk_{cid}", use_container_width=True):
                                        set_clinic_subscription(
                                            cid,
                                            is_active=1,
                                            activation_date=c.get("activation_date"),
                                            subscription_end=exp,
                                        )
                                        st.rerun()
                            with c4:
                                renew_days = PLAN_DURATIONS.get(cur_plan, 365)
                                renew_label = "Renew +5 Yrs" if renew_days >= 1825 else "Renew +1 Yr"
                                if st.button(renew_label, key=f"owner_rnw_{cid}", type="primary", use_container_width=True):
                                    renew_clinic_subscription(cid, days=renew_days)
                                    st.rerun()

                            pcol1, pcol2 = st.columns([4, 1])
                            with pcol1:
                                selected_plan = st.selectbox(
                                    f"Plan for {cid}",
                                    plan_keys,
                                    index=p_idx,
                                    key=f"owner_plan_{cid}",
                                    label_visibility="collapsed",
                                )
                            with pcol2:
                                if st.button("Save Plan", key=f"owner_save_plan_{cid}", use_container_width=True):
                                    update_clinic_plan(cid, selected_plan, SUBSCRIPTION_PLANS[selected_plan])
                                    if PLAN_DURATIONS.get(selected_plan, 365) == 1825:
                                        renew_clinic_subscription(cid, days=1825)
                                    st.rerun()

                            # Safe permanent delete section
                            dcol1, dcol2 = st.columns([4, 1])
                            with dcol1:
                                confirm_del = st.checkbox(
                                    f"Confirm permanent deletion of **{c['clinic_name']}** (deletes all patients, bookings & branches)",
                                    key=f"owner_cfm_del_{cid}",
                                )
                            with dcol2:
                                if st.button(
                                    "🗑️ Remove",
                                    key=f"owner_del_{cid}",
                                    use_container_width=True,
                                    disabled=not confirm_del,
                                ):
                                    del_res = delete_clinic(cid)
                                    if del_res["success"]:
                                        st.success(del_res["message"])
                                        if st.session_state.get("logged_in_clinic_id") == cid:
                                            st.session_state.logged_in_clinic_id = None
                                        st.rerun()
                                    else:
                                        st.error(del_res["message"])


# =====================================================================
# VIEW 3: DEFAULT LANDING PAGE (/) — CONTACT INFO & PRICING ONLY
# =====================================================================
elif not url_clinic_id:
    st.subheader("🏥 Launch Your Clinic's Online Booking System")
    st.markdown(
        "Give your patients a fast, simple way to book, reschedule, and cancel appointments "
        "online—with isolated data, custom per-day branch hours & intervals, and a private Doctor Admin Dashboard."
    )

    st.markdown("### 💳 Subscription Plans")
    plan_df = pd.DataFrame(
        [
            {"Plan": "Basic", "Branches": "1 Branch", "Price": "₹2,500 / year"},
            {"Plan": "Standard", "Branches": "2 Branches", "Price": "₹5,000 / year"},
            {"Plan": "Pro", "Branches": "3 Branches", "Price": "₹7,500 / year"},
            {"Plan": "Enterprise", "Branches": "5 Branches", "Price": "₹12,500 / year"},
            {"Plan": "Unlimited", "Branches": "Unlimited Branches", "Price": "₹35,000 / 5 years"},
        ]
    )
    st.dataframe(plan_df, use_container_width=True, hide_index=True)

    st.divider()
    st.markdown("### 📞 Interested? Contact to Purchase & Get Started")
    cc1, cc2, cc3 = st.columns(3)
    with cc1:
        st.markdown(f"**Contact Person**\n\n{os.getenv('OWNER_CONTACT_NAME')}")
    with cc2:
        st.markdown(f"**Phone / WhatsApp**\n\n{os.getenv('OWNER_CONTACT_PHONE')}")
    with cc3:
        st.markdown(f"**Email**\n\n{os.getenv('OWNER_CONTACT_EMAIL')}")


# =====================================================================
# VIEW 4: CLINIC-SPECIFIC PORTAL (?clinic=slug) — BOOKING + DOCTOR PANEL
# =====================================================================
else:
    tab_form, tab_admin = st.tabs(
        [
            "📅 Book / Manage Appointment",
            "🔒 Doctor Admin Dashboard",
        ]
    )

    # -----------------------------------------------------------------
    # TAB 1: DIRECT FORM (BOOK + UPDATE + DELETE FOR ACTIVE CLINIC)
    # -----------------------------------------------------------------
    with tab_form:
        if not settings:
            st.error(f"Clinic `{url_clinic_id}` was not found. Please check your booking link.")
        elif not is_valid_active_clinic:
            st.error(f"🔒 **{clinic_name}**'s booking portal is currently inactive.")
            if sub_end:
                st.warning(f"Subscription expired on **{sub_end}**.")
            st.info("If you are the clinic administrator, please contact support to renew your plan.")
        else:
            st.subheader("📅 Book an Appointment")

            if st.session_state.get("reset_booking_form", False):
                st.session_state["book_pid_input"] = ""
                st.session_state["book_name"] = ""
                st.session_state["book_age"] = 25
                st.session_state["book_phone"] = ""
                st.session_state["book_reason"] = ""
                st.session_state["reset_booking_form"] = False

            if st.session_state.get("booking_success_msg"):
                st.success(st.session_state.pop("booking_success_msg"))

            col1, col2 = st.columns(2)
            with col1:
                entered_pid = st.text_input(
                    "Patient ID (optional, max 6 characters)",
                    max_chars=6,
                    placeholder="e.g., 200305 or PAT001 (leave blank to auto-generate)",
                    key="book_pid_input",
                )
                found_patient = get_patient_by_id(active_clinic_id, entered_pid) if entered_pid.strip() else None

                if found_patient:
                    st.success(
                        f"Found patient: **{found_patient['patient_name']}** "
                        f"(Age: {found_patient['age']}, Phone: {found_patient['phone']})"
                    )
                    patient_name, age, phone = None, None, None
                else:
                    if entered_pid.strip():
                        st.info(
                            f"ID `{entered_pid.strip().upper()}` is not registered at {clinic_name} yet. "
                            "Fill in details below to register with this ID."
                        )
                    patient_name = st.text_input("Full Name *", placeholder="e.g., Riya Shah", key="book_name")
                    age = st.number_input("Age *", min_value=0, max_value=120, value=25, step=1, key="book_age")
                    phone = st.text_input("Phone Number *", placeholder="e.g., 9876543210", key="book_phone")

            with col2:
                if branch_names:
                    selected_branch = st.selectbox("Select Branch *", branch_names, key="book_branch")
                else:
                    selected_branch = "Main Clinic"

                selected_branch_obj = next((b for b in branches if b["branch_name"] == selected_branch), None)
                active_interval = (
                    int(selected_branch_obj.get("slot_interval_minutes") or DEFAULT_SLOT_INTERVAL)
                    if selected_branch_obj
                    else DEFAULT_SLOT_INTERVAL
                )

                appt_date = st.date_input("Preferred Date *", min_value=today_ist, value=today_ist, key="book_date")
                date_str = appt_date.isoformat()
                day_name = get_weekday_name(date_str)
                branch_closed_today = is_branch_closed_on_date(active_clinic_id, date_str, selected_branch)
                open_slots = get_available_slots(active_clinic_id, date_str, selected_branch)

                if branch_closed_today:
                    st.warning(f"🚫 **{selected_branch}** is **closed on {day_name}s**. Please select another date.")
                    selected_slot = None
                elif open_slots:
                    selected_slot = st.selectbox(
                        f"Available Time Slots ({active_interval}-min interval) *",
                        open_slots,
                        key="book_slot",
                    )
                else:
                    st.error(
                        f"All slots are booked (or passed for today) at {selected_branch}. "
                        "Please select another date or branch."
                    )
                    selected_slot = None

                reason = st.text_area(
                    "Reason for Visit / Main Concern *",
                    placeholder="e.g., Cold & cough, migraine, skin allergy...",
                    height=90,
                    key="book_reason",
                )

            if st.button("Confirm Appointment", type="primary"):
                if branch_closed_today:
                    st.warning(f"**{selected_branch}** is closed on {day_name}s. Please pick another date.")
                elif not selected_slot:
                    st.warning("Please pick a date with an available slot.")
                elif not reason.strip():
                    st.warning("Please enter the reason for your visit.")
                elif not found_patient and (not patient_name.strip() or not phone.strip()):
                    st.warning("Please fill in Full Name and Phone Number.")
                else:
                    res = book_appointment(
                        clinic_id=active_clinic_id,
                        reason=reason,
                        appt_date=date_str,
                        time_slot=selected_slot,
                        branch_name=selected_branch,
                        patient_id=entered_pid if entered_pid.strip() else None,
                        patient_name=patient_name if not found_patient else None,
                        age=int(age) if not found_patient else None,
                        phone=phone if not found_patient else None,
                    )
                    if res["success"]:
                        st.session_state["booking_success_msg"] = res["message"]
                        st.session_state["reset_booking_form"] = True
                        st.rerun()
                    else:
                        st.error(res["message"])

            st.divider()

            st.subheader("🔄 Manage Existing Appointment (Reschedule / Cancel)")
            manage_pid = st.text_input(
                "Enter your Patient ID to manage bookings:",
                max_chars=6,
                placeholder="e.g., 200305 or PAT001",
                key="manage_pid",
            )

            if manage_pid.strip():
                my_appts = get_patient_appointments(active_clinic_id, manage_pid)
                if not my_appts:
                    st.info(f"No appointments found for Patient ID `{manage_pid.strip().upper()}`.")
                else:
                    for appt in my_appts:
                        appt_branch = appt.get("branch_name") or "Main Clinic"
                        with st.expander(
                            f"Booking #{appt['id']} — {appt_branch} | {appt['appt_date']} at {appt['time_slot']} ({appt['reason']})"
                        ):
                            st.write(
                                f"**Patient:** {appt['patient_name']} (`{appt['patient_id']}`) | "
                                f"**Phone:** {appt['phone']} | **Branch:** {appt_branch}"
                            )

                            ucol1, ucol2 = st.columns(2)
                            with ucol1:
                                if branch_names:
                                    cur_idx = branch_names.index(appt_branch) if appt_branch in branch_names else 0
                                    new_branch = st.selectbox(
                                        "Branch",
                                        branch_names,
                                        index=cur_idx,
                                        key=f"branch_{appt['id']}",
                                    )
                                else:
                                    new_branch = "Main Clinic"

                                new_date = st.date_input(
                                    "New Date",
                                    min_value=today_ist,
                                    key=f"date_{appt['id']}",
                                )
                                new_date_str = new_date.isoformat()
                                new_day_name = get_weekday_name(new_date_str)
                                new_branch_closed = is_branch_closed_on_date(active_clinic_id, new_date_str, new_branch)
                                new_slots = get_available_slots(active_clinic_id, new_date_str, new_branch)

                                if new_branch_closed:
                                    st.warning(f"**{new_branch}** is closed on {new_day_name}s.")
                                    new_slot = "No slots available"
                                else:
                                    new_slot = st.selectbox(
                                        "New Time Slot",
                                        new_slots if new_slots else ["No slots available"],
                                        key=f"slot_{appt['id']}",
                                    )
                            with ucol2:
                                new_reason = st.text_input(
                                    "Updated Reason (optional)",
                                    value=appt["reason"],
                                    key=f"reason_{appt['id']}",
                                )

                            bcol1, bcol2 = st.columns(2)
                            with bcol1:
                                if st.button("Update Appointment", key=f"upd_{appt['id']}", type="primary"):
                                    if new_branch_closed:
                                        st.error(f"**{new_branch}** is closed on {new_day_name}s. Please choose another date.")
                                    elif new_slot == "No slots available":
                                        st.error("Please choose a date with open slots.")
                                    else:
                                        upd_res = update_appointment(
                                            clinic_id=active_clinic_id,
                                            booking_id=appt["id"],
                                            patient_id=appt["patient_id"],
                                            new_date=new_date_str,
                                            new_time_slot=new_slot,
                                            new_branch_name=new_branch,
                                            new_reason=new_reason,
                                        )
                                        if upd_res["success"]:
                                            st.success(upd_res["message"])
                                            st.rerun()
                                        else:
                                            st.error(upd_res["message"])
                            with bcol2:
                                if st.button("Cancel Appointment", key=f"del_{appt['id']}"):
                                    del_res = delete_appointment(
                                        clinic_id=active_clinic_id,
                                        booking_id=appt["id"],
                                        patient_id=appt["patient_id"],
                                    )
                                    if del_res["success"]:
                                        st.success(del_res["message"])
                                        st.rerun()
                                    else:
                                        st.error(del_res["message"])

    # -----------------------------------------------------------------
    # TAB 2: DOCTOR ADMIN DASHBOARD (LOGIN ONLY)
    # -----------------------------------------------------------------
    with tab_admin:
        st.subheader("🔒 Doctor's Admin Dashboard")

        if "logged_in_clinic_id" not in st.session_state:
            st.session_state.logged_in_clinic_id = None

        if not st.session_state.logged_in_clinic_id:
            st.info("Log in with the username and password provided by the portal administrator.")
            with st.form("doctor_login_form"):
                login_user = st.text_input("Username", placeholder="e.g., drmehta")
                login_pwd = st.text_input("Password", type="password", placeholder="Enter password")
                login_submitted = st.form_submit_button("Unlock Dashboard", type="primary")

            if login_submitted:
                doctor = authenticate_doctor(login_user, login_pwd)
                if doctor:
                    if not is_clinic_active(doctor["clinic_id"]):
                        st.error("Your clinic subscription is inactive or expired. Please contact support to renew.")
                    else:
                        st.session_state.logged_in_clinic_id = doctor["clinic_id"]
                        st.query_params["clinic"] = doctor["clinic_id"]
                        st.rerun()
                else:
                    st.error("Incorrect username or password.")

        else:
            admin_cid = st.session_state.logged_in_clinic_id
            admin_settings = get_clinic_settings(admin_cid)
            admin_branches = get_branches(admin_cid)
            admin_max_branches = int(admin_settings.get("max_branches", DEFAULT_MAX_BRANCHES))
            admin_plan_name = admin_settings.get("plan_name") or f"Up to {admin_max_branches} branch(es)"

            hcol1, hcol2, hcol3 = st.columns([3.5, 1, 1.2])
            with hcol1:
                st.success(
                    f"Logged in as **{admin_settings['doctor_name']}** "
                    f"— `{admin_settings['clinic_name']}` (Share link: `?clinic={admin_cid}`)"
                )
                st.caption(
                    f"**Plan:** {admin_plan_name} &nbsp;|&nbsp; "
                    f"**Branches:** {len(admin_branches)} / {admin_max_branches} &nbsp;|&nbsp; "
                    f"**Active:** {admin_settings.get('activation_date') or 'N/A'} → "
                    f"**Expires:** {admin_settings.get('subscription_end') or 'N/A'}"
                )
            with hcol2:
                if st.button("🔄 Refresh", key="doctor_refresh_btn", use_container_width=True):
                    st.rerun()
            with hcol3:
                if st.button("🔒 Lock / Logout", use_container_width=True):
                    st.session_state.logged_in_clinic_id = None
                    st.rerun()

            # Shows ONLY this clinic's booked appointments
            all_appts = get_all_appointments(admin_cid)
            if not all_appts:
                st.info("No appointments booked for your clinic yet.")
            else:
                df = pd.DataFrame(all_appts)
                st.metric("Total Booked Appointments", len(df))
                st.dataframe(df, use_container_width=True, hide_index=True)

            st.divider()

            # Patient health records section (scoped to logged-in clinic)
            st.subheader("📄 Patient Health Records (Google Drive & Docs)")
            admin_gdrive = admin_settings.get("gdrive_folder_url", "") or ""
            if admin_gdrive:
                st.link_button("📁 Open Clinic Google Drive Folder", admin_gdrive)

            record_pid = st.text_input(
                "Enter Patient ID to view or write health information:",
                max_chars=6,
                placeholder="e.g., 200305 or PAT001",
                key="admin_record_pid",
            )

            if record_pid.strip():
                patient = get_patient_by_id(admin_cid, record_pid)
                if not patient:
                    st.warning(f"No patient found in your clinic with ID `{record_pid.strip().upper()}`.")
                else:
                    st.markdown(
                        f"**Patient:** {patient['patient_name']} (`{patient['patient_id']}`) | "
                        f"**Age:** {patient['age']} | **Phone:** {patient['phone']}"
                    )

                    current_doc = (patient.get("doc_url") or "").strip()

                    if current_doc:
                        st.success("Existing health record found for this patient.")
                        st.link_button("📂 Open Patient Health Record (Google Doc)", current_doc)
                    else:
                        st.info(
                            "No Google Doc linked yet for this patient. "
                            "Open your clinic Drive folder above, create **+ New → Google Docs**, "
                            f"name it `{patient['patient_id']} - {patient['patient_name']}`, "
                            "write their health notes, and paste the link below."
                        )

                    with st.form(f"doc_url_form_{patient['patient_id']}"):
                        new_doc_url = st.text_input(
                            "Paste Google Doc Link (to save or update):",
                            value=current_doc,
                            placeholder="https://docs.google.com/document/d/.../edit",
                        )
                        save_doc = st.form_submit_button("Save Google Doc Link", type="primary")

                    if save_doc:
                        if not new_doc_url.strip().startswith("https://docs.google.com/"):
                            st.error("Please paste a valid Google Docs link starting with https://docs.google.com/")
                        else:
                            doc_res = update_patient_doc_url(admin_cid, patient["patient_id"], new_doc_url)
                            if doc_res["success"]:
                                st.success(doc_res["message"])
                                st.rerun()
                            else:
                                st.error(doc_res["message"])

            st.divider()

            # Dynamic Clinic Settings & Branding form (scoped to logged-in clinic)
            with st.expander("⚙️ Clinic Settings (Name, Contact, Logo & Default Hours)"):
                with st.form("clinic_settings_form"):
                    scol1, scol2 = st.columns(2)
                    with scol1:
                        new_clinic_name = st.text_input("Clinic Name", value=admin_settings["clinic_name"])
                        new_doctor_name = st.text_input("Doctor Name & Degree", value=admin_settings["doctor_name"])
                        new_contact_number = st.text_input(
                            "Main Clinic Contact Number",
                            value=admin_settings.get("contact_number") or "",
                            placeholder="e.g., +91 98765 43210",
                        )
                        new_tagline = st.text_input("Clinic Tagline", value=admin_settings["tagline"])
                        new_logo_emoji = st.text_input("Logo Emoji", value=admin_settings.get("logo_emoji") or "🏥")
                    with scol2:
                        st.markdown("**Default Morning Hours**")
                        mcol1, mcol2 = st.columns(2)
                        with mcol1:
                            new_m_start = st.time_input(
                                "Morning Start",
                                value=str_to_time(admin_settings.get("morning_start"), DEFAULT_MORNING_START),
                            )
                        with mcol2:
                            new_m_end = st.time_input(
                                "Morning End",
                                value=str_to_time(admin_settings.get("morning_end"), DEFAULT_MORNING_END),
                            )

                        st.markdown("**Default Evening Hours**")
                        ecol1, ecol2 = st.columns(2)
                        with ecol1:
                            new_e_start = st.time_input(
                                "Evening Start",
                                value=str_to_time(admin_settings.get("evening_start"), DEFAULT_EVENING_START),
                            )
                        with ecol2:
                            new_e_end = st.time_input(
                                "Evening End",
                                value=str_to_time(admin_settings.get("evening_end"), DEFAULT_EVENING_END),
                            )

                        new_gdrive_url = st.text_input(
                            "Google Drive Folder URL",
                            value=admin_gdrive,
                            placeholder="https://drive.google.com/drive/folders/...",
                        )
                        uploaded_logo = st.file_uploader(
                            "Upload Clinic Logo Image (PNG/JPG — optional)",
                            type=["png", "jpg", "jpeg", "webp"],
                        )

                    remove_logo_img = st.checkbox("Remove uploaded logo image (use emoji instead)")
                    save_settings = st.form_submit_button("Save Clinic Settings", type="primary")

                if save_settings:
                    updated_logo_path = None
                    if remove_logo_img:
                        updated_logo_path = ""
                    elif uploaded_logo is not None:
                        ext = os.path.splitext(uploaded_logo.name)[1].lower() or ".png"
                        saved_path = f"clinic_logo_{admin_cid}{ext}"
                        with open(saved_path, "wb") as f:
                            f.write(uploaded_logo.getbuffer())
                        updated_logo_path = saved_path

                    set_res = update_clinic_settings(
                        clinic_id=admin_cid,
                        clinic_name=new_clinic_name,
                        doctor_name=new_doctor_name,
                        tagline=new_tagline,
                        logo_emoji=new_logo_emoji,
                        contact_number=new_contact_number,
                        morning_start=new_m_start.strftime("%H:%M"),
                        morning_end=new_m_end.strftime("%H:%M"),
                        evening_start=new_e_start.strftime("%H:%M"),
                        evening_end=new_e_end.strftime("%H:%M"),
                        gdrive_folder_url=new_gdrive_url,
                        logo_path=updated_logo_path,
                    )
                    if set_res["success"]:
                        st.success(set_res["message"])
                        st.rerun()
                    else:
                        st.error(set_res["message"])

            # Dynamic Multi-Branch Manager (7-day per-branch schedule + custom slot interval)
            with st.expander("📍 Clinic Branches, Addresses, Weekly Hours & Slot Interval"):
                st.caption(
                    f"**Current Plan:** {admin_plan_name} &nbsp;|&nbsp; "
                    f"**Branches Used:** {len(admin_branches)} / {admin_max_branches}"
                )
                st.markdown("#### Current Branches")
                if not admin_branches:
                    st.info("No branches added yet. Use the form below to add your main branch.")
                else:
                    for b in admin_branches:
                        with st.container(border=True):
                            st.markdown(f"**Edit Branch: {b['branch_name']}**")
                            ecol1, ecol2 = st.columns(2)
                            with ecol1:
                                eb_name = st.text_input(
                                    "Branch Name",
                                    value=b["branch_name"],
                                    key=f"eb_name_{b['id']}",
                                )
                                eb_address = st.text_area(
                                    "Full Address",
                                    value=b["address"],
                                    height=80,
                                    key=f"eb_addr_{b['id']}",
                                )
                            with ecol2:
                                eb_phone = st.text_input(
                                    "Branch Phone (optional)",
                                    value=b.get("phone") or "",
                                    key=f"eb_phone_{b['id']}",
                                )
                                eb_interval = st.number_input(
                                    "Slot Interval (minutes)",
                                    min_value=5,
                                    max_value=120,
                                    value=int(b.get("slot_interval_minutes") or DEFAULT_SLOT_INTERVAL),
                                    step=5,
                                    key=f"eb_iv_{b['id']}",
                                )

                            eb_schedule = _render_weekly_schedule_inputs(
                                prefix=f"eb_{b['id']}",
                                initial_schedule=parse_weekly_schedule(b),
                            )

                            fcol1, fcol2 = st.columns([1.2, 4])
                            with fcol1:
                                if st.button("Save Changes", key=f"upd_br_btn_{b['id']}", type="primary"):
                                    u_res = update_branch(
                                        admin_cid,
                                        b["id"],
                                        eb_name,
                                        eb_address,
                                        eb_phone,
                                        slot_interval_minutes=int(eb_interval),
                                        weekly_schedule=eb_schedule,
                                    )
                                    if u_res["success"]:
                                        st.success(u_res["message"])
                                        st.rerun()
                                    else:
                                        st.error(u_res["message"])
                            with fcol2:
                                if st.button("Remove Branch", key=f"del_br_btn_{b['id']}"):
                                    d_res = delete_branch(admin_cid, b["id"])
                                    if d_res["success"]:
                                        st.success(d_res["message"])
                                        st.rerun()
                                    else:
                                        st.error(d_res["message"])

                # Block adding extra branches beyond plan limit
                if len(admin_branches) >= admin_max_branches:
                    st.warning(
                        f"Branch limit reached (**{len(admin_branches)} / {admin_max_branches}**). "
                        "To add another branch, please contact support to upgrade your plan "
                        "(e.g., Standard 2 Branches for ₹5,000/year)."
                    )
                else:
                    st.markdown("#### Add a New Branch")
                    with st.container(border=True):
                        acol1, acol2 = st.columns(2)
                        with acol1:
                            br_name = st.text_input(
                                "Branch Name *",
                                placeholder="e.g., Main Branch",
                                key="new_br_name",
                            )
                            br_address = st.text_area(
                                "Full Address *",
                                placeholder="Shop 12, Ground Floor, ...",
                                height=80,
                                key="new_br_addr",
                            )
                        with acol2:
                            br_phone = st.text_input(
                                "Branch Phone (optional)",
                                placeholder="e.g., +91 98765 43210",
                                key="new_br_phone",
                            )
                            br_interval = st.number_input(
                                "Slot Interval (minutes) *",
                                min_value=5,
                                max_value=120,
                                value=DEFAULT_SLOT_INTERVAL,
                                step=5,
                                key="new_br_interval",
                            )

                        new_br_schedule = _render_weekly_schedule_inputs(
                            prefix="new_br",
                            initial_schedule=default_weekly_schedule(),
                        )

                        if st.button("Add Branch", key="add_new_br_btn", type="primary"):
                            br_res = add_branch(
                                admin_cid,
                                br_name,
                                br_address,
                                br_phone,
                                slot_interval_minutes=int(br_interval),
                                weekly_schedule=new_br_schedule,
                            )
                            if br_res["success"]:
                                st.success(br_res["message"])
                                st.rerun()
                            else:
                                st.error(br_res["message"])

            # Update password for the logged-in doctor only
            with st.expander("🔑 Update Admin Password"):
                with st.form("update_pwd_form", clear_on_submit=True):
                    current_pwd = st.text_input("Current Password", type="password", key="upd_cur_pwd")
                    new_pwd = st.text_input("New Password", type="password", key="upd_new_pwd")
                    confirm_pwd = st.text_input("Confirm New Password", type="password", key="upd_cfm_pwd")
                    submitted = st.form_submit_button("Update Password", type="primary")

                if submitted:
                    if not current_pwd or not new_pwd or not confirm_pwd:
                        st.warning("Please fill in all three password fields.")
                    elif new_pwd != confirm_pwd:
                        st.error("New password and confirm password do not match.")
                    else:
                        pwd_res = update_admin_password(admin_cid, current_pwd, new_pwd)
                        if pwd_res["success"]:
                            st.success(pwd_res["message"])
                        else:
                            st.error(pwd_res["message"])












