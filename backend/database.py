"""SQLite database layer for ParkWise.

Uses only Python's standard library (sqlite3, hashlib, hmac, secrets, datetime)
so there are zero external dependencies. All queries are parameterized and all
state changes execute inside explicit BEGIN IMMEDIATE transactions.
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import date, datetime, timedelta
import hashlib
import hmac
import os
from pathlib import Path
import re
import secrets
import sqlite3
import time
from typing import Any, Iterator

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_DB_PATH = DATA_DIR / "parkwise.db"
SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"
DEFAULT_REPORT_PATH = DATA_DIR / "occupancy_report.txt"

TOTAL_SLOTS = 20
CAR_SLOTS = 14
BIKE_SLOTS = 6
RATE_CAR_PER_HOUR = 30
RATE_BIKE_PER_HOUR = 15
INITIAL_TICKET_ID = 1001
MAX_MANUAL_HOURS = 720
MAX_REG_LEN = 19
MAX_NAME_LEN = 39

MAX_LOGIN_ATTEMPTS = 3
LOCKOUT_SECONDS = 300
SESSION_TTL_SECONDS = 86400
PBKDF2_ITERATIONS = 200_000

DEFAULT_ADMIN_USERNAME = "admin"
DEFAULT_ADMIN_PASSWORD = os.environ.get("PARKWISE_ADMIN_PASSWORD", "park123")
DEFAULT_DEMO_CUSTOMER_USERNAME = "demo"
DEFAULT_DEMO_CUSTOMER_PASSWORD = os.environ.get("PARKWISE_DEMO_CUSTOMER_PASSWORD", "demo12345")

REG_PATTERN = re.compile(r"^[A-Z0-9-]{4,19}$")
CUSTOMER_USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_.-]{3,32}$")
EMAIL_PATTERN = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
PHONE_PATTERN = re.compile(r"^\+?[0-9 ()-]{7,20}$")
_DUMMY_PASSWORD_HASH: str | None = None


def _get_dummy_password_hash() -> str:
    global _DUMMY_PASSWORD_HASH
    if _DUMMY_PASSWORD_HASH is None:
        _DUMMY_PASSWORD_HASH = hash_password("parkwise-dummy-timing-guard")
    return _DUMMY_PASSWORD_HASH


class ParkWiseError(Exception):
    """Domain error with an associated HTTP status code."""

    def __init__(self, message: str, status_code: int = 400, code: str = "BAD_REQUEST") -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


def format_timestamp(epoch_sec: int | None) -> str | None:
    """Format Unix epoch seconds to local 'YYYY-MM-DD HH:MM' matching the C app."""
    if epoch_sec is None:
        return None
    return datetime.fromtimestamp(int(epoch_sec)).strftime("%Y-%m-%d %H:%M")


def format_ticket_code(ticket_id: int) -> str:
    return f"PW-{ticket_id}"


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        PBKDF2_ITERATIONS,
    )
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    parts = stored_hash.split("$")
    if len(parts) != 4 or parts[0] != "pbkdf2_sha256":
        return False
    try:
        iterations = int(parts[1])
        salt = bytes.fromhex(parts[2])
        expected = bytes.fromhex(parts[3])
    except ValueError:
        return False
    actual = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        iterations,
    )
    return hmac.compare_digest(actual, expected)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def normalize_reg_no(raw: Any) -> str:
    if not isinstance(raw, str):
        raise ParkWiseError("Registration number must be a string.")
    reg = raw.strip().upper()
    if len(reg) < 4:
        raise ParkWiseError(
            "Registration number must be at least 4 characters (e.g., MH12AB1234)."
        )
    if len(reg) > MAX_REG_LEN:
        raise ParkWiseError(f"Registration number must be at most {MAX_REG_LEN} characters.")
    if not REG_PATTERN.match(reg):
        raise ParkWiseError("Use only letters, digits, or '-' in registration number (no spaces).")
    return reg


def normalize_owner_name(raw: Any) -> str:
    if not isinstance(raw, str):
        raise ParkWiseError("Owner name must be a string.")
    name = raw.strip()
    if not name:
        raise ParkWiseError("Owner name cannot be empty.")
    if len(name) > MAX_NAME_LEN:
        raise ParkWiseError(f"Owner name must be at most {MAX_NAME_LEN} characters.")
    if "|" in name:
        raise ParkWiseError("The '|' character is not allowed in owner name.")
    return name


def normalize_customer_username(raw: Any) -> str:
    if not isinstance(raw, str):
        raise ParkWiseError("Username must be a string.", 400, "INVALID_INPUT")
    username = raw.strip().lower()
    if not CUSTOMER_USERNAME_PATTERN.fullmatch(username):
        raise ParkWiseError(
            "Username must be 3–32 characters using letters, numbers, '.', '_' or '-'.",
            400,
            "INVALID_INPUT",
        )
    return username


def normalize_profile_name(raw: Any) -> str:
    if not isinstance(raw, str):
        raise ParkWiseError("Full name must be a string.", 400, "INVALID_INPUT")
    name = " ".join(raw.split())
    if len(name) < 2 or len(name) > 80 or any(ord(char) < 32 for char in name):
        raise ParkWiseError("Full name must be between 2 and 80 characters.", 400, "INVALID_INPUT")
    return name


def normalize_email(raw: Any) -> str:
    if not isinstance(raw, str):
        raise ParkWiseError("Email must be a string.", 400, "INVALID_INPUT")
    email = raw.strip().lower()
    if len(email) > 254 or not EMAIL_PATTERN.fullmatch(email):
        raise ParkWiseError("Enter a valid email address.", 400, "INVALID_INPUT")
    return email


def normalize_phone(raw: Any) -> str:
    if raw is None or raw == "":
        return ""
    if not isinstance(raw, str):
        raise ParkWiseError("Phone must be a string.", 400, "INVALID_INPUT")
    phone = " ".join(raw.split())
    if not PHONE_PATTERN.fullmatch(phone):
        raise ParkWiseError("Phone must contain 7–20 digits or common phone punctuation.", 400, "INVALID_INPUT")
    return phone


def normalize_portal_text(raw: Any, label: str, minimum: int = 2, maximum: int = 80) -> str:
    if not isinstance(raw, str):
        raise ParkWiseError(f"{label} must be a string.", 400, "INVALID_INPUT")
    value = " ".join(raw.split())
    if not minimum <= len(value) <= maximum:
        raise ParkWiseError(
            f"{label} must be between {minimum} and {maximum} characters.",
            400,
            "INVALID_INPUT",
        )
    return value


def normalize_vehicle_type(raw: Any) -> str:
    if not isinstance(raw, str):
        raise ParkWiseError("Vehicle type must be 'CAR' or 'BIKE'.")
    vtype = raw.strip().upper()
    if vtype not in ("CAR", "BIKE"):
        raise ParkWiseError("Vehicle type must be 'CAR' or 'BIKE'.")
    return vtype


def parse_ticket_identifier(identifier: str) -> tuple[str, int | str]:
    """Parse either a ticket ID ('PW-1001' / '1001') or a registration number."""
    cleaned = identifier.strip().upper()
    if not cleaned:
        raise ParkWiseError("Ticket ID or registration number is required.")

    if cleaned.startswith("PW-"):
        num_part = cleaned[3:]
        if num_part.isdigit():
            return ("ticket_id", int(num_part))
    if cleaned.isdigit():
        return ("ticket_id", int(cleaned))

    return ("reg_no", normalize_reg_no(cleaned))


class ParkWiseDB:
    """Thread-safe SQLite repository encapsulating all ParkWise operations."""

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(
            str(self.db_path),
            timeout=10.0,
            isolation_level=None,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA busy_timeout = 5000;")
        return conn

    @contextmanager
    def _read_conn(self) -> Iterator[sqlite3.Connection]:
        conn = self._connect()
        try:
            yield conn
        finally:
            conn.close()

    @contextmanager
    def _write_tx(self) -> Iterator[sqlite3.Connection]:
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE;")
            yield conn
            conn.execute("COMMIT;")
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK;")
            raise
        finally:
            conn.close()

    def init_db(self) -> None:
        """Create schema tables and seed default zones, slots, meta, and admin."""
        schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
        now = int(time.time())

        conn = self._connect()
        try:
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.executescript(schema_sql)
            # Re-enable foreign keys because executescript resets connection state.
            conn.execute("PRAGMA foreign_keys = ON;")

            conn.execute("BEGIN IMMEDIATE;")
            conn.execute(
                """
                INSERT OR IGNORE INTO zones (code, label, rate_per_hour, slot_start, slot_end)
                VALUES ('CAR', 'Car Zone', ?, 1, ?)
                """,
                (RATE_CAR_PER_HOUR, CAR_SLOTS),
            )
            conn.execute(
                """
                INSERT OR IGNORE INTO zones (code, label, rate_per_hour, slot_start, slot_end)
                VALUES ('BIKE', 'Bike Zone', ?, ?, ?)
                """,
                (RATE_BIKE_PER_HOUR, CAR_SLOTS + 1, TOTAL_SLOTS),
            )

            for slot_no in range(1, TOTAL_SLOTS + 1):
                zone_code = "CAR" if slot_no <= CAR_SLOTS else "BIKE"
                conn.execute(
                    """
                    INSERT OR IGNORE INTO parking_slots (slot_no, zone_code, is_occupied, active_ticket_id)
                    VALUES (?, ?, 0, NULL)
                    """,
                    (slot_no, zone_code),
                )

            conn.execute(
                "INSERT OR IGNORE INTO meta (key, value) VALUES ('next_ticket_id', ?)",
                (str(INITIAL_TICKET_ID),),
            )

            admin_count = conn.execute("SELECT COUNT(*) FROM admins").fetchone()[0]
            if admin_count == 0:
                conn.execute(
                    """
                    INSERT INTO admins (username, password_hash, failed_attempts, locked_until, created_at)
                    VALUES (?, ?, 0, NULL, ?)
                    """,
                    (DEFAULT_ADMIN_USERNAME, hash_password(DEFAULT_ADMIN_PASSWORD), now),
                )

            demo_customer = conn.execute(
                "SELECT id FROM customer_accounts WHERE username = ?",
                (DEFAULT_DEMO_CUSTOMER_USERNAME,),
            ).fetchone()
            if demo_customer is None:
                conn.execute(
                    """
                    INSERT INTO customer_accounts
                        (username, password_hash, full_name, email, phone, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        DEFAULT_DEMO_CUSTOMER_USERNAME,
                        hash_password(DEFAULT_DEMO_CUSTOMER_PASSWORD),
                        "Demo Customer",
                        "demo@example.test",
                        "000-000-0000",
                        now,
                    ),
                )
                demo_customer = conn.execute(
                    "SELECT id FROM customer_accounts WHERE username = ?",
                    (DEFAULT_DEMO_CUSTOMER_USERNAME,),
                ).fetchone()

            demo_customer_id = int(demo_customer["id"])
            conn.execute(
                """
                INSERT OR IGNORE INTO payment_records
                    (customer_id, reference_code, amount_rupees, method, description, status, created_at)
                VALUES (?, 'DEMO-PAY-001', 90, 'UPI_DEMO', 'Sample parking receipt · PW-1001', 'SIMULATED', ?)
                """,
                (demo_customer_id, now - 86400),
            )
            conn.execute(
                """
                INSERT OR IGNORE INTO insurance_policies
                    (customer_id, policy_number, provider, plan_name, reg_no, renewal_date, premium_rupees, created_at)
                VALUES (?, 'PW-INS-DEMO-001', 'ParkWise Demo Assurance', 'Sample comprehensive cover',
                        'MH12AB1234', ?, 2400, ?)
                """,
                (demo_customer_id, (date.today() + timedelta(days=120)).isoformat(), now),
            )

            # Prune expired sessions on startup.
            conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))
            conn.execute("DELETE FROM customer_sessions WHERE expires_at <= ?", (now,))
            conn.execute("COMMIT;")
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK;")
            raise
        finally:
            conn.close()

    def _serialize_ticket(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "ticket_id": int(row["ticket_id"]),
            "ticket_code": format_ticket_code(int(row["ticket_id"])),
            "slot_no": int(row["slot_no"]),
            "vehicle_type": row["zone_code"],
            "reg_no": row["reg_no"],
            "owner_name": row["owner_name"],
            "entry_time": int(row["entry_time"]),
            "entry_time_formatted": format_timestamp(int(row["entry_time"])),
            "exit_time": int(row["exit_time"]) if row["exit_time"] is not None else None,
            "exit_time_formatted": format_timestamp(row["exit_time"]),
            "hours": int(row["hours"]) if row["hours"] is not None else None,
            "rate_per_hour": int(row["rate_per_hour"]),
            "total_charge": int(row["total_charge"]) if row["total_charge"] is not None else None,
            "status": row["status"],
        }

    def health(self) -> dict[str, Any]:
        with self._read_conn() as conn:
            slot_count = conn.execute("SELECT COUNT(*) FROM parking_slots").fetchone()[0]
            next_id_row = conn.execute(
                "SELECT value FROM meta WHERE key = 'next_ticket_id'"
            ).fetchone()
        return {
            "status": "ok",
            "database": "sqlite",
            "db_path": str(self.db_path),
            "total_slots": int(slot_count),
            "next_ticket_id": int(next_id_row["value"]) if next_id_row else INITIAL_TICKET_ID,
        }

    # --- Auth & Sessions ---

    def login(self, username: Any, password: Any) -> dict[str, Any]:
        if not isinstance(username, str) or not isinstance(password, str):
            raise ParkWiseError("Username and password must be strings.", 400, "INVALID_INPUT")
        user = username.strip()
        if not user or not password:
            raise ParkWiseError("Username and password are required.", 400, "INVALID_INPUT")

        now = int(time.time())
        auth_error: ParkWiseError | None = None
        result: dict[str, Any] | None = None

        with self._write_tx() as conn:
            conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))
            conn.execute("DELETE FROM customer_sessions WHERE expires_at <= ?", (now,))
            admin = conn.execute(
                "SELECT * FROM admins WHERE username = ?",
                (user,),
            ).fetchone()
            customer = None
            account = admin
            role = "admin"
            if account is None:
                customer = conn.execute(
                    "SELECT * FROM customer_accounts WHERE username = ?",
                    (user.lower(),),
                ).fetchone()
                account = customer
                role = "customer"

            if account is None:
                # Perform dummy hash verification to reduce username timing leaks.
                verify_password(password, _get_dummy_password_hash())
                auth_error = ParkWiseError(
                    "Invalid username or password.", 401, "INVALID_CREDENTIALS"
                )
            elif account["locked_until"] is not None and int(account["locked_until"]) > now:
                remaining = int(account["locked_until"]) - now
                auth_error = ParkWiseError(
                    f"Account temporarily locked after {MAX_LOGIN_ATTEMPTS} failed attempts. "
                    f"Try again in {remaining} second(s).",
                    423,
                    "ACCOUNT_LOCKED",
                )
            elif not verify_password(password, account["password_hash"]):
                account_id = int(account["id"])
                attempts = int(account["failed_attempts"]) + 1
                table = "admins" if role == "admin" else "customer_accounts"
                if attempts >= MAX_LOGIN_ATTEMPTS:
                    conn.execute(
                        f"UPDATE {table} SET failed_attempts = 0, locked_until = ? WHERE id = ?",
                        (now + LOCKOUT_SECONDS, account_id),
                    )
                    auth_error = ParkWiseError(
                        f"Too many failed attempts. Account locked for {LOCKOUT_SECONDS} seconds.",
                        423,
                        "ACCOUNT_LOCKED",
                    )
                else:
                    conn.execute(
                        f"UPDATE {table} SET failed_attempts = ?, locked_until = NULL WHERE id = ?",
                        (attempts, account_id),
                    )
                    remaining_attempts = MAX_LOGIN_ATTEMPTS - attempts
                    auth_error = ParkWiseError(
                        f"Invalid username or password. {remaining_attempts} attempt(s) remaining.",
                        401,
                        "INVALID_CREDENTIALS",
                    )
            else:
                raw_token = secrets.token_urlsafe(32)
                expires_at = now + SESSION_TTL_SECONDS
                account_id = int(account["id"])
                table = "admins" if role == "admin" else "customer_accounts"
                session_table = "sessions" if role == "admin" else "customer_sessions"
                id_column = "admin_id" if role == "admin" else "customer_id"
                conn.execute(f"UPDATE {table} SET failed_attempts = 0, locked_until = NULL WHERE id = ?", (account_id,))
                conn.execute(
                    f"INSERT INTO {session_table} (token_hash, {id_column}, created_at, expires_at) VALUES (?, ?, ?, ?)",
                    (hash_token(raw_token), account_id, now, expires_at),
                )
                result = {
                    "token": raw_token,
                    "username": account["username"],
                    "role": role,
                    "expires_at": expires_at,
                    "expires_at_formatted": format_timestamp(expires_at),
                }
                if role == "customer":
                    result.update(
                        {
                            "customer_id": account_id,
                            "full_name": account["full_name"],
                            "email": account["email"],
                            "phone": account["phone"],
                        }
                    )

        if auth_error is not None:
            raise auth_error
        assert result is not None
        return result

    def authenticate_token(self, token: str) -> dict[str, Any]:
        if not token:
            raise ParkWiseError("Authentication token is required.", 401, "UNAUTHORIZED")
        now = int(time.time())
        with self._read_conn() as conn:
            admin = conn.execute(
                """
                SELECT a.id, a.username, s.expires_at
                FROM sessions s
                JOIN admins a ON a.id = s.admin_id
                WHERE s.token_hash = ? AND s.expires_at > ?
                """,
                (hash_token(token), now),
            ).fetchone()
            if admin is not None:
                return {
                    "admin_id": int(admin["id"]),
                    "username": admin["username"],
                    "role": "admin",
                    "expires_at": int(admin["expires_at"]),
                    "expires_at_formatted": format_timestamp(int(admin["expires_at"])),
                }
            customer = conn.execute(
                """
                SELECT c.id, c.username, c.full_name, c.email, c.phone, s.expires_at
                FROM customer_sessions s
                JOIN customer_accounts c ON c.id = s.customer_id
                WHERE s.token_hash = ? AND s.expires_at > ?
                """,
                (hash_token(token), now),
            ).fetchone()
        if customer is None:
            raise ParkWiseError("Invalid or expired session token.", 401, "UNAUTHORIZED")
        return {
            "customer_id": int(customer["id"]),
            "username": customer["username"],
            "full_name": customer["full_name"],
            "email": customer["email"],
            "phone": customer["phone"],
            "role": "customer",
            "expires_at": int(customer["expires_at"]),
            "expires_at_formatted": format_timestamp(int(customer["expires_at"])),
        }

    def logout(self, token: str) -> None:
        if not token:
            return
        with self._write_tx() as conn:
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (hash_token(token),))
            conn.execute("DELETE FROM customer_sessions WHERE token_hash = ?", (hash_token(token),))

    def register_customer(
        self,
        username: Any,
        password: Any,
        full_name: Any,
        email: Any,
        phone: Any = "",
    ) -> dict[str, Any]:
        clean_username = normalize_customer_username(username)
        clean_name = normalize_profile_name(full_name)
        clean_email = normalize_email(email)
        clean_phone = normalize_phone(phone)
        if not isinstance(password, str) or not 8 <= len(password) <= 128:
            raise ParkWiseError("Password must be between 8 and 128 characters.", 400, "INVALID_INPUT")

        now = int(time.time())
        raw_token = secrets.token_urlsafe(32)
        expires_at = now + SESSION_TTL_SECONDS
        try:
            with self._write_tx() as conn:
                reserved_admin = conn.execute(
                    "SELECT 1 FROM admins WHERE username = ?", (clean_username,)
                ).fetchone()
                if reserved_admin is not None:
                    raise ParkWiseError("That username is already in use.", 409, "USERNAME_TAKEN")
                cursor = conn.execute(
                    """
                    INSERT INTO customer_accounts
                        (username, password_hash, full_name, email, phone, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (clean_username, hash_password(password), clean_name, clean_email, clean_phone, now),
                )
                customer_id = int(cursor.lastrowid)
                conn.execute(
                    """
                    INSERT INTO customer_sessions (token_hash, customer_id, created_at, expires_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (hash_token(raw_token), customer_id, now, expires_at),
                )
        except sqlite3.IntegrityError as exc:
            message = "That username is already in use." if "username" in str(exc).lower() else "That email is already in use."
            code = "USERNAME_TAKEN" if "username" in str(exc).lower() else "EMAIL_TAKEN"
            raise ParkWiseError(message, 409, code) from exc

        return {
            "token": raw_token,
            "customer_id": customer_id,
            "username": clean_username,
            "full_name": clean_name,
            "email": clean_email,
            "phone": clean_phone,
            "role": "customer",
            "expires_at": expires_at,
            "expires_at_formatted": format_timestamp(expires_at),
        }

    def get_customer_profile(self, customer_id: int) -> dict[str, Any]:
        with self._read_conn() as conn:
            row = conn.execute(
                "SELECT id, username, full_name, email, phone, created_at FROM customer_accounts WHERE id = ?",
                (customer_id,),
            ).fetchone()
        if row is None:
            raise ParkWiseError("Customer profile not found.", 404, "NOT_FOUND")
        return {
            "customer_id": int(row["id"]),
            "username": row["username"],
            "full_name": row["full_name"],
            "email": row["email"],
            "phone": row["phone"],
            "created_at": int(row["created_at"]),
            "created_at_formatted": format_timestamp(int(row["created_at"])),
        }

    def update_customer_profile(self, customer_id: int, full_name: Any, email: Any, phone: Any = "") -> dict[str, Any]:
        clean_name = normalize_profile_name(full_name)
        clean_email = normalize_email(email)
        clean_phone = normalize_phone(phone)
        try:
            with self._write_tx() as conn:
                cursor = conn.execute(
                    "UPDATE customer_accounts SET full_name = ?, email = ?, phone = ? WHERE id = ?",
                    (clean_name, clean_email, clean_phone, customer_id),
                )
                if cursor.rowcount != 1:
                    raise ParkWiseError("Customer profile not found.", 404, "NOT_FOUND")
        except sqlite3.IntegrityError as exc:
            raise ParkWiseError("That email is already in use.", 409, "EMAIL_TAKEN") from exc
        return self.get_customer_profile(customer_id)

    def get_customer_payments(self, customer_id: int) -> dict[str, Any]:
        with self._read_conn() as conn:
            rows = conn.execute(
                """
                SELECT reference_code, amount_rupees, method, description, status, created_at
                FROM payment_records WHERE customer_id = ? ORDER BY created_at DESC, id DESC
                """,
                (customer_id,),
            ).fetchall()
        payments = [
            {
                "reference_code": row["reference_code"],
                "amount_rupees": int(row["amount_rupees"]),
                "method": row["method"],
                "description": row["description"],
                "status": row["status"],
                "created_at": int(row["created_at"]),
                "created_at_formatted": format_timestamp(int(row["created_at"])),
            }
            for row in rows
        ]
        return {"payments": payments, "total_rupees": sum(item["amount_rupees"] for item in payments)}

    def create_customer_payment(
        self,
        customer_id: int,
        amount_rupees: Any,
        method: Any,
        description: Any,
    ) -> dict[str, Any]:
        if isinstance(amount_rupees, bool) or not isinstance(amount_rupees, int) or not 1 <= amount_rupees <= 10_000_000:
            raise ParkWiseError("Amount must be a whole number between Rs. 1 and Rs. 10,000,000.", 400, "INVALID_INPUT")
        if not isinstance(method, str) or method not in {"UPI_DEMO", "CASH_DEMO", "CARD_DEMO"}:
            raise ParkWiseError("Choose a supported demo payment method.", 400, "INVALID_INPUT")
        clean_description = normalize_portal_text(description, "Payment description", 3, 100)
        now = int(time.time())
        reference = f"DEMO-PAY-{secrets.token_hex(5).upper()}"
        with self._write_tx() as conn:
            conn.execute(
                """
                INSERT INTO payment_records
                    (customer_id, reference_code, amount_rupees, method, description, status, created_at)
                VALUES (?, ?, ?, ?, ?, 'SIMULATED', ?)
                """,
                (customer_id, reference, amount_rupees, method, clean_description, now),
            )
        return {
            "reference_code": reference,
            "amount_rupees": amount_rupees,
            "method": method,
            "description": clean_description,
            "status": "SIMULATED",
            "created_at": now,
            "created_at_formatted": format_timestamp(now),
        }

    def get_customer_insurance(self, customer_id: int) -> dict[str, Any]:
        with self._read_conn() as conn:
            rows = conn.execute(
                """
                SELECT policy_number, provider, plan_name, reg_no, renewal_date, premium_rupees, created_at
                FROM insurance_policies WHERE customer_id = ? ORDER BY renewal_date, id
                """,
                (customer_id,),
            ).fetchall()
        today = date.today().isoformat()
        policies = [
            {
                "policy_number": row["policy_number"],
                "provider": row["provider"],
                "plan_name": row["plan_name"],
                "reg_no": row["reg_no"],
                "renewal_date": row["renewal_date"],
                "premium_rupees": int(row["premium_rupees"]),
                "status": "ACTIVE" if row["renewal_date"] >= today else "EXPIRED",
                "created_at": int(row["created_at"]),
                "created_at_formatted": format_timestamp(int(row["created_at"])),
            }
            for row in rows
        ]
        return {"policies": policies}

    def create_customer_insurance(
        self,
        customer_id: int,
        provider: Any,
        plan_name: Any,
        reg_no: Any,
        renewal_date: Any,
        premium_rupees: Any,
    ) -> dict[str, Any]:
        clean_provider = normalize_portal_text(provider, "Provider", 2, 60)
        clean_plan = normalize_portal_text(plan_name, "Plan name", 2, 60)
        clean_reg_no = normalize_reg_no(reg_no)
        if not isinstance(renewal_date, str):
            raise ParkWiseError("Renewal date must be an ISO date.", 400, "INVALID_INPUT")
        try:
            clean_renewal_date = date.fromisoformat(renewal_date).isoformat()
        except ValueError as exc:
            raise ParkWiseError("Renewal date must use YYYY-MM-DD.", 400, "INVALID_INPUT") from exc
        if isinstance(premium_rupees, bool) or not isinstance(premium_rupees, int) or not 1 <= premium_rupees <= 10_000_000:
            raise ParkWiseError("Premium must be a whole number between Rs. 1 and Rs. 10,000,000.", 400, "INVALID_INPUT")

        policy_number = f"PW-INS-{secrets.token_hex(4).upper()}"
        now = int(time.time())
        with self._write_tx() as conn:
            conn.execute(
                """
                INSERT INTO insurance_policies
                    (customer_id, policy_number, provider, plan_name, reg_no, renewal_date, premium_rupees, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (customer_id, policy_number, clean_provider, clean_plan, clean_reg_no, clean_renewal_date, premium_rupees, now),
            )
        return {
            "policy_number": policy_number,
            "provider": clean_provider,
            "plan_name": clean_plan,
            "reg_no": clean_reg_no,
            "renewal_date": clean_renewal_date,
            "premium_rupees": premium_rupees,
            "status": "ACTIVE" if clean_renewal_date >= date.today().isoformat() else "EXPIRED",
            "created_at": now,
            "created_at_formatted": format_timestamp(now),
        }

    # --- Slots & Parking Operations ---

    def get_slots_map(self) -> dict[str, Any]:
        with self._read_conn() as conn:
            rows = conn.execute(
                """
                SELECT
                    s.slot_no,
                    s.zone_code,
                    s.is_occupied,
                    z.rate_per_hour,
                    t.ticket_id,
                    t.reg_no,
                    t.owner_name,
                    t.entry_time
                FROM parking_slots s
                JOIN zones z ON z.code = s.zone_code
                LEFT JOIN tickets t ON t.ticket_id = s.active_ticket_id
                ORDER BY s.slot_no ASC
                """
            ).fetchall()

        slots = []
        car_occ = 0
        bike_occ = 0
        for row in rows:
            occupied = bool(row["is_occupied"])
            if occupied:
                if row["zone_code"] == "CAR":
                    car_occ += 1
                else:
                    bike_occ += 1
            slots.append(
                {
                    "slot_no": int(row["slot_no"]),
                    "vehicle_type": row["zone_code"],
                    "rate_per_hour": int(row["rate_per_hour"]),
                    "is_occupied": occupied,
                    "ticket_id": int(row["ticket_id"]) if row["ticket_id"] is not None else None,
                    "ticket_code": format_ticket_code(int(row["ticket_id"]))
                    if row["ticket_id"] is not None
                    else None,
                    "reg_no": row["reg_no"],
                    "owner_name": row["owner_name"],
                    "entry_time": int(row["entry_time"]) if row["entry_time"] is not None else None,
                    "entry_time_formatted": format_timestamp(row["entry_time"]),
                }
            )

        total_occ = car_occ + bike_occ
        return {
            "total_slots": TOTAL_SLOTS,
            "occupied_slots": total_occ,
            "available_slots": TOTAL_SLOTS - total_occ,
            "zones": {
                "CAR": {
                    "total": CAR_SLOTS,
                    "occupied": car_occ,
                    "available": CAR_SLOTS - car_occ,
                    "rate_per_hour": RATE_CAR_PER_HOUR,
                },
                "BIKE": {
                    "total": BIKE_SLOTS,
                    "occupied": bike_occ,
                    "available": BIKE_SLOTS - bike_occ,
                    "rate_per_hour": RATE_BIKE_PER_HOUR,
                },
            },
            "slots": slots,
        }

    def get_slots_status(self) -> dict[str, Any]:
        slot_map = self.get_slots_map()
        occupied = [s for s in slot_map["slots"] if s["is_occupied"]]
        available_cars = [
            s["slot_no"] for s in slot_map["slots"] if not s["is_occupied"] and s["vehicle_type"] == "CAR"
        ]
        available_bikes = [
            s["slot_no"] for s in slot_map["slots"] if not s["is_occupied"] and s["vehicle_type"] == "BIKE"
        ]
        return {
            "total_slots": slot_map["total_slots"],
            "occupied_count": len(occupied),
            "available_count": len(available_cars) + len(available_bikes),
            "occupied_slots": occupied,
            "available_car_slots": available_cars,
            "available_bike_slots": available_bikes,
        }

    def park_vehicle(
        self,
        vehicle_type: Any,
        reg_no: Any,
        owner_name: Any,
        entry_time: int | None = None,
    ) -> dict[str, Any]:
        vtype = normalize_vehicle_type(vehicle_type)
        reg = normalize_reg_no(reg_no)
        owner = normalize_owner_name(owner_name)
        ts = int(entry_time) if entry_time is not None else int(time.time())

        with self._write_tx() as conn:
            existing = conn.execute(
                "SELECT slot_no FROM tickets WHERE reg_no = ? AND status = 'ACTIVE'",
                (reg,),
            ).fetchone()
            if existing is not None:
                raise ParkWiseError(
                    f"Vehicle {reg} is already parked in Slot {existing['slot_no']}.",
                    409,
                    "DUPLICATE_VEHICLE",
                )

            free_slot = conn.execute(
                """
                SELECT s.slot_no, z.rate_per_hour
                FROM parking_slots s
                JOIN zones z ON z.code = s.zone_code
                WHERE s.zone_code = ? AND s.is_occupied = 0
                ORDER BY s.slot_no ASC
                LIMIT 1
                """,
                (vtype,),
            ).fetchone()
            if free_slot is None:
                raise ParkWiseError(
                    f"No {vtype} slots are currently available.",
                    409,
                    "LOT_FULL",
                )

            meta_row = conn.execute(
                "SELECT value FROM meta WHERE key = 'next_ticket_id'"
            ).fetchone()
            ticket_id = int(meta_row["value"]) if meta_row else INITIAL_TICKET_ID
            slot_no = int(free_slot["slot_no"])
            rate = int(free_slot["rate_per_hour"])

            conn.execute(
                """
                INSERT INTO tickets (
                    ticket_id, slot_no, zone_code, reg_no, owner_name,
                    entry_time, exit_time, hours, rate_per_hour, total_charge, status
                )
                VALUES (?, ?, ?, ?, ?, ?, NULL, NULL, ?, NULL, 'ACTIVE')
                """,
                (ticket_id, slot_no, vtype, reg, owner, ts, rate),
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
                (str(ticket_id + 1),),
            )

            row = conn.execute(
                "SELECT * FROM tickets WHERE ticket_id = ?",
                (ticket_id,),
            ).fetchone()
        return self._serialize_ticket(row)

    def search_vehicle(self, reg_no: Any) -> dict[str, Any]:
        reg = normalize_reg_no(reg_no)
        with self._read_conn() as conn:
            row = conn.execute(
                "SELECT * FROM tickets WHERE reg_no = ? AND status = 'ACTIVE'",
                (reg,),
            ).fetchone()
        if row is None:
            raise ParkWiseError(
                f"No active vehicle found with registration '{reg}'.",
                404,
                "NOT_FOUND",
            )
        return self._serialize_ticket(row)

    def get_ticket(self, identifier: str) -> dict[str, Any]:
        kind, value = parse_ticket_identifier(identifier)
        with self._read_conn() as conn:
            if kind == "ticket_id":
                row = conn.execute(
                    "SELECT * FROM tickets WHERE ticket_id = ?",
                    (value,),
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT * FROM tickets WHERE reg_no = ? AND status = 'ACTIVE'",
                    (value,),
                ).fetchone()
        if row is None:
            raise ParkWiseError(
                f"No ticket found matching '{identifier}'.",
                404,
                "NOT_FOUND",
            )
        return self._serialize_ticket(row)

    def checkout_vehicle(
        self,
        reg_no: Any,
        billing_mode: str = "auto",
        manual_hours: Any = None,
        exit_time: int | None = None,
    ) -> dict[str, Any]:
        reg = normalize_reg_no(reg_no)
        if not isinstance(billing_mode, str):
            raise ParkWiseError("billing_mode must be 'auto' or 'manual'.")
        mode = billing_mode.strip().lower()
        if mode not in ("auto", "manual"):
            raise ParkWiseError("billing_mode must be 'auto' or 'manual'.")

        parsed_manual_hours: int | None = None
        if mode == "manual":
            if isinstance(manual_hours, bool) or not isinstance(manual_hours, int):
                raise ParkWiseError("manual_hours must be an integer between 1 and 720.")
            if manual_hours < 1 or manual_hours > MAX_MANUAL_HOURS:
                raise ParkWiseError(f"manual_hours must be between 1 and {MAX_MANUAL_HOURS}.")
            parsed_manual_hours = manual_hours

        now = int(exit_time) if exit_time is not None else int(time.time())

        with self._write_tx() as conn:
            row = conn.execute(
                "SELECT * FROM tickets WHERE reg_no = ? AND status = 'ACTIVE'",
                (reg,),
            ).fetchone()
            if row is None:
                raise ParkWiseError(
                    f"Vehicle '{reg}' is not currently parked.",
                    404,
                    "NOT_FOUND",
                )

            entry_ts = int(row["entry_time"])
            if mode == "auto":
                elapsed_sec = now - entry_ts
                hours = 1 if elapsed_sec <= 0 else (elapsed_sec + 3599) // 3600
                hours = min(hours, MAX_MANUAL_HOURS)
            else:
                hours = int(parsed_manual_hours or 1)

            rate = int(row["rate_per_hour"])
            total_charge = hours * rate
            ticket_id = int(row["ticket_id"])
            slot_no = int(row["slot_no"])

            conn.execute(
                """
                UPDATE tickets
                SET exit_time = ?, hours = ?, total_charge = ?, status = 'COMPLETED'
                WHERE ticket_id = ?
                """,
                (now, hours, total_charge, ticket_id),
            )
            conn.execute(
                """
                UPDATE parking_slots
                SET is_occupied = 0, active_ticket_id = NULL
                WHERE slot_no = ?
                """,
                (slot_no,),
            )

            updated = conn.execute(
                "SELECT * FROM tickets WHERE ticket_id = ?",
                (ticket_id,),
            ).fetchone()

        return self._serialize_ticket(updated)

    def get_history(self) -> dict[str, Any]:
        with self._read_conn() as conn:
            rows = conn.execute(
                """
                SELECT * FROM tickets
                WHERE status = 'COMPLETED'
                ORDER BY exit_time DESC, ticket_id DESC
                """
            ).fetchall()

        records = [self._serialize_ticket(r) for r in rows]
        total_revenue = sum(int(r["total_charge"] or 0) for r in records)
        car_count = sum(1 for r in records if r["vehicle_type"] == "CAR")
        bike_count = sum(1 for r in records if r["vehicle_type"] == "BIKE")
        return {
            "total_checkouts": len(records),
            "car_checkouts": car_count,
            "bike_checkouts": bike_count,
            "total_revenue": total_revenue,
            "records": records,
        }

    def get_occupancy_report(self, export_path: Path | None = None) -> dict[str, Any]:
        slot_map = self.get_slots_map()
        history = self.get_history()
        now = int(time.time())
        generated_on = format_timestamp(now)

        car_zone = slot_map["zones"]["CAR"]
        bike_zone = slot_map["zones"]["BIKE"]
        occ_pct = round((slot_map["occupied_slots"] / TOTAL_SLOTS) * 100.0, 1)
        car_pct = round((car_zone["occupied"] / CAR_SLOTS) * 100.0, 1)
        bike_pct = round((bike_zone["occupied"] / BIKE_SLOTS) * 100.0, 1)

        report: dict[str, Any] = {
            "generated_on": generated_on,
            "total_capacity": TOTAL_SLOTS,
            "currently_occupied": slot_map["occupied_slots"],
            "currently_available": slot_map["available_slots"],
            "occupancy_percent": occ_pct,
            "car_zone": {
                "occupied": car_zone["occupied"],
                "total": CAR_SLOTS,
                "available": car_zone["available"],
                "occupancy_percent": car_pct,
            },
            "bike_zone": {
                "occupied": bike_zone["occupied"],
                "total": BIKE_SLOTS,
                "available": bike_zone["available"],
                "occupancy_percent": bike_pct,
            },
            "completed_checkouts": history["total_checkouts"],
            "car_checkouts": history["car_checkouts"],
            "bike_checkouts": history["bike_checkouts"],
            "total_revenue": history["total_revenue"],
        }

        if export_path is not None:
            export_path.parent.mkdir(parents=True, exist_ok=True)
            lines = [
                "PARKWISE OCCUPANCY REPORT",
                f"Generated On          : {generated_on}",
                "-" * 50,
                f"Total Capacity        : {TOTAL_SLOTS} slots",
                f"Currently Occupied    : {slot_map['occupied_slots']} slots ({occ_pct:.1f}%)",
                f"Currently Available   : {slot_map['available_slots']} slots",
                f"CAR Zone              : {car_zone['occupied']} / {CAR_SLOTS} occupied ({car_pct:.1f}%)",
                f"BIKE Zone             : {bike_zone['occupied']} / {BIKE_SLOTS} occupied ({bike_pct:.1f}%)",
                f"Completed Checkouts   : {history['total_checkouts']} (Cars: {history['car_checkouts']} | Bikes: {history['bike_checkouts']})",
                f"Total Revenue Earned  : Rs. {history['total_revenue']}",
            ]
            export_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            report["exported_to"] = str(export_path)

        return report
