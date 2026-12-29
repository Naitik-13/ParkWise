# ParkWise – Backend API & SQLite Database Guide

> **Academic Note:** Your college's **mandatory C99 project** lives in `include/` and `src/` and uses plain text file handling (`data/*.txt`). The `backend/` folder adds an **optional REST API backend and relational SQLite database** using only Python's standard library (zero `pip install` needed).

---

## 1. Architecture Overview

```text
Client (curl / Postman / Future Web UI)
        │  HTTP + JSON (Bearer Token)
        ▼
backend/server.py       # ThreadingHTTPServer REST API (127.0.0.1:8000)
        │
        ▼
backend/database.py     # Validation, PBKDF2 auth, transactions, parameterized SQL
        │
        ▼
data/parkwise.db        # SQLite database (defined by backend/schema.sql)

        ▲
        │  import / export
        ▼
backend/sync_c_data.py  # Bridges data/*.txt (C99 app) ↔ data/parkwise.db
```

---

## 2. Database Schema (`backend/schema.sql`)

```mermaid
erDiagram
    ZONES ||--o{ PARKING_SLOTS : contains
    ZONES ||--o{ TICKETS : prices
    PARKING_SLOTS ||--o{ TICKETS : records
    PARKING_SLOTS o|--o| TICKETS : active_ticket_id
    ADMINS ||--o{ SESSIONS : owns

    ZONES {
        text code PK "CAR | BIKE"
        text label
        int rate_per_hour "30 or 15"
        int slot_start
        int slot_end
    }
    PARKING_SLOTS {
        int slot_no PK "1..20"
        text zone_code FK
        int is_occupied "0 or 1"
        int active_ticket_id FK "NULL when free"
    }
    TICKETS {
        int ticket_id PK ">= 1001"
        int slot_no FK
        text zone_code FK
        text reg_no "unique when ACTIVE"
        text owner_name
        int entry_time
        int exit_time "NULL when ACTIVE"
        int hours "1..720 or NULL"
        int rate_per_hour
        int total_charge "NULL when ACTIVE"
        text status "ACTIVE | COMPLETED"
    }
    META {
        text key PK "next_ticket_id"
        text value
    }
    ADMINS {
        int id PK
        text username UK
        text password_hash "PBKDF2-SHA256"
        int failed_attempts
        int locked_until
        int created_at
    }
    SESSIONS {
        text token_hash PK "SHA-256"
        int admin_id FK
        int created_at
        int expires_at
    }
```

### Database Integrity & Security Features
- **Foreign keys enabled** (`PRAGMA foreign_keys = ON`) with **WAL mode** (`PRAGMA journal_mode = WAL`).
- **Check constraints** guarantee valid occupancy states (an occupied slot must have `active_ticket_id`, a completed ticket must have `exit_time`, `hours`, and `total_charge`).
- **Partial unique index** (`idx_tickets_active_reg`) prevents the same vehicle from being parked twice at the same time while still allowing re-entry after checkout.
- **Parameterized SQL queries** (`?` placeholders) prevent SQL injection.
- **Salted password hashing** (`PBKDF2-HMAC-SHA256`, 200,000 iterations) and **SHA-256 hashed session tokens** (raw bearer tokens are never stored in the database).
- **3-attempt lockout**: 3 consecutive failed logins lock the account for 300 seconds (5 minutes), matching the C99 app's security behavior. Failed attempts commit even when raising `401`/`423` errors.
- **Atomic `BEGIN IMMEDIATE` transactions** prevent duplicate slot assignment or ticket ID collisions across concurrent requests.

---

## 3. Running the Backend Server

```powershell
python backend/server.py
```

By default it listens on `http://127.0.0.1:8000` and initializes `data/parkwise.db` automatically.

### Optional Environment Variables
| Variable | Default | Purpose |
| --- | --- | --- |
| `PARKWISE_HOST` | `127.0.0.1` | Server bind address |
| `PARKWISE_PORT` | `8000` | Server TCP port |
| `PARKWISE_ADMIN_PASSWORD` | `park123` | Initial seeded admin password (used only when `admins` table is empty) |
| `PARKWISE_ALLOWED_ORIGIN` | *(empty)* | Optional CORS origin (e.g., `http://localhost:5173`) |

---

## 4. REST API Endpoints

### Public Endpoints
| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/` | Lists available API endpoints |
| `GET` | `/api/health` | Database health check (`status`, `total_slots`, `next_ticket_id`) |
| `POST` | `/api/auth/login` | Authenticates admin and returns a 24-hour Bearer token |

### Protected Endpoints (`Authorization: Bearer <token>`)
| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/api/auth/me` | Returns logged-in admin details and token expiry |
| `POST` | `/api/auth/logout` | Revokes the active session token |
| `GET` | `/api/slots` | All 20 slots with zone occupancy summary |
| `GET` | `/api/slots/status` | Detailed occupied vehicles + available car/bike slot lists |
| `POST` | `/api/vehicles/park` | Parks a vehicle (`vehicle_type`, `reg_no`, `owner_name`) → HTTP `201` |
| `GET` | `/api/vehicles/search?reg=<REG>` | Case-insensitive lookup for an active vehicle |
| `GET` | `/api/tickets/<ID_OR_REG>` | Fetches ticket by `PW-1001`, `1001`, or active registration number |
| `POST` | `/api/vehicles/checkout` | Checks out a vehicle (`reg_no`, `billing_mode`: `"auto"` / `"manual"`, optional `hours`) |
| `GET` | `/api/history` | All completed checkouts + car/bike counts + total revenue |
| `GET` | `/api/reports/occupancy` | Live occupancy & revenue report (add `?export=1` to write `data/occupancy_report.txt`) |

### Quick PowerShell Example

```powershell
# 1. Login and capture Bearer token
$login = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/auth/login `
  -ContentType "application/json" `
  -Body '{"username":"admin","password":"park123"}'
$headers = @{ Authorization = "Bearer $($login.token)" }

# 2. Park a car
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/vehicles/park `
  -Headers $headers -ContentType "application/json" `
  -Body '{"vehicle_type":"CAR","reg_no":"MH12AB1234","owner_name":"Rahul Sharma"}'

# 3. View occupancy report and export data/occupancy_report.txt
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/reports/occupancy?export=1" -Headers $headers

# 4. Checkout (manual 3 hours -> Rs. 90)
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/vehicles/checkout `
  -Headers $headers -ContentType "application/json" `
  -Body '{"reg_no":"MH12AB1234","billing_mode":"manual","hours":3}'
```

---

## 5. Syncing Between the C99 App and SQLite

Use [sync_c_data.py](../backend/sync_c_data.py) to move data cleanly in either direction:

```powershell
# Import C99 text files (data/*.txt) into SQLite (data/parkwise.db)
python backend/sync_c_data.py import

# Export SQLite (data/parkwise.db) back to C99 text files (data/*.txt)
python backend/sync_c_data.py export
```

---

## 6. Running Automated Tests

```powershell
python -m unittest backend.test_backend -v
```
