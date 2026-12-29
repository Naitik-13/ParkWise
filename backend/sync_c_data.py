"""Bridge utility to sync ParkWise C99 text files with the SQLite database.

Usage:
    python backend/sync_c_data.py import   # data/*.txt -> data/parkwise.db
    python backend/sync_c_data.py export   # data/parkwise.db -> data/*.txt
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.database import (  # noqa: E402
    CAR_SLOTS,
    DATA_DIR,
    DEFAULT_DB_PATH,
    INITIAL_TICKET_ID,
    RATE_BIKE_PER_HOUR,
    RATE_CAR_PER_HOUR,
    TOTAL_SLOTS,
    ParkWiseDB,
)


def _read_non_comment_lines(path: Path) -> list[str]:
    if not path.exists():
        return []
    lines: list[str] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        cleaned = raw.strip()
        if not cleaned or cleaned.startswith("#"):
            continue
        lines.append(cleaned)
    return lines


def import_c_files_to_db(data_dir: Path = DATA_DIR, db_path: Path = DEFAULT_DB_PATH) -> dict[str, int]:
    """Replace ticket & slot state in SQLite with records from C text files."""
    slots_file = data_dir / "slots.txt"
    history_file = data_dir / "history.txt"
    meta_file = data_dir / "meta.txt"

    active_rows: list[tuple[int, int, str, str, str, int, int]] = []
    seen_slots: set[int] = set()
    seen_active_regs: set[str] = set()
    for line in _read_non_comment_lines(slots_file):
        parts = line.split("|")
        if len(parts) != 6:
            continue
        ticket_id = int(parts[0])
        slot_no = int(parts[1])
        vtype = parts[2].strip().upper()
        reg = parts[3].strip().upper()
        owner = parts[4].strip()
        entry_time = int(parts[5])
        if slot_no < 1 or slot_no > TOTAL_SLOTS or slot_no in seen_slots:
            continue
        if vtype not in ("CAR", "BIKE") or reg in seen_active_regs:
            continue
        if (vtype == "CAR" and slot_no > CAR_SLOTS) or (vtype == "BIKE" and slot_no <= CAR_SLOTS):
            continue
        rate = RATE_CAR_PER_HOUR if vtype == "CAR" else RATE_BIKE_PER_HOUR
        active_rows.append((ticket_id, slot_no, vtype, reg, owner, entry_time, rate))
        seen_slots.add(slot_no)
        seen_active_regs.add(reg)

    history_rows: list[tuple[int, int, str, str, str, int, int, int, int, int]] = []
    for line in _read_non_comment_lines(history_file):
        parts = line.split("|")
        if len(parts) != 10:
            continue
        ticket_id = int(parts[0])
        slot_no = int(parts[1])
        vtype = parts[2].strip().upper()
        reg = parts[3].strip().upper()
        owner = parts[4].strip()
        entry_time = int(parts[5])
        exit_time = int(parts[6])
        hours = int(parts[7])
        rate = int(parts[8])
        charge = int(parts[9])
        if slot_no < 1 or slot_no > TOTAL_SLOTS or vtype not in ("CAR", "BIKE"):
            continue
        history_rows.append(
            (ticket_id, slot_no, vtype, reg, owner, entry_time, exit_time, hours, rate, charge)
        )

    next_ticket_id = INITIAL_TICKET_ID
    meta_lines = _read_non_comment_lines(meta_file)
    if meta_lines and meta_lines[0].isdigit():
        next_ticket_id = max(next_ticket_id, int(meta_lines[0]))

    all_ids = [r[0] for r in active_rows] + [r[0] for r in history_rows]
    if all_ids:
        next_ticket_id = max(next_ticket_id, max(all_ids) + 1)

    db = ParkWiseDB(db_path=db_path)
    with db._write_tx() as conn:  # noqa: SLF001
        conn.execute("UPDATE parking_slots SET is_occupied = 0, active_ticket_id = NULL")
        conn.execute("DELETE FROM tickets")

        for row in history_rows:
            conn.execute(
                """
                INSERT INTO tickets (
                    ticket_id, slot_no, zone_code, reg_no, owner_name,
                    entry_time, exit_time, hours, rate_per_hour, total_charge, status
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'COMPLETED')
                """,
                row,
            )

        for ticket_id, slot_no, vtype, reg, owner, entry_time, rate in active_rows:
            conn.execute(
                """
                INSERT INTO tickets (
                    ticket_id, slot_no, zone_code, reg_no, owner_name,
                    entry_time, exit_time, hours, rate_per_hour, total_charge, status
                )
                VALUES (?, ?, ?, ?, ?, ?, NULL, NULL, ?, NULL, 'ACTIVE')
                """,
                (ticket_id, slot_no, vtype, reg, owner, entry_time, rate),
            )
            conn.execute(
                """
                UPDATE parking_slots
                SET is_occupied = 1, active_ticket_id = ?
                WHERE slot_no = ?
                """,
                (ticket_id, slot_no),
            )

        conn.execute(
            """
            INSERT INTO meta (key, value) VALUES ('next_ticket_id', ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (str(next_ticket_id),),
        )

    return {
        "imported_active": len(active_rows),
        "imported_history": len(history_rows),
        "next_ticket_id": next_ticket_id,
    }


def export_db_to_c_files(data_dir: Path = DATA_DIR, db_path: Path = DEFAULT_DB_PATH) -> dict[str, int]:
    """Export current SQLite records to C-compatible pipe-delimited text files."""
    data_dir.mkdir(parents=True, exist_ok=True)
    db = ParkWiseDB(db_path=db_path)

    with db._read_conn() as conn:  # noqa: SLF001
        active_rows = conn.execute(
            """
            SELECT ticket_id, slot_no, zone_code, reg_no, owner_name, entry_time
            FROM tickets
            WHERE status = 'ACTIVE'
            ORDER BY slot_no ASC
            """
        ).fetchall()
        history_rows = conn.execute(
            """
            SELECT ticket_id, slot_no, zone_code, reg_no, owner_name,
                   entry_time, exit_time, hours, rate_per_hour, total_charge
            FROM tickets
            WHERE status = 'COMPLETED'
            ORDER BY exit_time ASC, ticket_id ASC
            """
        ).fetchall()
        meta_row = conn.execute(
            "SELECT value FROM meta WHERE key = 'next_ticket_id'"
        ).fetchone()

    next_ticket_id = int(meta_row["value"]) if meta_row else INITIAL_TICKET_ID

    slots_lines = ["# ticket_id|slot_no|vehicle_type|reg_no|owner_name|entry_time"]
    for r in active_rows:
        slots_lines.append(
            f"{r['ticket_id']}|{r['slot_no']}|{r['zone_code']}|{r['reg_no']}|{r['owner_name']}|{r['entry_time']}"
        )
    (data_dir / "slots.txt").write_text("\n".join(slots_lines) + "\n", encoding="utf-8")

    history_lines = [
        "# ticket_id|slot_no|vehicle_type|reg_no|owner_name|entry_time|exit_time|hours|rate|charge"
    ]
    for r in history_rows:
        history_lines.append(
            f"{r['ticket_id']}|{r['slot_no']}|{r['zone_code']}|{r['reg_no']}|{r['owner_name']}|"
            f"{r['entry_time']}|{r['exit_time']}|{r['hours']}|{r['rate_per_hour']}|{r['total_charge']}"
        )
    (data_dir / "history.txt").write_text("\n".join(history_lines) + "\n", encoding="utf-8")
    (data_dir / "meta.txt").write_text(f"{next_ticket_id}\n", encoding="utf-8")

    return {
        "exported_active": len(active_rows),
        "exported_history": len(history_rows),
        "next_ticket_id": next_ticket_id,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Sync ParkWise C text files with SQLite.")
    parser.add_argument("action", choices=("import", "export"))
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--db-path", type=Path, default=DEFAULT_DB_PATH)
    args = parser.parse_args()

    if args.action == "import":
        stats = import_c_files_to_db(args.data_dir, args.db_path)
        print(
            f"Imported {stats['imported_active']} active and "
            f"{stats['imported_history']} history record(s) into {args.db_path} "
            f"(next_ticket_id={stats['next_ticket_id']})."
        )
    else:
        stats = export_db_to_c_files(args.data_dir, args.db_path)
        print(
            f"Exported {stats['exported_active']} active and "
            f"{stats['exported_history']} history record(s) into {args.data_dir} "
            f"(next_ticket_id={stats['next_ticket_id']})."
        )


if __name__ == "__main__":
    main()
