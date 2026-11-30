# Architecture

## Overview

The application is a FastAPI backend with a MySQL database (SQLite is used in tests) and a static HTML/CSS/JavaScript frontend. The frontend calls the API over HTTP using bearer tokens.

```
frontend/ (static, port 5500)  --HTTP/JSON-->  src/app (FastAPI, port 8000)  -->  MySQL
                                                   |-- SMTP (workflow notifications)
```

## Active backend modules (`src/app/`)

| Module | Responsibility |
| --- | --- |
| `main.py` | Creates database tables and registers only the active application routers. |
| `database.py` | Loads `config/.env`, configures SQLAlchemy, adds missing columns to existing tables, and backfills legacy requisition lines. |
| `security.py` | Password hashing, signed bearer tokens, and role-based API authorization. |
| `auth/`, `users/` | Login, current-user lookup, and Admin user management. Deactivated users cannot sign in. |
| `inventory/` | Stationery catalog and stock levels. Inactive items are hidden from staff and retained for historical requests. |
| `requisitions/` | Multi-item submissions, Department Head item decisions, Administrator approval, stock deductions, follow-up status, notifications, and scoped request views. |
| `suppliers/` | Admin-managed supplier contacts and many-to-many department classification. Inactive suppliers are retained but are not emailed. |
| `remarks/` | Staff remarks, Admin responses, and attachments. |
| `audit.py`, `audit_router.py`, `notifications.py` | Append-only audit records and SMTP notification delivery. |

Tender and finance source modules remain in the repository for historical data/code, but their routers and SLA scheduler are not registered in the active app.

## Roles and workflow

Roles are `STAFF`, `DEPT_HEAD` and `ADMIN`.

1. Staff submit a multi-item request with a purpose and specifications.
2. The Department Head must decide every line: accepted lines continue, while each declined line requires a reason. Staff receive the line-by-line result.
3. Active suppliers assigned to the requester's department receive an email containing accepted lines. A supplier may belong to multiple departments.
4. The Administrator approves the accepted items or declines the request. Available inventory is deducted under row locks. Accepted lines short on stock are marked `PENDING_FOLLOWUP`; staff can see item decisions and status in Request History.
5. The active workflow stops before supplier quotation recording, comparative tables, tenders, payments and finance.

## Database and authorization

* `Base.metadata.create_all` creates new tables; `MISSING_COLUMNS` adds new fields to existing tables.
* The Admin portal manages suppliers, users and inventory through the application API. Deactivation is used instead of physical deletion so history and references remain intact.
* The application database account is separate from application Admin users. Do not give portal users direct database/schema credentials. Configure the database account with only the permissions required by the app.
* Stock deductions use `with_for_update()`, which provides row locking on MySQL; SQLite does not provide equivalent locking.

## Frontend

* `index.html` signs users in and redirects them to the role portal.
* `assets/js/api.js` wraps API calls with the user's token.
* `staff/staff.js` provides shared navigation, status labels and the request progress tracker.
* `assets/js/portal.js` provides shared Admin and Department Head page helpers.
* Active pages: Staff (dashboard, create request, request history, remarks, profile), Department Head (dashboard), and Admin (dashboard, requisitions, inventory, suppliers, users, remarks, audit log).

## Tests

`tests/` runs against SQLite. The workflow tests cover per-item decisions, supplier department matching and email outcomes, stock handling, Admin supplier management and role boundaries.
