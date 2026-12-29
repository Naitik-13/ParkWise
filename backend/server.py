"""ParkWise REST API HTTP Server.

Built strictly with Python's standard library (http.server, json, urllib)
so it runs anywhere Python 3 is installed with zero pip dependencies.

Run:
    python backend/server.py
"""

from __future__ import annotations

from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import sys
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

# Support running directly via `python backend/server.py` as well as module import.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.database import (  # noqa: E402
    DEFAULT_DB_PATH,
    DEFAULT_REPORT_PATH,
    ParkWiseDB,
    ParkWiseError,
)

DEFAULT_HOST = os.environ.get("PARKWISE_HOST", "127.0.0.1")
DEFAULT_PORT = int(os.environ.get("PARKWISE_PORT", "8000"))
MAX_BODY_BYTES = 65_536
ALLOWED_ORIGIN = os.environ.get("PARKWISE_ALLOWED_ORIGIN", "").strip()

API_OVERVIEW = {
    "service": "ParkWise Smart Parking REST API",
    "database": "SQLite",
    "endpoints": {
        "public": [
            "GET  /",
            "GET  /api/health",
            "POST /api/auth/register",
            "POST /api/auth/login",
        ],
        "authenticated_bearer": [
            "POST /api/auth/logout",
            "GET  /api/auth/me",
            "GET  /api/slots",
            "GET  /api/slots/status",
            "POST /api/vehicles/park",
            "GET  /api/vehicles/search?reg=<REG_NO>",
            "GET  /api/tickets/<TICKET_OR_REG>",
            "POST /api/vehicles/checkout",
            "GET  /api/history",
            "GET  /api/reports/occupancy[?export=1]",
            "GET  /api/portal/profile",
            "POST /api/portal/profile",
            "GET  /api/portal/payments",
            "POST /api/portal/payments",
            "GET  /api/portal/insurance",
            "POST /api/portal/insurance",
        ],
    },
}

STATIC_FILES = {
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/account.html": ("account.html", "text/html; charset=utf-8"),
    "/portal": ("account.html", "text/html; charset=utf-8"),
    "/portal/": ("account.html", "text/html; charset=utf-8"),
    "/account.css": ("account.css", "text/css; charset=utf-8"),
    "/account.js": ("account.js", "text/javascript; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
}


class ParkWiseHTTPServer(ThreadingHTTPServer):
    """ThreadingHTTPServer carrying a shared ParkWiseDB instance."""

    daemon_threads = True

    def __init__(
        self,
        server_address: tuple[str, int],
        db: ParkWiseDB,
        report_path: Path = DEFAULT_REPORT_PATH,
        quiet: bool = False,
    ) -> None:
        self.db = db
        self.report_path = report_path
        self.quiet = quiet
        super().__init__(server_address, ParkWiseRequestHandler)


class ParkWiseRequestHandler(BaseHTTPRequestHandler):
    """Handles ParkWise JSON API routes."""

    server: ParkWiseHTTPServer
    server_version = "ParkWiseAPI/1.0"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        if self.server.quiet:
            return
        super().log_message(format, *args)

    def _set_common_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        if ALLOWED_ORIGIN:
            self.send_header("Access-Control-Allow-Origin", ALLOWED_ORIGIN)
            self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

    def _send_json(self, status_code: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._set_common_headers()
        self.end_headers()
        self.wfile.write(body)

    def _send_static(self, filename: str, content_type: str) -> None:
        path = PROJECT_ROOT / "web" / filename
        try:
            body = path.read_bytes()
        except OSError:
            self._send_error_json(HTTPStatus.NOT_FOUND, "Portal asset not found.", "NOT_FOUND")
            return
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self._set_common_headers()
        self.end_headers()
        self.wfile.write(body)

    def _send_error_json(self, status_code: int, message: str, code: str) -> None:
        self._send_json(
            status_code,
            {"error": {"code": code, "message": message}},
        )

    def _read_json_body(self) -> dict[str, Any]:
        raw_len = self.headers.get("Content-Length")
        if raw_len is None:
            raise ParkWiseError("Content-Length header is required.", 400, "MISSING_BODY")
        try:
            content_length = int(raw_len)
        except ValueError as exc:
            raise ParkWiseError("Invalid Content-Length header.", 400, "BAD_CONTENT_LENGTH") from exc

        if content_length < 0:
            raise ParkWiseError("Invalid Content-Length header.", 400, "BAD_CONTENT_LENGTH")
        if content_length > MAX_BODY_BYTES:
            raise ParkWiseError("Request body too large (max 64 KB).", 413, "PAYLOAD_TOO_LARGE")
        if content_length == 0:
            return {}

        raw_body = self.rfile.read(content_length)
        try:
            data = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ParkWiseError("Request body must be valid JSON.", 400, "INVALID_JSON") from exc

        if not isinstance(data, dict):
            raise ParkWiseError("JSON request body must be an object.", 400, "INVALID_JSON")
        return data

    def _extract_bearer_token(self) -> str:
        auth_header = self.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            raise ParkWiseError(
                "Missing Authorization header (expected 'Bearer <token>').",
                401,
                "UNAUTHORIZED",
            )
        token = auth_header[len("Bearer ") :].strip()
        if not token:
            raise ParkWiseError("Bearer token cannot be empty.", 401, "UNAUTHORIZED")
        return token

    def _require_auth(self) -> tuple[str, dict[str, Any]]:
        token = self._extract_bearer_token()
        session = self.server.db.authenticate_token(token)
        return token, session

    def _require_admin(self) -> tuple[str, dict[str, Any]]:
        token, session = self._require_auth()
        if session.get("role") != "admin":
            raise ParkWiseError("This route is available to administrators only.", 403, "FORBIDDEN")
        return token, session

    def _require_customer(self) -> tuple[str, dict[str, Any]]:
        token, session = self._require_auth()
        if session.get("role") != "customer":
            raise ParkWiseError("Sign in to a customer account to open this portal.", 403, "FORBIDDEN")
        return token, session

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(HTTPStatus.NO_CONTENT)
        self._set_common_headers()
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        query = parse_qs(parsed.query)

        try:
            if path in STATIC_FILES:
                filename, content_type = STATIC_FILES[path]
                self._send_static(filename, content_type)
                return

            if path == "/":
                self._send_json(HTTPStatus.OK, API_OVERVIEW)
                return

            if path == "/api/health":
                self._send_json(HTTPStatus.OK, self.server.db.health())
                return

            if path == "/api/auth/me":
                _, session = self._require_auth()
                self._send_json(HTTPStatus.OK, session)
                return

            if path == "/api/portal/profile":
                _, session = self._require_customer()
                self._send_json(HTTPStatus.OK, self.server.db.get_customer_profile(session["customer_id"]))
                return

            if path == "/api/portal/payments":
                _, session = self._require_customer()
                self._send_json(HTTPStatus.OK, self.server.db.get_customer_payments(session["customer_id"]))
                return

            if path == "/api/portal/insurance":
                _, session = self._require_customer()
                self._send_json(HTTPStatus.OK, self.server.db.get_customer_insurance(session["customer_id"]))
                return

            if path == "/api/slots":
                self._require_admin()
                self._send_json(HTTPStatus.OK, self.server.db.get_slots_map())
                return

            if path == "/api/slots/status":
                self._require_admin()
                self._send_json(HTTPStatus.OK, self.server.db.get_slots_status())
                return

            if path == "/api/vehicles/search":
                self._require_admin()
                reg_values = query.get("reg")
                if not reg_values or not reg_values[0].strip():
                    raise ParkWiseError("Query parameter 'reg' is required.", 400, "MISSING_PARAM")
                result = self.server.db.search_vehicle(reg_values[0])
                self._send_json(HTTPStatus.OK, result)
                return

            if path.startswith("/api/tickets/"):
                self._require_admin()
                identifier = unquote(path[len("/api/tickets/") :])
                if not identifier or "/" in identifier:
                    raise ParkWiseError("Invalid ticket identifier.", 400, "INVALID_PARAM")
                result = self.server.db.get_ticket(identifier)
                self._send_json(HTTPStatus.OK, result)
                return

            if path == "/api/history":
                self._require_admin()
                self._send_json(HTTPStatus.OK, self.server.db.get_history())
                return

            if path == "/api/reports/occupancy":
                self._require_admin()
                should_export = query.get("export", ["0"])[0] in ("1", "true", "yes")
                export_path = self.server.report_path if should_export else None
                self._send_json(HTTPStatus.OK, self.server.db.get_occupancy_report(export_path))
                return

            self._send_error_json(HTTPStatus.NOT_FOUND, f"Route not found: {path}", "NOT_FOUND")
        except ParkWiseError as err:
            self._send_error_json(err.status_code, err.message, err.code)
        except Exception:
            self._send_error_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                "An unexpected server error occurred.",
                "INTERNAL_ERROR",
            )

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"

        try:
            if path == "/api/auth/register":
                body = self._read_json_body()
                result = self.server.db.register_customer(
                    username=body.get("username"),
                    password=body.get("password"),
                    full_name=body.get("full_name"),
                    email=body.get("email"),
                    phone=body.get("phone", ""),
                )
                self._send_json(HTTPStatus.CREATED, result)
                return

            if path == "/api/auth/login":
                body = self._read_json_body()
                result = self.server.db.login(body.get("username"), body.get("password"))
                self._send_json(HTTPStatus.OK, result)
                return

            if path == "/api/auth/logout":
                token, _ = self._require_auth()
                self.server.db.logout(token)
                self._send_json(HTTPStatus.OK, {"message": "Logged out successfully."})
                return

            if path == "/api/portal/profile":
                _, session = self._require_customer()
                body = self._read_json_body()
                profile = self.server.db.update_customer_profile(
                    session["customer_id"],
                    full_name=body.get("full_name"),
                    email=body.get("email"),
                    phone=body.get("phone", ""),
                )
                self._send_json(HTTPStatus.OK, profile)
                return

            if path == "/api/portal/payments":
                _, session = self._require_customer()
                body = self._read_json_body()
                payment = self.server.db.create_customer_payment(
                    session["customer_id"],
                    amount_rupees=body.get("amount_rupees"),
                    method=body.get("method"),
                    description=body.get("description"),
                )
                self._send_json(HTTPStatus.CREATED, payment)
                return

            if path == "/api/portal/insurance":
                _, session = self._require_customer()
                body = self._read_json_body()
                policy = self.server.db.create_customer_insurance(
                    session["customer_id"],
                    provider=body.get("provider"),
                    plan_name=body.get("plan_name"),
                    reg_no=body.get("reg_no"),
                    renewal_date=body.get("renewal_date"),
                    premium_rupees=body.get("premium_rupees"),
                )
                self._send_json(HTTPStatus.CREATED, policy)
                return

            if path == "/api/vehicles/park":
                self._require_admin()
                body = self._read_json_body()
                ticket = self.server.db.park_vehicle(
                    vehicle_type=body.get("vehicle_type"),
                    reg_no=body.get("reg_no"),
                    owner_name=body.get("owner_name"),
                )
                self._send_json(HTTPStatus.CREATED, ticket)
                return

            if path == "/api/vehicles/checkout":
                self._require_admin()
                body = self._read_json_body()
                billing_mode = body.get("billing_mode", "auto")
                manual_hours = body.get("hours")
                receipt = self.server.db.checkout_vehicle(
                    reg_no=body.get("reg_no"),
                    billing_mode=billing_mode,
                    manual_hours=manual_hours,
                )
                self._send_json(HTTPStatus.OK, receipt)
                return

            self._send_error_json(HTTPStatus.NOT_FOUND, f"Route not found: {path}", "NOT_FOUND")
        except ParkWiseError as err:
            self._send_error_json(err.status_code, err.message, err.code)
        except Exception:
            self._send_error_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                "An unexpected server error occurred.",
                "INTERNAL_ERROR",
            )


def create_server(
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    db_path: Path = DEFAULT_DB_PATH,
    report_path: Path = DEFAULT_REPORT_PATH,
    quiet: bool = False,
) -> ParkWiseHTTPServer:
    db = ParkWiseDB(db_path=db_path)
    return ParkWiseHTTPServer((host, port), db=db, report_path=report_path, quiet=quiet)


def main() -> None:
    server = create_server()
    host, port = server.server_address[:2]
    print(f"ParkWise REST API running at http://{host}:{port}")
    print(f"SQLite database: {server.db.db_path}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down ParkWise REST API...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
