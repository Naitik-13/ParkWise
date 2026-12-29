# ParkWise – Smart Car Parking Management System

[![CI](https://github.com/Naitik-13/ParkWise/actions/workflows/ci.yml/badge.svg)](https://github.com/Naitik-13/ParkWise/actions/workflows/ci.yml)
[![Pages](https://github.com/Naitik-13/ParkWise/actions/workflows/pages.yml/badge.svg)](https://naitik-13.github.io/ParkWise/)

**Live Interactive Demo:** https://naitik-13.github.io/ParkWise/ *(Admin demo login: `admin` / `park123` — runs in browser `localStorage`)*

## Three Parts
1. **Mandatory College Project (Pure C99):** `include/` + `src/` — structures, functions, pointers, input validation, and file handling (`data/slots.txt`, `data/history.txt`, `data/meta.txt`, `data/occupancy_report.txt`).
2. **Optional Backend & Database (Python stdlib + SQLite):** `backend/` — REST API server (`http://127.0.0.1:8000`), relational SQLite database (`data/parkwise.db`), admin and customer accounts, hashed passwords, bearer sessions, account-scoped payment/insurance records, and a C-file sync utility.
3. **Interactive Web Demo (GitHub Pages):** `web/` — static parking dashboard plus a customer portal. The portal uses the local backend when run locally; GitHub Pages does not host shared database or account services.

## Features
- **Admin Login** with 3-attempt lockout (`admin` / `park123` demo credentials)
- **Customer Accounts** with self-sign-up, hashed passwords, persistent sessions, and private profile records
- **Payment Portal** with account-scoped, simulated payment records (no live charges or card data)
- **Insurance Portal** with account-scoped demo policy details and renewal tracking (no insurer connection)
- **Visual Parking Lot Map** showing total, occupied, and available slots
- **Dedicated Zones**: Car slots `1–14` (Rs. 30/hr) and Bike slots `15–20` (Rs. 15/hr)
- **Park a Vehicle** with automatic nearest-free-slot allocation & duplicate blocking
- **Unique Parking Tickets** (`PW-1001`, `PW-1002`, …) with View / Reprint option
- **Case-Insensitive Search** by registration number (and Ticket ID lookup)
- **Checkout & Billing** (automatic elapsed time rounded up, min 1 hr, **or** manual hours for demo)
- **Parking History** with completed checkouts and total revenue
- **Occupancy & Revenue Report** displayed on screen and exported as `occupancy_report.txt`
- **Permanent Storage** via C text files, SQLite database (syncable both ways), and browser `localStorage` in the web demo
- **Automated CI** compiling strict ISO C99 and running backend/DB tests on every push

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
├── web/
│   ├── index.html          # GitHub Pages interactive demo UI
│   ├── styles.css          # Responsive dashboard styling
│   └── app.js              # Client-side state & localStorage persistence
│   ├── account.html        # Customer profile, payment, and insurance portal
│   ├── account.css         # Customer portal styling
│   └── account.js          # Customer portal API client
├── .github/workflows/
│   ├── ci.yml              # Builds/smoke-tests C99 app + runs Python backend tests
│   └── pages.yml           # Deploys web/ to GitHub Pages
├── data/                   # Runtime text files and parkwise.db (gitignored)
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

# Open the customer portal in a browser:
# http://127.0.0.1:8000/account.html

# Run backend & database test suite
python -m unittest backend.test_backend -v

# Optional: sync data between C99 text files and SQLite
python backend/sync_c_data.py import
python backend/sync_c_data.py export
```

The backend seeds a fictional customer account for a quick portal walkthrough:

- **Username:** `demo`
- **Password:** `demo12345`

You can also create separate customer accounts from the portal. Each account sees only its own profile, payment records, and insurance policies. Payment and insurance entries are classroom demo records; do not enter real card, bank, or policy information. GitHub Pages remains a static demo. Shared online accounts require a separately hosted backend and database.

## Default Demo Login
- **Username:** `admin`
- **Password:** `park123`

*(In the C99 console app and static web demo, credentials are demo constants. In the Python + SQLite backend, passwords are stored as salted PBKDF2-HMAC-SHA256 hashes and can be overridden via `PARKWISE_ADMIN_PASSWORD`.)*

## Documentation
- 10-section academic report: [docs/PROJECT_REPORT.md](docs/PROJECT_REPORT.md)
- Learning Mode & viva Q&A: [docs/VIVA_GUIDE.md](docs/VIVA_GUIDE.md)
- Backend API & SQLite guide: [docs/BACKEND_API.md](docs/BACKEND_API.md)
