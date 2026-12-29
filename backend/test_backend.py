"""Automated test suite for the ParkWise REST API backend, SQLite DB, and C sync."""

from __future__ import annotations

import json
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from backend.database import ParkWiseDB
from backend.server import create_server
from backend.sync_c_data import export_db_to_c_files, import_c_files_to_db


def http_json(
    base_url: str,
    method: str,
    path: str,
    body: dict | list | None = None,
    raw_body: bytes | None = None,
    token: str | None = None,
) -> tuple[int, dict]:
    headers: dict[str, str] = {}
    data: bytes | None = None
    if raw_body is not None:
        data = raw_body
        headers["Content-Type"] = "application/json"
    elif body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = Request(f"{base_url}{path}", data=data, headers=headers, method=method)
    try:
        with urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except HTTPError as err:
        try:
            return err.code, json.loads(err.read().decode("utf-8"))
        finally:
            err.close()


class ParkWiseBackendTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self._tmpdir.name)
        self.db_path = self.tmp_path / "parkwise.db"
        self.report_path = self.tmp_path / "occupancy_report.txt"
        self.server = None
        self.thread = None
        self._start_server()

    def _start_server(self) -> None:
        self.server = create_server(
            host="127.0.0.1",
            port=0,
            db_path=self.db_path,
            report_path=self.report_path,
            quiet=True,
        )
        port = self.server.server_address[1]
        self.base_url = f"http://127.0.0.1:{port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def _stop_server(self) -> None:
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
            self.server = None
        if self.thread is not None:
            self.thread.join(timeout=5)
            self.thread = None

    def tearDown(self) -> None:
        self._stop_server()
        self._tmpdir.cleanup()

    def _login(self, username: str = "admin", password: str = "park123") -> tuple[int, dict]:
        return http_json(
            self.base_url,
            "POST",
            "/api/auth/login",
            {"username": username, "password": password},
        )

    def test_auth_lockout_and_unauthorized_access(self) -> None:
        # Public endpoints work without token
        status, overview = http_json(self.base_url, "GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("endpoints", overview)

        status, health = http_json(self.base_url, "GET", "/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(health["total_slots"], 20)
        self.assertEqual(health["next_ticket_id"], 1001)

        # Protected routes reject missing/invalid token
        for route in ("/api/slots", "/api/history", "/api/auth/me"):
            status, _ = http_json(self.base_url, "GET", route)
            self.assertEqual(status, 401)
            status, _ = http_json(self.base_url, "GET", route, token="invalid-token")
            self.assertEqual(status, 401)

        # Wrong username
        status, _ = self._login("nobody", "wrong")
        self.assertEqual(status, 401)

        # 3 failed attempts trigger temporary lockout (423)
        status, _ = self._login("admin", "bad1")
        self.assertEqual(status, 401)
        status, _ = self._login("admin", "bad2")
        self.assertEqual(status, 401)
        status, locked = self._login("admin", "bad3")
        self.assertEqual(status, 423)
        self.assertEqual(locked["error"]["code"], "ACCOUNT_LOCKED")

        # Even correct password is blocked while locked
        status, _ = self._login("admin", "park123")
        self.assertEqual(status, 423)

    def test_customer_portal_accounts_and_private_records(self) -> None:
        status, first = http_json(
            self.base_url,
            "POST",
            "/api/auth/register",
            {
                "username": "First.Driver",
                "password": "safe-demo-pass-1",
                "full_name": "First Demo Driver",
                "email": "first@example.test",
                "phone": "000-111-2222",
            },
        )
        self.assertEqual(status, 201)
        self.assertEqual(first["username"], "first.driver")
        self.assertEqual(first["role"], "customer")
        first_token = first["token"]

        status, identity = http_json(self.base_url, "GET", "/api/auth/me", token=first_token)
        self.assertEqual(status, 200)
        self.assertEqual(identity["role"], "customer")
        self.assertEqual(identity["customer_id"], first["customer_id"])

        status, profile = http_json(self.base_url, "GET", "/api/portal/profile", token=first_token)
        self.assertEqual(status, 200)
        self.assertEqual(profile["email"], "first@example.test")

        status, updated = http_json(
            self.base_url,
            "POST",
            "/api/portal/profile",
            {"full_name": "First Updated Driver", "email": "first.updated@example.test", "phone": ""},
            token=first_token,
        )
        self.assertEqual(status, 200)
        self.assertEqual(updated["full_name"], "First Updated Driver")

        status, payment = http_json(
            self.base_url,
            "POST",
            "/api/portal/payments",
            {"amount_rupees": 90, "method": "UPI_DEMO", "description": "Sample parking ticket PW-1001"},
            token=first_token,
        )
        self.assertEqual(status, 201)
        self.assertEqual(payment["status"], "SIMULATED")
        self.assertTrue(payment["reference_code"].startswith("DEMO-PAY-"))

        status, policy = http_json(
            self.base_url,
            "POST",
            "/api/portal/insurance",
            {
                "provider": "Demo Assurance",
                "plan_name": "Sample Comprehensive",
                "reg_no": "MH12AB1234",
                "renewal_date": "2030-01-31",
                "premium_rupees": 2400,
            },
            token=first_token,
        )
        self.assertEqual(status, 201)
        self.assertTrue(policy["policy_number"].startswith("PW-INS-"))

        status, second = http_json(
            self.base_url,
            "POST",
            "/api/auth/register",
            {
                "username": "second.driver",
                "password": "safe-demo-pass-2",
                "full_name": "Second Demo Driver",
                "email": "second@example.test",
            },
        )
        self.assertEqual(status, 201)
        second_token = second["token"]

        status, payments = http_json(self.base_url, "GET", "/api/portal/payments", token=second_token)
        self.assertEqual(status, 200)
        self.assertEqual(payments["payments"], [])
        status, policies = http_json(self.base_url, "GET", "/api/portal/insurance", token=second_token)
        self.assertEqual(status, 200)
        self.assertEqual(policies["policies"], [])

        status, payments = http_json(self.base_url, "GET", "/api/portal/payments", token=first_token)
        self.assertEqual(status, 200)
        self.assertEqual(len(payments["payments"]), 1)
        status, policies = http_json(self.base_url, "GET", "/api/portal/insurance", token=first_token)
        self.assertEqual(status, 200)
        self.assertEqual(len(policies["policies"]), 1)

        # Customer accounts cannot access administrator parking or reporting data.
        status, _ = http_json(self.base_url, "GET", "/api/slots", token=first_token)
        self.assertEqual(status, 403)
        status, _ = http_json(self.base_url, "GET", "/api/history", token=first_token)
        self.assertEqual(status, 403)
        admin_status, admin = self._login()
        self.assertEqual(admin_status, 200)
        status, _ = http_json(self.base_url, "GET", "/api/portal/profile", token=admin["token"])
        self.assertEqual(status, 403)

        # Records explicitly reject real payment methods and invalid amounts.
        status, _ = http_json(
            self.base_url,
            "POST",
            "/api/portal/payments",
            {"amount_rupees": 0, "method": "REAL_CARD", "description": "Invalid entry"},
            token=first_token,
        )
        self.assertEqual(status, 400)

        # The built-in sample customer has fictional profile, payment, and insurance data.
        demo_status, demo = self._login("demo", "demo12345")
        self.assertEqual(demo_status, 200)
        self.assertEqual(demo["role"], "customer")
        status, demo_payments = http_json(self.base_url, "GET", "/api/portal/payments", token=demo["token"])
        self.assertEqual(status, 200)
        self.assertEqual(len(demo_payments["payments"]), 1)
        status, demo_policies = http_json(self.base_url, "GET", "/api/portal/insurance", token=demo["token"])
        self.assertEqual(status, 200)
        self.assertEqual(len(demo_policies["policies"]), 1)

        for asset in ("account.html", "account.css", "account.js"):
            with urlopen(f"{self.base_url}/{asset}", timeout=5) as response:
                self.assertEqual(response.status, 200)
                self.assertEqual(response.headers.get_content_type(), {
                    "account.html": "text/html",
                    "account.css": "text/css",
                    "account.js": "text/javascript",
                }[asset])
                content = response.read().decode("utf-8")
                if asset == "account.html":
                    page = content
        self.assertIn("Create account", page)

    def test_full_parking_lifecycle_persistence_and_sync(self) -> None:
        status, login_data = self._login()
        self.assertEqual(status, 200)
        token = login_data["token"]

        status, me = http_json(self.base_url, "GET", "/api/auth/me", token=token)
        self.assertEqual(status, 200)
        self.assertEqual(me["username"], "admin")

        # Empty map & status
        status, slot_map = http_json(self.base_url, "GET", "/api/slots", token=token)
        self.assertEqual(status, 200)
        self.assertEqual(slot_map["total_slots"], 20)
        self.assertEqual(slot_map["occupied_slots"], 0)
        self.assertEqual(slot_map["zones"]["CAR"]["available"], 14)
        self.assertEqual(slot_map["zones"]["BIKE"]["available"], 6)

        status, detail = http_json(self.base_url, "GET", "/api/slots/status", token=token)
        self.assertEqual(status, 200)
        self.assertEqual(detail["available_car_slots"], list(range(1, 15)))
        self.assertEqual(detail["available_bike_slots"], list(range(15, 21)))

        # Input validation checks
        status, _ = http_json(self.base_url, "POST", "/api/vehicles/park", raw_body=b"{bad", token=token)
        self.assertEqual(status, 400)
        status, _ = http_json(self.base_url, "POST", "/api/vehicles/park", raw_body=b"[1,2]", token=token)
        self.assertEqual(status, 400)
        for bad_payload in (
            {"vehicle_type": "TRUCK", "reg_no": "MH12AB1234", "owner_name": "A"},
            {"vehicle_type": "CAR", "reg_no": "ab", "owner_name": "A"},
            {"vehicle_type": "CAR", "reg_no": "MH 12", "owner_name": "A"},
            {"vehicle_type": "CAR", "reg_no": "MH12AB1234", "owner_name": "Bad|Name"},
            {"vehicle_type": "CAR", "reg_no": "MH12AB1234", "owner_name": "   "},
        ):
            status, _ = http_json(self.base_url, "POST", "/api/vehicles/park", bad_payload, token=token)
            self.assertEqual(status, 400, f"Expected 400 for {bad_payload}")

        # Park Car #1, Bike #1, Car #2
        status, t1 = http_json(
            self.base_url,
            "POST",
            "/api/vehicles/park",
            {"vehicle_type": "car", "reg_no": "mh12ab1234", "owner_name": "Rahul Sharma"},
            token=token,
        )
        self.assertEqual(status, 201)
        self.assertEqual(t1["ticket_code"], "PW-1001")
        self.assertEqual(t1["slot_no"], 1)
        self.assertEqual(t1["reg_no"], "MH12AB1234")

        # Duplicate blocked with 409
        status, dup = http_json(
            self.base_url,
            "POST",
            "/api/vehicles/park",
            {"vehicle_type": "CAR", "reg_no": "MH12AB1234", "owner_name": "Rahul Sharma"},
            token=token,
        )
        self.assertEqual(status, 409)
        self.assertEqual(dup["error"]["code"], "DUPLICATE_VEHICLE")

        status, t2 = http_json(
            self.base_url,
            "POST",
            "/api/vehicles/park",
            {"vehicle_type": "BIKE", "reg_no": "KA05XY9999", "owner_name": "Priya Nair"},
            token=token,
        )
        self.assertEqual(status, 201)
        self.assertEqual(t2["ticket_code"], "PW-1002")
        self.assertEqual(t2["slot_no"], 15)

        status, t3 = http_json(
            self.base_url,
            "POST",
            "/api/vehicles/park",
            {"vehicle_type": "CAR", "reg_no": "DL01CD5678", "owner_name": "Amit Verma"},
            token=token,
        )
        self.assertEqual(status, 201)
        self.assertEqual(t3["ticket_code"], "PW-1003")
        self.assertEqual(t3["slot_no"], 2)

        # Search and ticket lookup
        status, _ = http_json(self.base_url, "GET", "/api/vehicles/search", token=token)
        self.assertEqual(status, 400)
        status, found = http_json(
            self.base_url, "GET", "/api/vehicles/search?reg=ka05xy9999", token=token
        )
        self.assertEqual(status, 200)
        self.assertEqual(found["slot_no"], 15)
        status, _ = http_json(
            self.base_url, "GET", "/api/vehicles/search?reg=XX00ZZ0000", token=token
        )
        self.assertEqual(status, 404)

        for ident in ("PW-1003", "1003", "dl01cd5678"):
            status, fetched = http_json(
                self.base_url, "GET", f"/api/tickets/{ident}", token=token
            )
            self.assertEqual(status, 200)
            self.assertEqual(fetched["ticket_id"], 1003)

        # Restart server completely to prove SQLite persistence (data + session token!)
        self._stop_server()
        self._start_server()

        status, t4 = http_json(
            self.base_url,
            "POST",
            "/api/vehicles/park",
            {"vehicle_type": "CAR", "reg_no": "TN09EF1111", "owner_name": "Sneha Rao"},
            token=token,
        )
        self.assertEqual(status, 201)
        self.assertEqual(t4["ticket_code"], "PW-1004")
        self.assertEqual(t4["slot_no"], 3)

        # Manual checkout validation errors
        for bad_hours in (0, 721, "3", True, None):
            status, _ = http_json(
                self.base_url,
                "POST",
                "/api/vehicles/checkout",
                {"reg_no": "MH12AB1234", "billing_mode": "manual", "hours": bad_hours},
                token=token,
            )
            self.assertEqual(status, 400, f"Expected 400 for hours={bad_hours!r}")

        # Checkout Car #1 (3 manual hrs * Rs.30 = Rs.90)
        status, rec1 = http_json(
            self.base_url,
            "POST",
            "/api/vehicles/checkout",
            {"reg_no": "mh12ab1234", "billing_mode": "manual", "hours": 3},
            token=token,
        )
        self.assertEqual(status, 200)
        self.assertEqual(rec1["hours"], 3)
        self.assertEqual(rec1["total_charge"], 90)
        self.assertEqual(rec1["status"], "COMPLETED")

        # Checkout Bike #1 (auto mode -> min 1 hr * Rs.15 = Rs.15)
        status, rec2 = http_json(
            self.base_url,
            "POST",
            "/api/vehicles/checkout",
            {"reg_no": "KA05XY9999", "billing_mode": "auto"},
            token=token,
        )
        self.assertEqual(status, 200)
        self.assertEqual(rec2["hours"], 1)
        self.assertEqual(rec2["total_charge"], 15)

        # Double checkout returns 404
        status, _ = http_json(
            self.base_url,
            "POST",
            "/api/vehicles/checkout",
            {"reg_no": "MH12AB1234"},
            token=token,
        )
        self.assertEqual(status, 404)

        # Re-park MH12AB1234 succeeds after checkout and reuses freed Slot 1!
        status, t5 = http_json(
            self.base_url,
            "POST",
            "/api/vehicles/park",
            {"vehicle_type": "CAR", "reg_no": "MH12AB1234", "owner_name": "Rahul Sharma"},
            token=token,
        )
        self.assertEqual(status, 201)
        self.assertEqual(t5["ticket_code"], "PW-1005")
        self.assertEqual(t5["slot_no"], 1)

        # History & Occupancy Report (+ export)
        status, history = http_json(self.base_url, "GET", "/api/history", token=token)
        self.assertEqual(status, 200)
        self.assertEqual(history["total_checkouts"], 2)
        self.assertEqual(history["total_revenue"], 105)

        status, report = http_json(
            self.base_url, "GET", "/api/reports/occupancy?export=1", token=token
        )
        self.assertEqual(status, 200)
        self.assertEqual(report["currently_occupied"], 3)
        self.assertEqual(report["car_zone"]["occupied"], 3)
        self.assertEqual(report["bike_zone"]["occupied"], 0)
        self.assertEqual(report["total_revenue"], 105)
        self.assertTrue(self.report_path.exists())
        self.assertIn("Total Revenue Earned  : Rs. 105", self.report_path.read_text(encoding="utf-8"))

        # Fill all 6 bike slots and verify 7th bike gets 409 LOT_FULL
        for i in range(1, 7):
            status, _ = http_json(
                self.base_url,
                "POST",
                "/api/vehicles/park",
                {"vehicle_type": "BIKE", "reg_no": f"BK01AA000{i}", "owner_name": f"Rider {i}"},
                token=token,
            )
            self.assertEqual(status, 201)
        status, full = http_json(
            self.base_url,
            "POST",
            "/api/vehicles/park",
            {"vehicle_type": "BIKE", "reg_no": "BK01AA0007", "owner_name": "Rider 7"},
            token=token,
        )
        self.assertEqual(status, 409)
        self.assertEqual(full["error"]["code"], "LOT_FULL")

        # Export SQLite -> C text files -> import into a fresh SQLite DB
        c_data_dir = self.tmp_path / "c_data"
        export_stats = export_db_to_c_files(data_dir=c_data_dir, db_path=self.db_path)
        self.assertEqual(export_stats["exported_active"], 9)
        self.assertEqual(export_stats["exported_history"], 2)
        self.assertEqual(export_stats["next_ticket_id"], 1012)

        imported_db_path = self.tmp_path / "imported.db"
        import_stats = import_c_files_to_db(data_dir=c_data_dir, db_path=imported_db_path)
        self.assertEqual(import_stats["imported_active"], 9)
        self.assertEqual(import_stats["imported_history"], 2)
        self.assertEqual(import_stats["next_ticket_id"], 1012)

        imported_db = ParkWiseDB(db_path=imported_db_path)
        self.assertEqual(imported_db.get_history()["total_revenue"], 105)
        self.assertEqual(imported_db.get_slots_map()["occupied_slots"], 9)

        # Logout revokes token
        status, _ = http_json(self.base_url, "POST", "/api/auth/logout", {}, token=token)
        self.assertEqual(status, 200)
        status, _ = http_json(self.base_url, "GET", "/api/auth/me", token=token)
        self.assertEqual(status, 401)

    def test_sqlite_constraints_enforce_integrity(self) -> None:
        conn = sqlite3.connect(str(self.db_path))
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    "UPDATE parking_slots SET is_occupied = 1 WHERE slot_no = 1"
                )
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    """
                    INSERT INTO tickets (
                        ticket_id, slot_no, zone_code, reg_no, owner_name,
                        entry_time, exit_time, hours, rate_per_hour, total_charge, status
                    )
                    VALUES (9999, 1, 'CAR', 'ZZ99ZZ9999', 'Bad', 100, NULL, NULL, 30, NULL, 'COMPLETED')
                    """
                )
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
