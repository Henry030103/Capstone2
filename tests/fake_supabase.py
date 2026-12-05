"""An in-memory stand-in for the parts of Supabase that src/accounts.py uses (no network).

It mimics the real service closely enough to test the client and the UI: email confirmation,
password check, access and refresh tokens, and row-level security on user_settings (a user can
only see and change their own row). It records every request so tests can check what was sent.
"""

from __future__ import annotations

import base64
import hashlib
import time
from urllib.parse import parse_qs, urlsplit

BASE = "https://example-project.supabase.co"
ANON_KEY = "test-anon-key-not-real"


class FakeSupabase:
    def __init__(self, *, confirm_email: bool = True, token_lifetime: float = 3600.0):
        self.confirm_email = confirm_email
        self.token_lifetime = token_lifetime
        self.users: dict[str, dict] = {}          # email -> {id, password, confirmed}
        self.rows: dict[str, dict] = {}           # user_id -> settings row
        self.notes: dict[tuple, dict] = {}        # (user_id, ticker) -> note row
        self.guesses: list[dict] = []             # guess rows with an id
        self.next_guess_id = 1
        self.tokens: dict[str, str] = {}          # access token -> user id
        self.refresh_tokens: dict[str, str] = {}  # refresh token -> user id
        self.calls: list[dict] = []
        self.down = False
        self.pkce_codes: dict[str, tuple[str, str]] = {}   # code -> (email, challenge)
        self.counter = 0

    # ----- helpers for tests
    def add_user(self, email: str, password: str, *, confirmed: bool = True) -> str:
        self.counter += 1
        user_id = f"00000000-0000-0000-0000-{self.counter:012d}"
        self.users[email] = {"id": user_id, "password": password, "confirmed": confirmed}
        return user_id

    def google_return(self, authorize_url: str, email: str) -> dict:
        """Play Google + Supabase: the visitor picked ``email``. Returns the query the app comes back with."""
        query = {k: v[0] for k, v in parse_qs(urlsplit(authorize_url).query).items()}
        assert query["provider"] == "google" and query["code_challenge_method"] == "s256"
        if email not in self.users:
            self.add_user(email, "", confirmed=True)                 # Google accounts arrive confirmed
        self.counter += 1
        code = f"pkce-code-{self.counter}"
        self.pkce_codes[code] = (email, query["code_challenge"])
        back = {k: v[0] for k, v in parse_qs(urlsplit(query["redirect_to"]).query).items()}
        return {**back, "code": code}

    def _grant(self, email: str) -> dict:
        user = self.users[email]
        self.counter += 1
        access, refresh = f"access-{self.counter}", f"refresh-{self.counter}"
        self.tokens[access] = user["id"]
        self.refresh_tokens[refresh] = user["id"]
        return {"access_token": access, "refresh_token": refresh, "token_type": "bearer",
                "expires_in": int(self.token_lifetime), "expires_at": int(time.time() + self.token_lifetime),
                "user": {"id": user["id"], "email": email}}

    def _user_for(self, headers: dict) -> str | None:
        return self.tokens.get(str(headers.get("Authorization", "")).removeprefix("Bearer "))

    # ----- the transport src.accounts calls
    def __call__(self, method, url, headers, json=None, params=None):
        self.calls.append({"method": method, "url": url, "headers": dict(headers), "json": json, "params": params})
        if self.down:
            raise OSError("simulated outage")
        if headers.get("apikey") != ANON_KEY:
            return 401, {"message": "Invalid API key"}
        path = url.removeprefix(BASE)
        params = params or {}

        if path == "/auth/v1/signup":
            email = json["email"]
            if len(json["password"]) < 6:
                return 422, {"error_code": "weak_password", "msg": "Password should be at least 6 characters."}
            if email not in self.users:
                self.add_user(email, json["password"], confirmed=not self.confirm_email)
                if not self.confirm_email:
                    return 200, self._grant(email)
            return 200, {"id": self.users[email]["id"], "email": email}      # same shape for existing addresses

        if path == "/auth/v1/token" and params.get("grant_type") == "password":
            user = self.users.get(json["email"])
            if not user or user["password"] != json["password"]:
                return 400, {"error_code": "invalid_credentials", "msg": "Invalid login credentials"}
            if not user["confirmed"]:
                return 400, {"error_code": "email_not_confirmed", "msg": "Email not confirmed"}
            return 200, self._grant(json["email"])

        if path == "/auth/v1/token" and params.get("grant_type") == "pkce":
            entry = self.pkce_codes.pop(json.get("auth_code", ""), None)
            digest = hashlib.sha256(str(json.get("code_verifier", "")).encode()).digest()
            challenge = base64.urlsafe_b64encode(digest).decode().rstrip("=")
            if entry is None or entry[1] != challenge:
                return 400, {"error_code": "bad_code_verifier", "msg": "code challenge does not match previously saved code verifier"}
            return 200, self._grant(entry[0])

        if path == "/auth/v1/token" and params.get("grant_type") == "refresh_token":
            user_id = self.refresh_tokens.get(json["refresh_token"])
            if not user_id:
                return 400, {"error_code": "refresh_token_not_found", "msg": "Invalid Refresh Token"}
            email = next(e for e, u in self.users.items() if u["id"] == user_id)
            return 200, self._grant(email)

        if path == "/auth/v1/logout":
            self.tokens.pop(str(headers.get("Authorization", "")).removeprefix("Bearer "), None)
            return 204, None

        if path == "/auth/v1/recover":
            return 200, {}

        if path == "/rest/v1/user_settings":
            user_id = self._user_for(headers)
            if user_id is None:
                return 401, {"message": "JWT expired"}
            if method == "GET":
                wanted = str(params.get("user_id", "")).removeprefix("eq.")
                row = self.rows.get(wanted) if wanted == user_id else None        # row-level security
                keys = ("watchlist", "preferences", "last_seen", "last_seen_at")
                return 200, ([{k: row[k] for k in keys if k in row}] if row else [])
            if method == "POST":
                if json["user_id"] != user_id:
                    return 403, {"message": "new row violates row-level security policy"}
                row = self.rows.setdefault(user_id, {"watchlist": [], "preferences": {}})
                row.update({k: v for k, v in json.items() if k != "user_id"})
                return 201, None
            if method == "DELETE":
                wanted = str(params.get("user_id", "")).removeprefix("eq.")
                if wanted == user_id:
                    self.rows.pop(user_id, None)
                return 204, None
        if path == "/rest/v1/user_stock_notes":
            return self._notes(method, headers, json, params)
        if path == "/rest/v1/user_guesses":
            return self._guesses(method, headers, json, params)
        return 404, {"message": "not found"}

    def _notes(self, method, headers, json, params):
        user_id = self._user_for(headers)
        if user_id is None:
            return 401, {"message": "JWT expired"}
        if method == "GET":
            wanted = str(params.get("user_id", "")).removeprefix("eq.")
            rows = [r for (uid, _), r in self.notes.items() if uid == user_id and wanted == user_id]
            return 200, [{k: r[k] for k in ("ticker", "note", "rules")} for r in rows]
        if method == "POST":
            if json["user_id"] != user_id:
                return 403, {"message": "new row violates row-level security policy"}
            self.notes[(user_id, json["ticker"])] = dict(json)
            return 201, None
        if method == "DELETE":
            if str(params.get("user_id", "")).removeprefix("eq.") == user_id:
                self.notes.pop((user_id, str(params.get("ticker", "")).removeprefix("eq.")), None)
            return 204, None
        return 405, {"message": "method not allowed"}

    def _guesses(self, method, headers, json, params):
        user_id = self._user_for(headers)
        if user_id is None:
            return 401, {"message": "JWT expired"}
        if method == "GET":
            wanted = str(params.get("user_id", "")).removeprefix("eq.")
            rows = [g for g in self.guesses if g["user_id"] == user_id and wanted == user_id]
            rows.sort(key=lambda g: g["target_date"], reverse=True)
            keys = ("id", "ticker", "input_date", "target_date", "guess", "model_direction", "actual")
            return 200, [{k: g.get(k) for k in keys} for g in rows]
        if method == "POST":
            if json["user_id"] != user_id:
                return 403, {"message": "new row violates row-level security policy"}
            if any(g["user_id"] == user_id and g["ticker"] == json["ticker"] and g["target_date"] == json["target_date"]
                   for g in self.guesses):
                return 201, None                                   # ignore-duplicates
            self.guesses.append({**json, "id": self.next_guess_id, "actual": None})
            self.next_guess_id += 1
            return 201, None
        if method == "PATCH":
            wanted_id = str(params.get("id", "")).removeprefix("eq.")
            for g in self.guesses:
                if str(g["id"]) == wanted_id and g["user_id"] == user_id:
                    g.update(json)
            return 204, None
        return 405, {"message": "method not allowed"}
