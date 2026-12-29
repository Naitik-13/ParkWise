# ParkWise – Smart Car Parking Management System Using C

**Academic Project Report (First-Year C Programming)**

> **Note:** If your college requires slightly different section titles for the 10 mandatory sections, you can rename the headings below while keeping all technical details accurate to the real code.

---

## 1. Title Page & Abstract

- **Project Title:** ParkWise – Smart Car Parking Management System Using C
- **Language:** C (ISO C99 Standard)
- **Tools Used:** Visual Studio Code, GCC (MinGW 6.3.0), Git
- **Submission Term:** January 2027

### Abstract
**ParkWise** is a menu-driven, modular console application written in C that digitizes everyday parking lot management. It manages **20 total slots** split into dedicated **Car (Slots 1–14, Rs. 30/hr)** and **Bike (Slots 15–20, Rs. 15/hr)** zones. Using structures, functions, pointers, arrays, input validation, and persistent text-file storage, ParkWise handles admin login, automatic slot allocation, ticket generation and reprinting, case-insensitive vehicle search, checkout billing, parking history, and occupancy/revenue reporting. All active vehicles, unique ticket IDs, and completed checkout records survive program restarts.

---

## 2. Introduction

Finding and tracking empty parking spaces manually with paper slips is slow, error-prone, and makes daily revenue calculation difficult. Computers simplify this task by storing structured records, validating user input immediately, and saving transactions permanently.

ParkWise demonstrates how core first-year C programming concepts—`struct`, modular `.h`/`.c` files, pointers, arrays, strings, time functions, and file handling (`fopen`, `fgets`, `fprintf`, `sscanf`, `fclose`)—combine into a reliable real-world management tool.

---

## 3. Problem Statement

Manual parking registers suffer from four common problems:
1. **No live slot visibility:** Staff cannot instantly see which car or bike slots are free.
2. **Duplicate or lost records:** Vehicles can be entered twice by mistake, and paper slips get misplaced.
3. **Billing mistakes:** Calculating hourly parking charges manually leads to inconsistent fees.
4. **No permanent history or reporting:** Daily checkouts and total revenue cannot be retrieved reliably once the register is closed or lost.

ParkWise solves these issues through automated slot assignment, duplicate registration blocking, standardized hourly billing, and persistent text-file storage.

---

## 4. Objectives

The main objectives of ParkWise are:
1. Restrict access using an admin login with a maximum of **3 attempts**.
2. Display total capacity as both a **visual slot map** and a **detailed occupied/available list**.
3. Park Cars and Bikes into dedicated zones with automatic nearest-free-slot assignment.
4. Generate unique, non-repeating parking tickets (`PW-1001`, `PW-1002`, …) and allow ticket reprinting.
5. Search currently parked vehicles by registration number (case-insensitive).
6. Check out vehicles, compute charges accurately (**minimum 1 hour**, partial hours rounded up), and offer a manual-hours mode for classroom demonstration.
7. Maintain a permanent parking history and generate/export an occupancy and revenue report.
8. Prevent crashes and corrupted files through strict input validation and safe error handling.

---

## 5. System Requirements

### Hardware Requirements
- **Processor:** Any x86/x64 PC (Intel Core i3 / AMD Ryzen 3 or equivalent)
- **RAM:** 512 MB minimum (4 GB+ recommended for VS Code)
- **Storage:** Less than 5 MB for source code, executable, and text data files

### Software Requirements
- **Operating System:** Windows 10/11 (also compiles on Linux/macOS with standard GCC)
- **Compiler:** GCC / MinGW (verified on `gcc.exe (MinGW.org GCC-6.3.0-1) 6.3.0`)
- **Code Editor:** Visual Studio Code (with Microsoft C/C++ extension)
- **Version Control:** Git (verified on `git version 2.56.1.windows.2`)
- **Diagram Tool:** Draw.io (optional, for exporting the flowchart below as PNG/PDF)

---

## 6. System Design & Flowchart

### 6.1 Modular Architecture

```text
Parkwise/
├── include/
│   └── parkwise.h      # Constants, structs, and function prototypes
├── src/
│   ├── main.c          # Entry point & menu loop
│   ├── auth.c          # Admin login (3 attempts max)
│   ├── parking.c       # Slot map, park, ticket, search, checkout, billing
│   ├── storage.c       # Persistent file handling (load/save/append)
│   ├── report.c        # History viewer & occupancy/revenue report
│   └── utils.c         # Input validation, trimming, uppercase, time formatting
├── data/               # Runtime text files created automatically
│   ├── slots.txt       # Currently parked vehicles
│   ├── history.txt     # Completed checkout records
│   ├── meta.txt        # Next unique ticket ID counter
│   └── occupancy_report.txt  # Exported latest report
├── docs/               # Project report and viva guide
├── Makefile            # Automated GCC build rule
└── README.md           # Project overview and usage instructions
```

### 6.2 Program Flowchart

```mermaid
flowchart TD
    A(["Start ParkWise"]) --> B["ensure_data_dir()"]
    B --> C["admin_login() (max 3 attempts)"]
    C -->|"Failed 3 times"| D(["Display Locked & Exit (code 1)"])
    C -->|"Success"| E["load_slots() & load_next_ticket_id()"]
    E --> F["Display Main Menu (1-9)"]
    F --> G{"User Choice"}
    G -->|"1"| H["display_slot_map()"]
    G -->|"2"| I["display_slot_status()"]
    G -->|"3"| J["park_vehicle() -> print_ticket() -> save_slots()"]
    G -->|"4"| K["reprint_ticket()"]
    G -->|"5"| L["search_vehicle()"]
    G -->|"6"| M["checkout_vehicle() -> append_history() -> save_slots()"]
    G -->|"7"| N["display_parking_history()"]
    G -->|"8"| O["generate_occupancy_report() -> save report file"]
    G -->|"9"| P["save_slots() & save_next_ticket_id()"]
    H --> F
    I --> F
    J --> F
    K --> F
    L --> F
    M --> F
    N --> F
    O --> F
    P --> Q(["Exit (code 0)"])
```

*(Tip for Draw.io: recreate the exact flowchart above using Start/End ovals, Process rectangles, and the Decision diamond, then export it as an image for your printed report.)*

### 6.3 Data Structures

1. **`ParkingSlot`** (20-element array representing the lot):
   - `slot_no` (`int`): 1-based physical slot number (1–20)
   - `is_occupied` (`int`): `0` for free, `1` for occupied
   - `ticket_id` (`int`): unique numeric ticket ID (e.g., `1001`, displayed as `PW-1001`)
   - `reg_no` (`char[20]`): uppercase registration number
   - `owner_name` (`char[40]`): vehicle owner's full name
   - `vehicle_type` (`char[10]`): `"CAR"` or `"BIKE"`
   - `entry_time` (`long`): Unix epoch timestamp of entry

2. **`HistoryRecord`** (one completed checkout):
   - `ticket_id`, `slot_no`, `reg_no`, `owner_name`, `vehicle_type`
   - `entry_time`, `exit_time` (`long`)
   - `hours`, `rate_per_hour`, `total_charge` (`int`)

### 6.4 Persistent File Formats

Pipe-delimited (`|`) plain text files make records human-readable and allow spaces inside owner names. Input validation blocks users from typing `|` so file parsing cannot be corrupted.

| File | Purpose | Format |
| --- | --- | --- |
| `data/slots.txt` | Currently parked vehicles | `ticket_id\|slot_no\|vehicle_type\|reg_no\|owner_name\|entry_time` |
| `data/history.txt` | Completed checkouts | `ticket_id\|slot_no\|vehicle_type\|reg_no\|owner_name\|entry_time\|exit_time\|hours\|rate\|charge` |
| `data/meta.txt` | Next ticket ID counter | Single integer (starts at `1001`) |
| `data/occupancy_report.txt` | Latest exported report | Formatted text summary |

---

## 7. Implementation

### 7.1 Compilation Command

```bash
gcc -std=c99 -Wall -Wextra -Wpedantic -Werror -Iinclude src/main.c src/auth.c src/parking.c src/storage.c src/report.c src/utils.c -o parkwise.exe
```

Compiling with `-Wall -Wextra -Wpedantic -Werror` verified **zero errors and zero warnings** under strict ISO C99 rules.

### 7.2 Key Modules Summary

- **`src/main.c`**: Coordinates startup (`ensure_data_dir`, `admin_login`, `load_slots`, `load_next_ticket_id`), displays the 9-option menu, routes choices via `switch`, and saves state cleanly on exit.
- **`src/auth.c`**: Validates demo credentials (`admin` / `park123`) for up to `MAX_LOGIN_ATTEMPTS` (3) tries and returns `1` (success) or `0` (lockout).
- **`src/utils.c`**: Replaces unsafe raw `scanf` with `fgets`-based input readers (`read_line`, `read_int_in_range`, `read_safe_text`, `read_reg_number`). Handles buffer overflow flushing, whitespace trimming, uppercase normalization, and `strftime` timestamp formatting.
- **`src/storage.c`**: Initializes default empty slots, loads/saves occupied slots in `slots.txt`, persists the ticket counter in `meta.txt`, appends completed records to `history.txt`, and aggregates checkout totals for reports.
- **`src/parking.c`**: Implements slot pricing (`get_rate_for_type`, `calculate_charge`), zone-aware allocation (`find_available_slot`), case-insensitive lookup (`find_vehicle_by_reg`), visual map and detail tables, ticket printing/reprinting, parking, and checkout (writing history before freeing the slot).
- **`src/report.c`**: Displays the tabular parking history with total revenue and prints/exports the live occupancy & revenue report.

### 7.3 Safe Billing Logic
- **Automatic mode:** Computes `elapsed_sec = exit_time - entry_time`. If `elapsed_sec <= 0`, bills `1` hour; otherwise rounds up with integer ceiling division `(elapsed_sec + 3599) / 3600`.
- **Manual mode:** Accepts `1` to `720` hours so an examiner can immediately verify multi-hour fee calculations during the viva.
- All currency values use integer `int` rupees (avoiding floating-point rounding bugs).

---

## 8. Testing & Verification

All tests were executed against the compiled `parkwise.exe` binary built with `-std=c99 -Wall -Wextra -Wpedantic -Werror`.

| Test Case | Input / Action | Expected Result | Actual Result |
| --- | --- | --- | --- |
| Login lockout | 3 invalid username/password pairs | `[Locked]` message, exit code `1` | **PASS** (exit code `1`) |
| Invalid menu choices | `abc`, empty line, `99`, `0`, `-5` | Clear error message, no crash or infinite loop | **PASS** |
| Empty lot map & status | Options `1` and `2` on fresh start | `0/20` occupied, Cars `1–14` & Bikes `15–20` free | **PASS** |
| Registration validation | `ab`, `MH 12`, `MH\|12` | Rejected with clear error messages | **PASS** |
| Pipe character safety | Owner name `Rahul\|Bad` | Rejected (`'|' character is not allowed`) | **PASS** |
| Case normalization & parking | Car `mh12ab1234`, Owner `Rahul Sharma` | Stored as `MH12AB1234`, Slot `1`, Ticket `PW-1001` | **PASS** |
| Duplicate registration block | Park `MH12AB1234` again | Rejected (`already parked inside`) | **PASS** |
| Bike zone allocation | Bike `KA05XY9999` | Assigned Slot `15` (first bike slot), Ticket `PW-1002` | **PASS** |
| Search (case-insensitive) | `ka05xy9999` and `XX00ZZ0000` | First found at Slot `15`; second reports `[Not Found]` | **PASS** |
| Ticket reprint | Option `4` with `dl01cd5678` | Prints aligned 44-char ASCII ticket for `PW-1003` | **PASS** |
| Restart persistence | Exit (option `9`), relaunch, view slots & park `TN09EF1111` | All 3 active vehicles restored; new ticket is `PW-1004` in Slot `3` | **PASS** |
| Manual checkout math | Checkout `MH12AB1234` with `3` manual hours | `3 × Rs. 30 = Rs. 90`, Slot `1` freed | **PASS** |
| Auto checkout math | Checkout `KA05XY9999` in automatic mode | Minimum `1 hr × Rs. 15 = Rs. 15`, Slot `15` freed | **PASS** |
| Double checkout block | Checkout `MH12AB1234` again | Reports `[Not Found]` | **PASS** |
| History & revenue report | Options `7` and `8` | `2` checkouts, `Rs. 105` total revenue, `data/occupancy_report.txt` saved | **PASS** |
| Full zone edge case | Fill all 6 bike slots, try parking 7th bike | Reports `[Full] No BIKE slots are currently available.` | **PASS** |

---

## 9. Limitations & Future Scope

### Current Limitations
- Single-user local console interface (no network or multi-terminal concurrency).
- Fixed capacity of 20 slots defined at compile time in `include/parkwise.h`.
- Demo admin credentials (`admin` / `park123`) are stored as plaintext constants in `src/auth.c` rather than hashed values.
- Password input is echoed as normal text because standard C99 does not provide masked terminal input.

### Future Enhancements
- Load configurable slot counts, pricing rates, and hashed admin credentials from a settings file.
- Add vehicle search by Ticket ID or owner name and filter history by date range.
- Export monthly billing summaries as CSV for spreadsheet analysis.
- Integrate a lightweight web or GUI dashboard or hardware sensors (IR/ultrasonic) for automated slot detection.

---

## 10. Conclusion & References

### Conclusion
ParkWise successfully fulfills all project requirements using clean, portable ISO C99 code. By organizing logic across six focused modules with a shared header, the application stays easy to read, debug, extend, and explain during a viva examination. Strict compilation verified zero warnings, and automated multi-session testing confirmed accurate billing, robust input validation, zone-based slot allocation, and reliable file persistence across restarts.

### References
1. Brian W. Kernighan and Dennis M. Ritchie, *The C Programming Language* (2nd Edition), Prentice Hall.
2. E. Balagurusamy, *Programming in ANSI C*, McGraw Hill Education.
3. ISO/IEC 9899:1999 (C99) Standard Library Reference (`stdio.h`, `stdlib.h`, `string.h`, `ctype.h`, `time.h`).
4. GCC Online Documentation – Warning & Standard Options (`-std=c99 -Wall -Wextra -Wpedantic -Werror`), GNU Project.
