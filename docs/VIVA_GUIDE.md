# ParkWise – Learning Mode & Viva Preparation Guide

Use this guide to explain every module and function confidently in front of your professor.

---

## Quick Project Elevator Pitch

> "ParkWise is a modular C99 console application for smart parking management with 20 slots split into Car (1–14, Rs. 30/hr) and Bike (15–20, Rs. 15/hr) zones. It uses `struct` arrays, modular `.h`/`.c` files, pointers, safe `fgets`-based input validation, and persistent text files (`slots.txt`, `history.txt`, `meta.txt`, and `occupancy_report.txt`). It compiled with zero warnings under `-std=c99 -Wall -Wextra -Wpedantic -Werror`."

---

## Function-by-Function Breakdown (Learning Mode)

### Module 1: `include/parkwise.h`
- **What it does:** Defines shared constants (`TOTAL_SLOTS`, rates, file paths), structs (`ParkingSlot`, `HistoryRecord`), and function prototypes.
- **Why we created it:** So every `.c` file agrees on the exact same data layout and function signatures without duplicating code.
- **C concepts used:** Header guards (`#ifndef` / `#define` / `#endif`), `#define` macros, `typedef struct`, function declarations.

---

### Module 2: `src/utils.c` (Shared Input & Formatting Helpers)

#### `trim_whitespace(char *str)`
- **What:** Removes leading and trailing spaces/tabs/newlines in place.
- **Why:** Prevents `" admin "` or trailing spaces from breaking comparisons or file parsing.
- **Parameters:** `char *str` — string to clean (modified directly via pointer).
- **Returns:** `void`.
- **C concepts:** Pointers, character arrays, `isspace()`, `strlen()`, in-place loops.
- **Connects to:** Called by `read_line()`, `storage.c`, `parking.c`, and `report.c`.

#### `to_upper_str(char *str)`
- **What:** Converts every character in `str` to uppercase.
- **Why:** So `mh12ab1234` and `MH12AB1234` are always treated as the same vehicle.
- **Parameters:** `char *str` — string to convert.
- **Returns:** `void`.
- **C concepts:** `toupper()`, casting `char` to `unsigned char` (avoids undefined behavior with negative char values).
- **Connects to:** `read_reg_number()` and `find_vehicle_by_reg()`.

#### `read_line(const char *prompt, char *buffer, int size)`
- **What:** Prints a prompt, reads up to `size - 1` chars with `fgets()`, strips `\n`, flushes overflow characters from `stdin`, and trims whitespace.
- **Why:** Raw `scanf()` breaks easily on spaces or leftover newlines; `fgets()` prevents buffer overflows.
- **Parameters:** Prompt text, output buffer, buffer capacity.
- **Returns:** `1` on success, `0` on EOF (Ctrl+Z / closed input).
- **C concepts:** `fgets()`, `getchar()` buffer flushing, `fflush(stdout)`, EOF handling.
- **Connects to:** Used by every interactive module (`auth.c`, `main.c`, `parking.c`).

#### `read_int_in_range(const char *prompt, int min_val, int max_val, int *out_val)`
- **What:** Keeps asking until the user enters a valid integer between `min_val` and `max_val`.
- **Why:** Typing `"abc"` or `99` at a menu must never crash the program or loop forever.
- **Parameters:** Prompt, minimum allowed int, maximum allowed int, pointer to store result.
- **Returns:** `1` on valid input, `0` on EOF.
- **C concepts:** `strtol()` with `endptr` error checking, pass-by-reference (`int *out_val`), `while (1)` validation loop.
- **Connects to:** `main.c` (menu choice) and `parking.c` (vehicle type, billing mode, manual hours).

#### `read_safe_text(const char *prompt, char *buffer, int size)`
- **What:** Reads non-empty text and rejects the `|` character.
- **Why:** Because our `.txt` data files use `|` as the column separator; allowing `|` inside an owner's name would corrupt parsing.
- **Parameters:** Prompt, output buffer, buffer size.
- **Returns:** `1` on success, `0` on EOF.
- **C concepts:** `strchr()` string search, loops.
- **Connects to:** `park_vehicle()` (owner name).

#### `read_reg_number(const char *prompt, char *buffer, int size)`
- **What:** Reads a registration number, uppercases it, checks length `>= 4`, and allows only letters, digits, or `-`.
- **Why:** Prevents messy or invalid plates like `"ab"`, `"MH 12"`, or `"MH|12"`.
- **Parameters:** Prompt, output buffer, buffer size.
- **Returns:** `1` on success, `0` on EOF.
- **C concepts:** `isalnum()`, loops, normalization.
- **Connects to:** `park_vehicle()`, `search_vehicle()`, `reprint_ticket()`, `checkout_vehicle()`.

#### `format_timestamp(long epoch_sec, char *buffer, int size)`
- **What:** Converts raw Unix seconds (e.g., `1798546976`) into readable `"YYYY-MM-DD HH:MM"`.
- **Why:** Computers store time as epoch integers, but humans need readable dates on tickets and reports.
- **Parameters:** Timestamp seconds, output buffer, buffer size.
- **Returns:** `void`.
- **C concepts:** `time_t`, `struct tm`, `localtime()`, `strftime()`.
- **Connects to:** `parking.c` and `report.c`.

---

### Module 3: `src/auth.c`

#### `admin_login(void)`
- **What:** Prompts for username and password up to 3 times against demo credentials (`admin` / `park123`).
- **Why:** Prevents unauthorized users from opening the main menu.
- **Parameters:** None.
- **Returns:** `1` if authenticated, `0` if locked out or EOF.
- **C concepts:** `strcmp()`, `for` loop with fixed retry limit, preprocessor constants.
- **Connects to:** Called once at startup by `main()`.

---

### Module 4: `src/storage.c` (File Handling Layer)

#### `ensure_data_dir(void)`
- **What:** Creates the `data/` directory if missing.
- **Why:** So `fopen("data/slots.txt", "w")` never fails on a brand-new folder.
- **C concepts:** Conditional compilation (`#ifdef _WIN32`), `_mkdir()` / `mkdir()`.

#### `init_default_slots(ParkingSlot slots[TOTAL_SLOTS])`
- **What:** Resets all 20 slots to unoccupied with slot numbers `1..20` (`CAR` for `1..14`, `BIKE` for `15..20`).
- **Why:** Ensures no garbage values remain in memory before loading saved data.
- **C concepts:** Arrays of `struct`, loops, `strncpy()` with null termination.

#### `load_slots(ParkingSlot slots[TOTAL_SLOTS])`
- **What:** Initializes empty slots, then reads `data/slots.txt` line by line and marks saved vehicles as occupied.
- **Why:** Restores active parked vehicles when ParkWise restarts.
- **C concepts:** `fopen(..., "r")`, `fgets()`, `sscanf()` with `%[^|]` scanset, bounds & duplicate checks, `fclose()`.

#### `save_slots(const ParkingSlot slots[TOTAL_SLOTS])`
- **What:** Writes a header comment and one pipe-delimited line per occupied slot to `data/slots.txt`.
- **Why:** Keeps disk storage in sync with memory after every park or checkout.
- **C concepts:** `const` pointer correctness (promises not to modify array), `fopen(..., "w")`, `fprintf()`.

#### `load_next_ticket_id(void)` / `save_next_ticket_id(int next_id)`
- **What:** Reads and writes the single integer inside `data/meta.txt` (starts at `1001`).
- **Why:** So ticket numbers never reset to `PW-1001` after restarting the program.
- **C concepts:** `fscanf()`, default fallback on missing/corrupt file.

#### `append_history_record(const HistoryRecord *rec)`
- **What:** Appends one completed checkout line to `data/history.txt` (writing a header line if the file is new).
- **Why:** Preserves every past transaction permanently without overwriting older records.
- **C concepts:** Append mode `fopen(..., "a")`, passing a `struct` by `const` pointer (`rec->field`).

#### `load_history_summary(int *total_checkouts, int *total_revenue, int *car_checkouts, int *bike_checkouts)`
- **What:** Scans `data/history.txt` and calculates four totals via output pointers.
- **Why:** C functions return only one value; output pointers let one clean loop return all four stats!
- **C concepts:** Returning multiple values using pointers, file reading loop.
- **Connects to:** Called by `generate_occupancy_report()` in `report.c`.

---

### Module 5: `src/parking.c` (Core Business Logic)

#### `get_rate_for_type(const char *vehicle_type)` & `calculate_charge(const char *vehicle_type, int hours)`
- **What:** Returns Rs. 30 for `CAR` / Rs. 15 for `BIKE`, and multiplies by `hours` (minimum `1` hour).
- **Why:** Keeps pricing rules in one single place so ticket printing and checkout always match.
- **C concepts:** Helper functions, `strcmp()`, integer math.

#### `find_available_slot(const ParkingSlot slots[TOTAL_SLOTS], const char *vehicle_type)`
- **What:** Scans indices `0..13` for Cars or `14..19` for Bikes and returns the first free slot index (or `-1` if full).
- **Why:** Automates nearest-slot assignment and separates Car/Bike zones cleanly.

#### `find_vehicle_by_reg(const ParkingSlot slots[TOTAL_SLOTS], const char *reg_no)`
- **What:** Uppercases a copy of `reg_no` and linearly searches occupied slots for an exact match.
- **Returns:** Matching array index (`0..19`), or `-1` if not found.
- **Connects to:** Reused by `park_vehicle()` (duplicate check), `search_vehicle()`, `reprint_ticket()`, and `checkout_vehicle()`.

#### `display_slot_map()` / `display_slot_status()`
- **What:** Prints either a quick visual `[01:FREE]` / `[01:BUSY]` grid or a detailed table of parked vehicles plus free slot numbers.

#### `print_ticket(const ParkingSlot *slot)`
- **What:** Displays a neatly aligned ASCII ticket box showing ticket ID, slot, vehicle info, entry time, and hourly rate.
- **Connects to:** Reused by both `park_vehicle()` and `reprint_ticket()`.

#### `park_vehicle(ParkingSlot slots[TOTAL_SLOTS], int *next_ticket_id)`
- **What:** Asks vehicle type, checks zone capacity, validates reg number & blocks duplicates, reads owner name, fills the struct, increments `*next_ticket_id`, saves files, and prints the ticket.
- **Why `*next_ticket_id` is a pointer:** So incrementing it updates the caller's variable inside `main()`.

#### `checkout_vehicle(ParkingSlot slots[TOTAL_SLOTS])`
- **What:** Looks up the parked vehicle, offers Automatic (real elapsed time rounded up) or Manual hours (demo), computes charge, appends `HistoryRecord` to `history.txt`, **only then** frees the slot, saves `slots.txt`, and prints the checkout receipt.
- **Why save history before freeing slot:** If writing `history.txt` fails, we abort checkout so no transaction or parked vehicle record is lost!

---

### Module 6: `src/report.c`

#### `display_parking_history(void)`
- **What:** Reads `data/history.txt` line by line and prints a formatted table of completed checkouts plus total count and revenue.

#### `generate_occupancy_report(const ParkingSlot slots[TOTAL_SLOTS])`
- **What:** Calculates current total/car/bike occupancy percentages, combines them with `load_history_summary()`, displays the report, and saves a copy to `data/occupancy_report.txt`.
- **C concepts:** Type casting `(double)` to avoid integer division truncation when computing percentages.

---

### Module 7: `src/main.c`

#### `show_menu(void)` (marked `static`)
- **What:** Prints the 9-option menu.
- **Why `static`:** Keeps it private to `main.c` since no other file needs it.

#### `main(void)`
- **What:** Calls `ensure_data_dir()`, `admin_login()`, `load_slots()`, `load_next_ticket_id()`, runs the menu `while (1)` + `switch` loop, and saves before exiting.

---

## Top 10 Viva Questions & Short Answers

1. **Why did you split the code into `.h` and multiple `.c` files?**
   To keep each module small, readable, reusable, and easy to debug—just like real-world C projects.
2. **Why do you pass `ParkingSlot slots[]` instead of making it a global variable?**
   Passing arrays/pointers explicitly makes data flow clear and avoids accidental modification by unrelated functions.
3. **Why did you use `fgets()` instead of `scanf()`?**
   `scanf("%s")` cannot read spaces, overflows buffers if unchecked, and leaves bad input in `stdin` causing infinite loops. `fgets()` + `strtol()` avoids all three bugs.
4. **How do you make sure ticket IDs don't repeat after restarting?**
   `data/meta.txt` stores the next ticket number (`1001`, `1002`, …) and is updated immediately after every vehicle is parked.
5. **Why did you use a pipe `|` delimiter in your `.txt` files instead of spaces?**
   Owner names can contain spaces (e.g., `"Rahul Sharma"`). Using `|` separates fields cleanly, and `read_safe_text()` blocks users from entering `|`.
6. **How does automatic ceiling billing work?**
   `(elapsed_sec + 3599) / 3600` uses integer math: e.g., `1` second becomes `(3600)/3600 = 1` hr, `3601` seconds becomes `(7200)/3600 = 2` hrs.
7. **Why do you write `history.txt` before clearing the slot during checkout?**
   So if the disk write fails, checkout aborts safely and no vehicle record is lost.
8. **Why do you cast to `(double)` in occupancy percentage?**
   In C, `2 / 20` is integer division giving `0`. Casting to `(double)` gives `0.1`, multiplied by `100.0` gives `10.0%`.
9. **What does `-std=c99 -Wall -Wextra -Wpedantic -Werror` mean?**
   Compile strictly as ISO C99, turn on almost all warnings, enforce standard compliance, and treat any warning as a build error.
10. **What is the difference between `const ParkingSlot slots[]` and `ParkingSlot slots[]`?**
    `const` promises the compiler the function will only read the array (e.g., `search_vehicle`, `save_slots`), not modify it.
