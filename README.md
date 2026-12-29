# ParkWise – Smart Car Parking Management System (C + Optional Backend & DB)

A clean, modular, viva-ready **C99 console application** for managing a 20-slot parking lot with persistent file storage, plus an **optional zero-dependency Python REST API backend and SQLite database**.

## Two Parts
1. **Mandatory College Project (Pure C99):** `include/` + `src/` — structures, functions, pointers, input validation, and file handling (`data/slots.txt`, `data/history.txt`, `data/meta.txt`, `data/occupancy_report.txt`).
2. **Optional Backend & Database (Python stdlib + SQLite):** `backend/` — REST API server (`http://127.0.0.1:8000`), normalized relational SQLite schema (`data/parkwise.db`), PBKDF2-hashed admin login, bearer sessions, and a C-file sync utility.

## Features
- **Admin Login** with 3-attempt lockout (`admin` / `park123` demo credentials)
- **Visual Parking Lot Map** showing total, occupied, and available slots
- **Dedicated Zones**: Car slots `1–14` (Rs. 30/hr) and Bike slots `15–20` (Rs. 15/hr)
- **Park a Vehicle** with automatic nearest-free-slot allocation & duplicate blocking
- **Unique Parking Tickets** (`PW-1001`, `PW-1002`, …) with View / Reprint option
- **Case-Insensitive Search** by registration number
- **Checkout & Billing** (automatic elapsed time rounded up, min 1 hr, **or** manual hours for demo)
- **Parking History** with completed checkouts and total revenue
- **Occupancy & Revenue Report** displayed on screen and saved to `data/occupancy_report.txt`
- **Permanent Storage** via C text files *and* SQLite database (syncable both ways!)
- **Strict Input Validation** in both the C app and REST API

## Folder Structure

```text
Parkwise/
├── include/
│   └── parkwise.h          # C99 constants, structs, and function prototypes
├── src/
│   ├── main.c              # Entry point and main menu loop
│   ├── auth.c              # Admin login
│   ├── parking.c           # Core parking, ticket, search, and checkout logic
│   ├── storage.c           # Persistent text-file handling
│   ├── report.c            # History table and occupancy/revenue report
│   └── utils.c             # Safe input validation and timestamp formatting
├── backend/
│   ├── schema.sql          # Relational SQLite schema (zones, slots, tickets, admins, sessions, meta)
│   ├── database.py         # Thread-safe SQLite repository, validation, PBKDF2 auth
│   ├── server.py           # Zero-dependency REST API HTTP server
│   ├── sync_c_data.py      # Import/export bridge between data/*.txt and data/parkwise.db
│   └── test_backend.py     # Automated API, DB constraint, and sync tests
├── data/                   # Runtime text files and parkwise.db
├── docs/
│   ├── PROJECT_REPORT.md   # 10-section academic project report
│   ├── VIVA_GUIDE.md       # Learning Mode explanations & viva Q&A
│   └── BACKEND_API.md      # SQLite schema diagram, API reference & sync guide
├── Makefile
└── README.md
```

## Build & Run — C99 Console Project

```bash
gcc -std=c99 -Wall -Wextra -Wpedantic -Werror -Iinclude src/main.c src/auth.c src/parking.c src/storage.c src/report.c src/utils.c -o parkwise.exe
./parkwise.exe
```

*(Or run `make && ./parkwise.exe`. On Linux/macOS, omit `.exe`.)*

## Run — REST API Backend & SQLite Database

Requires Python 3 (no `pip install` needed):

```powershell
# Start REST API server on http://127.0.0.1:8000 (auto-creates data/parkwise.db)
python backend/server.py

# Run backend & database test suite
python -m unittest backend.test_backend -v

# Optional: sync data between C99 text files and SQLite
python backend/sync_c_data.py import
python backend/sync_c_data.py export
```

## Default Demo Login
- **Username:** `admin`
- **Password:** `park123`

*(In the C99 console app, credentials are plaintext classroom constants. In the Python + SQLite backend, passwords are stored as salted PBKDF2-HMAC-SHA256 hashes and can be overridden via `PARKWISE_ADMIN_PASSWORD`.)*

## Documentation
- 10-section academic report: [docs/PROJECT_REPORT.md](docs/PROJECT_REPORT.md)
- Learning Mode & viva Q&A: [docs/VIVA_GUIDE.md](docs/VIVA_GUIDE.md)
- Backend API & SQLite guide: [docs/BACKEND_API.md](docs/BACKEND_API.md)
