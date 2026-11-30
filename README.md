# MCIA Low-Value Stationery E-Procurement & Inventory Management Platform

A departmental procurement and inventory system developed during an internship placement at the **Mauritius Cane Industry Authority (MCIA)**.

This platform digitizes low-value office stationery requests, supports item-by-item Department Head decisions, sends requests to department-matched suppliers, and tracks Administrator approval and stock follow-up.

---

## Core System Workflow

1. **Multi-Item Requisition:** Staff submit multiple stationery lines together, including the purpose and specifications.
2. **Item-by-Item Head Decision:** The Department Head accepts or declines each line independently. A reason is required for every declined line, and staff receive the outcome of every item.
3. **Department Supplier Emails:** Once the Head decides, active suppliers grouped under the requester's department receive an email containing accepted lines. Suppliers can be assigned to multiple departments in the Admin portal.
4. **Administrator Approval & Follow-up:** The Administrator approves or declines accepted lines. Available stock is deducted; shortage lines are marked for supplier follow-up. The workflow currently stops before quotations, comparative tables, tenders and finance.

---

## Technology Stack

* **Backend Framework:** Python 3.11+, FastAPI, Pydantic
* **Database & ORM:** MySQL 8.0, SQLAlchemy, PyMySQL
* **Frontend:** HTML5, CSS3, JavaScript
* **Version Control:** Git & GitHub

---

## Local Setup & Installation

1. **Clone the repository:**
   ```bash
   git clone https://github.com/vidoushi08/MCIA-Procurement.git
   cd MCIA-Procurement
   ```

2. **Create and activate a virtual environment:**
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   ```

3. **Install dependencies:**
   ```powershell
   .\venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

4. **Configure environment variables (`config/.env`):**
   ```text
   DATABASE_URL=mysql+pymysql://mcia_app:YOUR_APP_PASSWORD@localhost:3306/mcia_procurement
   APP_SECRET_KEY=a_long_random_string
   SMTP_HOST=smtp.example.com
   SMTP_FROM=procurement@example.com
   ```
   Use a dedicated application user rather than `root`. Do not commit this file. See `config/.env.example` for optional SMTP settings.

   | Variable | Purpose |
   | --- | --- |
   | `DATABASE_URL` | MySQL connection string (required). |
   | `APP_SECRET_KEY` | Signs login tokens. Set it, or tokens become invalid on every server restart. |
   | `SMTP_HOST`, `SMTP_FROM` (plus optional `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`) | Sends Department Head, staff and supplier request emails. Without them, delivery is logged and shown as unsuccessful. |

5. **Create the MySQL database and application user:**
   ```sql
   CREATE DATABASE mcia_procurement;
   CREATE USER 'mcia_app'@'localhost' IDENTIFIED BY 'YOUR_APP_PASSWORD';
   GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES
     ON mcia_procurement.* TO 'mcia_app'@'localhost';
   ```

6. **Start the FastAPI server:**
   ```powershell
   .\venv\Scripts\python.exe -m uvicorn src.app.main:app --reload
   ```
   Access the interactive API documentation at `http://127.0.0.1:8000/docs`.

7. **Serve the frontend (separate terminal):**
   ```powershell
   cd frontend
   python -m http.server 5500
   ```
   Open `http://127.0.0.1:5500/index.html` and sign in. Each role lands on its own portal: `staff/`, `dept-head/` or `admin/`.

8. **Set a user's password** (run once per user, passing their email):
   ```powershell
   .\venv\Scripts\python.exe scripts\set_password.py someone@example.com
   ```

---

## Running the Tests

The suite uses an in-memory SQLite database, so it needs no MySQL server:

```powershell
.\venv\Scripts\python.exe -m pytest -q -p no:warnings
```

---

## Documentation

* [User manual](docs/USER_MANUAL.md): step-by-step guide for staff, department heads and administrators.
* [Architecture](docs/architecture.md): backend modules, data model and workflow rules.
