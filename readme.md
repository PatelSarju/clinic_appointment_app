# 🏥 Clinic Appointment Portal

✨ A simple, multi-clinic online appointment booking and management web app built with **Streamlit** and **SQLite**.  
🩺 Each clinic gets its own private booking link, isolated patient records, flexible 7-day branch schedules, custom slot intervals, and a secure Doctor Admin Dashboard.

---

## 🌟 Key Features

- 🔐 **Multi-Clinic Support:** Every clinic operates on its own unique URL (`?clinic=clinic-id`) with completely separate data.
- 📅 **Online Appointment Booking:** Patients can book, reschedule, and cancel appointments in a few clicks.
- 🆔 **Smart Patient IDs:** Returning patients enter their 6-character ID to auto-fill their details; new patients get one automatically.
- 🗓️ **Full 7-Day Branch Schedules:** Set separate open/closed status, Morning hours, and Evening hours for every day (Monday–Sunday).
- ⏱️ **Custom Slot Intervals:** Each branch can choose its own appointment duration (5 to 120 minutes).
- 📁 **Patient Health Records:** Link a clinic Google Drive folder and attach individual Google Docs to each patient.
- 🎨 **Custom Clinic Branding:** Doctors can update their clinic name, contact number, tagline, logo emoji, or upload a logo image.
- 🛡️ **Owner / Super Admin Panel:** Manage registered clinics, block/unblock accounts, upgrade plans, renew subscriptions, and rotate the registration access code.
- 🔄 **Live Refresh Button:** Doctors can see plan upgrades and renewals immediately without logging out.
- 📘 **Built-in User Manual Link:** Newly registered doctors get a direct link to open or download the User Manual.

---

## 💳 Subscription Plans

| 📦 Plan | 🏢 Branches Allowed | 💰 Price | ⏳ Validity |
| :--- | :---: | :---: | :---: |
| 🟢 **Basic** | 1 Branch | ₹2,500 | 1 Year |
| 🔵 **Standard** | 2 Branches | ₹5,000 | 1 Year |
| 🟣 **Pro** | 3 Branches | ₹7,500 | 1 Year |
| 🟠 **Enterprise** | 5 Branches | ₹12,500 | 1 Year |
| ⭐ **Unlimited** | Unlimited Branches | ₹35,000 | 5 Years |

---

## 🧭 App URLs & Views

- 🏠 **Landing Page (`/`):** Shows portal overview, pricing plans, and contact details.
- 🏥 **Clinic Portal (`/?clinic=clinic-id`):** Patient booking form + Doctor Admin Dashboard tab.
- ➕ **New Clinic Registration (`/?panel=new_clinic`):** Protected by a rotatable Registration Access Code.
- 🛡️ **Owner Panel (`/?panel=owner`):** Protected by `SUPER_ADMIN_PASSWORD` in Streamlit Secrets.

---

## 👨‍⚕️ Quick Guide for Doctors

- 1️⃣ Open `/?panel=new_clinic` and enter the **Registration Access Code**.
- 2️⃣ Fill in your Clinic ID, Clinic Name, Doctor Name, Username, Password, Contact Number, and select a Plan.
- 3️⃣ Save your unique **Clinic Portal Link** and click **📘 Open / Download User Manual** to save the guide.
- 4️⃣ Open your link, switch to the **Doctor Admin Dashboard** tab, and log in.
- 5️⃣ Expand **Clinic Settings** to update your logo, contact number, default hours, and Google Drive folder URL.
- 6️⃣ Expand **Clinic Branches, Addresses, Weekly Hours & Slot Interval** to set up each branch's Mon–Sun schedule and slot interval (5–120 min).
- 7️⃣ Click **🔄 Refresh** anytime to see upgraded plans or renewals without logging out.

---

## 🧑‍🤝‍🧑 Quick Guide for Patients

- 1️⃣ Open your clinic's booking link (`/?clinic=clinic-id`).
- 2️⃣ **Returning Patient?** Enter your 6-character Patient ID to auto-fill your details.
- 3️⃣ **New Patient?** Leave Patient ID blank (or enter a custom one) and fill in your Name, Age, and Phone Number.
- 4️⃣ Choose your **Branch**, **Preferred Date**, open **Time Slot**, and **Reason for Visit**.
- 5️⃣ Click **Confirm Appointment** and save your Patient ID for future visits.
- 6️⃣ Need to change your visit? Scroll to **Manage Existing Appointment** and enter your Patient ID to reschedule or cancel.

---

## 📂 Project Structure

- 🎈 `app.py` — Main Streamlit web application (all 4 views: registration, owner panel, landing page, clinic portal)
- 🗄️ `db_utils.py` — SQLite database helpers, multi-tenant logic, 7-day schedules, and slot generation
- 📦 `requirements.txt` — Python dependencies (`streamlit`, `pandas`, `tzdata`)
- 📘 `README.md` — Project overview and setup guide

---

## 🛠️ Tech Stack

- 🐍 **Python** — Core backend logic
- 🎈 **Streamlit** — Interactive web interface
- 🗄️ **SQLite (`clinic.db`)** — Lightweight multi-tenant database (created automatically)
- 🐼 **Pandas** — Clean tables and summaries
- 🕒 **ZoneInfo (`Asia/Kolkata`) + `tzdata`** — Accurate IST time slots and expiry checks across all environments

---

## 🚀 Run Locally

- 1️⃣ Clone this repository to your computer.
- 2️⃣ Add a `requirements.txt` file containing:
  ```txt
  streamlit
  pandas
  tzdata
  python-dotenv
