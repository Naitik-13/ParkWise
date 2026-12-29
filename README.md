# ParkWise – Smart Car Parking Management System (C)

A clean, modular, viva-ready C99 console application for managing a 20-slot parking lot with persistent file storage.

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
- **Permanent File Storage** across restarts (`data/slots.txt`, `data/history.txt`, `data/meta.txt`)
- **Strict Input Validation** using `fgets` + `strtol` (no crashes or infinite loops)

## Folder Structure

```text
Parkwise/
├── include/
│   └── parkwise.h      # Constants, structs, and function prototypes
├── src/
│   ├── main.c          # Entry point and main menu loop
│   ├── auth.c          # Admin login
│   ├── parking.c       # Core parking, ticket, search, and checkout logic
│   ├── storage.c       # Persistent file handling
│   ├── report.c        # History table and occupancy/revenue report
│   └── utils.c         # Safe input validation and timestamp formatting
├── data/               # Created/updated automatically at runtime
├── docs/
│   ├── PROJECT_REPORT.md   # 10-section academic project report
│   └── VIVA_GUIDE.md       # Learning Mode explanations & viva Q&A
├── Makefile
└── README.md
```

## Build & Run

### Using GCC directly (Windows / Linux / macOS)
```bash
gcc -std=c99 -Wall -Wextra -Wpedantic -Werror -Iinclude src/main.c src/auth.c src/parking.c src/storage.c src/report.c src/utils.c -o parkwise.exe
./parkwise.exe
```

*(On Linux/macOS, you can output `-o parkwise` and run `./parkwise`.)*

### Using Make (optional)
```bash
make
./parkwise.exe
```

## Default Demo Login
- **Username:** `admin`
- **Password:** `park123`

*(Classroom demo only — production systems must hash passwords.)*

## Documentation
- Full 10-section project report: [docs/PROJECT_REPORT.md](docs/PROJECT_REPORT.md)
- Function-by-function Learning Mode & viva guide: [docs/VIVA_GUIDE.md](docs/VIVA_GUIDE.md)
