import os
import sqlite3
from contextlib import asynccontextmanager, closing
from datetime import datetime, timedelta, timezone
from hashlib import scrypt, sha256
from hmac import compare_digest
from pathlib import Path
from secrets import token_bytes, token_urlsafe
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import Cookie, Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from species_catalog import (
    CatalogResults,
    Species,
    SpeciesUpdate,
    can_edit_species,
    initialize_catalog,
    search_species,
    species_record,
)

ROOT = Path(__file__).resolve().parent
DATABASE = Path(os.environ.get("AQUARIUM_DB", ROOT / "data" / "aquarium.sqlite3"))
DIST = ROOT / "dist"
VENUE_TIMEZONE = timezone(timedelta(hours=8))
SESSION_COOKIE = "aquarium_session"
SESSION_AGE = timedelta(days=7)


def connect():
    db = sqlite3.connect(DATABASE, timeout=5, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def venue_now():
    return datetime.now(VENUE_TIMEZONE).isoformat(timespec="seconds")


@asynccontextmanager
async def lifespan(app: FastAPI):
    DATABASE.parent.mkdir(parents=True, exist_ok=True)
    with closing(connect()) as db, db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS slots (
                id INTEGER PRIMARY KEY,
                starts_at TEXT NOT NULL UNIQUE,
                remaining INTEGER NOT NULL CHECK (remaining >= 0)
            );
            CREATE TABLE IF NOT EXISTS reservations (
                code TEXT PRIMARY KEY,
                request_id TEXT NOT NULL UNIQUE,
                slot_id INTEGER NOT NULL REFERENCES slots(id),
                quantity INTEGER NOT NULL CHECK (quantity BETWEEN 1 AND 10)
            );
            CREATE TABLE IF NOT EXISTS accounts (
                id INTEGER PRIMARY KEY,
                username TEXT NOT NULL UNIQUE,
                salt BLOB NOT NULL,
                password_hash BLOB NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sessions (
                token_hash TEXT PRIMARY KEY,
                account_id INTEGER NOT NULL REFERENCES accounts(id),
                expires_at INTEGER NOT NULL
            );
        """)
        db.execute("BEGIN IMMEDIATE")
        if "account_id" not in {row["name"] for row in db.execute("PRAGMA table_info(reservations)")}:
            db.execute("ALTER TABLE reservations ADD COLUMN account_id INTEGER REFERENCES accounts(id)")
        db.execute("CREATE INDEX IF NOT EXISTS reservations_account ON reservations(account_id)")
        initialize_catalog(db)
        db.execute("COMMIT")
        today = datetime.now(VENUE_TIMEZONE).date()
        for offset in range(1, 4):
            date = today + timedelta(days=offset)
            for hour, capacity in [(10, 1), (14, 12)]:
                db.execute(
                    "INSERT OR IGNORE INTO slots (starts_at, remaining) VALUES (?, ?)",
                    (f"{date}T{hour}:00:00+08:00", capacity),
                )
    yield


app = FastAPI(title="水族馆预约 API", lifespan=lifespan)


class Slot(BaseModel):
    id: int
    starts_at: datetime
    remaining: int


class ReservationRequest(BaseModel):
    slot_id: int = Field(gt=0, strict=True)
    quantity: int = Field(ge=1, le=10, strict=True)
    request_id: UUID


class Reservation(BaseModel):
    code: UUID
    starts_at: datetime
    quantity: int


class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=30, pattern=r"^[a-zA-Z0-9_-]+$")
    password: str = Field(min_length=8, max_length=128)


class Account(BaseModel):
    id: int
    username: str


SessionToken = Annotated[str | None, Cookie(alias=SESSION_COOKIE)]


def token_digest(token: str) -> str:
    return sha256(token.encode()).hexdigest()


def password_digest(password: str, salt: bytes) -> bytes:
    return scrypt(password.encode(), salt=salt, n=2**15, r=8, p=1, maxmem=64 * 1024**2)


def signed_in_account(token: SessionToken = None) -> Account | None:
    if not token:
        return None
    with closing(connect()) as db:
        account = db.execute(
            """SELECT a.id, a.username FROM sessions s JOIN accounts a ON a.id = s.account_id
               WHERE s.token_hash = ? AND s.expires_at > ?""",
            (token_digest(token), datetime.now(timezone.utc).timestamp()),
        ).fetchone()
    return Account(**dict(account)) if account else None


def require_account(account: Annotated[Account | None, Depends(signed_in_account)]) -> Account:
    if account is None:
        raise HTTPException(401, "请先登录")
    return account


SignedIn = Annotated[Account, Depends(require_account)]


def open_session(db, account_id: int, response: Response, request: Request, previous: str | None):
    token = token_urlsafe(32)
    lifetime = int(SESSION_AGE.total_seconds())
    now = int(datetime.now(timezone.utc).timestamp())
    db.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))
    if previous:
        db.execute("DELETE FROM sessions WHERE token_hash = ?", (token_digest(previous),))
    db.execute("INSERT INTO sessions VALUES (?, ?, ?)", (token_digest(token), account_id, now + lifetime))
    response.set_cookie(
        SESSION_COOKIE, token, max_age=lifetime, httponly=True,
        samesite="strict", secure=request.url.scheme == "https",
    )


@app.post("/api/account/register", response_model=Account, status_code=201)
def register(credentials: Credentials, response: Response, request: Request, token: SessionToken = None):
    username = credentials.username.lower()
    salt = token_bytes(16)
    digest = password_digest(credentials.password, salt)
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        try:
            account_id = db.execute(
                "INSERT INTO accounts (username, salt, password_hash) VALUES (?, ?, ?)",
                (username, salt, digest),
            ).lastrowid
        except sqlite3.IntegrityError:
            raise HTTPException(409, "该用户名已被使用") from None
        open_session(db, account_id, response, request, token)
    return {"id": account_id, "username": username}


@app.post("/api/account/login", response_model=Account)
def login(credentials: Credentials, response: Response, request: Request, token: SessionToken = None):
    with closing(connect()) as db:
        account = db.execute(
            "SELECT id, username, salt, password_hash FROM accounts WHERE username = ?",
            (credentials.username.lower(),),
        ).fetchone()
        digest = password_digest(credentials.password, account["salt"] if account else bytes(16))
        if not account or not compare_digest(digest, account["password_hash"]):
            raise HTTPException(401, "用户名或密码不正确")
        with db:
            db.execute("BEGIN IMMEDIATE")
            open_session(db, account["id"], response, request, token)
    return Account(id=account["id"], username=account["username"])


@app.get("/api/account/me", response_model=Account)
def current_account(account: SignedIn, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return account


@app.post("/api/account/logout", status_code=204)
def logout(token: SessionToken = None):
    if token:
        with closing(connect()) as db:
            db.execute("DELETE FROM sessions WHERE token_hash = ?", (token_digest(token),))
    response = Response(status_code=204)
    response.delete_cookie(SESSION_COOKIE, httponly=True, samesite="strict")
    return response


RESERVATION_QUERY = """
    SELECT r.code, r.slot_id, r.quantity, r.account_id, s.starts_at
    FROM reservations AS r JOIN slots AS s ON s.id = r.slot_id
"""


@app.get("/api/slots", response_model=list[Slot])
def list_slots():
    with closing(connect()) as db:
        return [
            dict(row) for row in db.execute(
                "SELECT id, starts_at, remaining FROM slots WHERE starts_at > ? ORDER BY starts_at",
                (venue_now(),),
            )
        ]


@app.post("/api/reservations", response_model=Reservation, status_code=201)
def reserve(request: ReservationRequest, account: SignedIn):
    with closing(connect()) as db, db:
        # Serialize competing writers so retries and capacity checks see committed data.
        db.execute("BEGIN IMMEDIATE")
        existing = db.execute(
            RESERVATION_QUERY + " WHERE r.request_id = ?", (str(request.request_id),)
        ).fetchone()
        if existing:
            if (existing["account_id"], existing["slot_id"], existing["quantity"]) != (
                account.id, request.slot_id, request.quantity
            ):
                raise HTTPException(409, "该提交编号已用于其他预约")
            return dict(existing)

        slot = db.execute("SELECT starts_at FROM slots WHERE id = ?", (request.slot_id,)).fetchone()
        if slot is None:
            raise HTTPException(404, "场次不存在")
        if slot["starts_at"] <= venue_now():
            raise HTTPException(409, "该场次已开始，请选择其他场次")
        updated = db.execute(
            "UPDATE slots SET remaining = remaining - ? WHERE id = ? AND remaining >= ?",
            (request.quantity, request.slot_id, request.quantity),
        )
        if updated.rowcount != 1:
            raise HTTPException(409, "剩余名额不足，请调整人数或选择其他场次")

        code = str(uuid4())
        db.execute(
            """INSERT INTO reservations (code, request_id, slot_id, quantity, account_id)
               VALUES (?, ?, ?, ?, ?)""",
            (code, str(request.request_id), request.slot_id, request.quantity, account.id),
        )
        return {"code": code, "starts_at": slot["starts_at"], "quantity": request.quantity}


@app.get("/api/reservations", response_model=list[Reservation])
def my_reservations(account: SignedIn, response: Response):
    response.headers["Cache-Control"] = "no-store"
    with closing(connect()) as db:
        rows = db.execute(
            RESERVATION_QUERY + " WHERE r.account_id = ? ORDER BY s.starts_at DESC, r.rowid DESC",
            (account.id,),
        )
        return [dict(row) for row in rows]


@app.get("/api/reservations/{code}", response_model=Reservation)
def find_reservation(code: UUID, account: Annotated[Account | None, Depends(signed_in_account)], response: Response):
    response.headers["Cache-Control"] = "no-store"
    with closing(connect()) as db:
        reservation = db.execute(
            RESERVATION_QUERY + " WHERE r.code = ? AND (r.account_id IS NULL OR r.account_id = ?)",
            (str(code), account.id if account else None),
        ).fetchone()
    if reservation is None:
        raise HTTPException(404, "未找到预约，请检查预约编号")
    return dict(reservation)


@app.get("/booking/", include_in_schema=False)
@app.get("/my-reservations/", include_in_schema=False)
@app.get("/species-management/", include_in_schema=False)
def booking_page():
    page = DIST / "index.html"
    if not page.is_file():
        raise HTTPException(503, "请先执行 npm.cmd run build")
    return FileResponse(page)


@app.get("/api/species", response_model=CatalogResults)
def species_list(
    account: Annotated[Account | None, Depends(signed_in_account)],
    response: Response,
    q: Annotated[str, Query(max_length=120)] = "",
    location: Annotated[str, Query(max_length=120)] = "",
):
    response.headers["Cache-Control"] = "no-store"
    with closing(connect()) as db:
        locations = [row["location"] for row in db.execute("SELECT DISTINCT location FROM species ORDER BY location")]
        return {
            "items": search_species(db, q, location),
            "locations": locations,
            "can_edit": account is not None and can_edit_species(db, account.id),
        }


@app.put("/api/species/{species_id}", response_model=Species)
def update_species(species_id: str, changes: SpeciesUpdate, account: SignedIn):
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if not can_edit_species(db, account.id):
            raise HTTPException(403, "当前账号没有物种编辑权限")
        current = db.execute("SELECT version FROM species WHERE id = ?", (species_id,)).fetchone()
        if current is None:
            raise HTTPException(404, "未找到该物种")
        if current["version"] != changes.version:
            raise HTTPException(409, "这条记录已更新，请重新加载后再编辑")
        db.execute(
            """UPDATE species SET name = :name, english_name = :english_name,
               scientific_name = :scientific_name, description = :description,
               location = :location, tank_type = :tank_type, rarity = :rarity, version = version + 1
               WHERE id = :id""",
            {**changes.model_dump(), "id": species_id},
        )
        return species_record(db.execute("SELECT * FROM species WHERE id = ?", (species_id,)).fetchone())


def grant_species_editor(username: str) -> bool:
    with closing(connect()) as db:
        account = db.execute("SELECT id FROM accounts WHERE username = ?", (username.lower(),)).fetchone()
        if account is None:
            return False
        db.execute("INSERT OR IGNORE INTO species_editors (account_id) VALUES (?)", (account["id"],))
    return True


app.mount("/booking/assets", StaticFiles(directory=DIST / "assets", check_dir=False), name="assets")
app.mount("/", StaticFiles(directory=ROOT / "site", html=True), name="site")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="水族馆本地管理")
    parser.add_argument("action", choices=["grant-species-editor"])
    parser.add_argument("username", help="已注册的本地账号")
    user = parser.parse_args()
    if not grant_species_editor(user.username):
        parser.exit(1, "未找到此账号，请先在网站注册。\n")
    print(f"已授予 {user.username} 物种编辑权限。")
