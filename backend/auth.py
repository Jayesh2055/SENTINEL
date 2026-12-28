"""Local account, session and recovery handling."""

import asyncio
import hashlib
import hmac
import re
import secrets
import time
from uuid import uuid4

from pymysql.err import IntegrityError

from database import storage as db

from .config import LocalError, bounded, check

_lock = asyncio.Lock()
_failures = {}
SETUP_KEY = secrets.token_hex(32)


def digest(value):
    return hashlib.sha256(value.encode()).digest()


def new_code():
    return "-".join(re.findall(".{4}", secrets.token_hex(16).upper()))


def code_hash(code):
    return digest(re.sub(r"[\s-]", "", code.upper()))


async def password_key(password, salt):
    # scrypt-v1 uses the ASCII hex salt itself, not the original random bytes.
    return await asyncio.to_thread(
        hashlib.scrypt,
        password.encode(),
        salt=salt.encode(),
        n=131072,
        r=8,
        p=1,
        dklen=64,
        maxmem=192 * 1024 * 1024,
    )


async def hash_password(password):
    check(bounded(password, 128) and len(password) >= 15, "Use a password of 15 to 128 characters.")
    salt = secrets.token_hex(16)
    return "scrypt-v1$" + salt + "$" + (await password_key(password, salt)).hex()


async def matches(password, stored):
    version, salt, key = ((stored or "").split("$") + ["", ""])[:3]
    actual = await password_key(password, salt or secrets.token_hex(32))
    return version == "scrypt-v1" and hmac.compare_digest(actual.hex(), key)


def session_hash(request):
    token = request.cookies.get("sl", "")
    return digest(token) if re.fullmatch("[0-9a-f]{64}", token) else None


async def current_user(request):
    key = session_hash(request)
    if key:
        return await db.one(
            """SELECT u.id,u.display_name AS name,u.email
          FROM sessions s JOIN users u ON u.id=s.user_id
          WHERE s.token_hash=%s AND s.expires_at>UTC_TIMESTAMP()""",
            key,
        )


async def sign_out(request, response):
    await db.run("DELETE FROM sessions WHERE token_hash=%s", session_hash(request))
    response.set_cookie("sl", "", max_age=0, httponly=True, samesite="strict")


async def authenticate(request, response, action, data):
    check(isinstance(data.get("email"), str), "Enter your email address.")
    email = data["email"].strip().lower()
    check(
        len(email) <= 254
        and re.fullmatch(r"[a-z0-9.!#$%&'*+/=?^_{}|~\x60-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+", email),
        "Enter a valid email address.",
    )
    check(bounded(data.get("password"), 128), "Enter your password.")
    now = time.monotonic()
    for key, (_, until) in list(_failures.items()):
        if now >= until:
            del _failures[key]
    count, until = _failures.get(email, (0, now + 60))
    check(count < 6, "Too many attempts. Wait a minute and try again.", 429)
    check(not _lock.locked(), "Another sign-in is in progress. Try again in a moment.", 429)
    async with _lock:
        try:
            result = await _authenticate(request, response, action, data, email)
            _failures.pop(email, None)
            return result
        except (LocalError, IntegrityError) as exc:
            duplicate = isinstance(exc, IntegrityError) and exc.args[0] == 1062
            if duplicate or getattr(exc, "code", None) == 401:
                _failures[email] = (count + 1, until)
            if duplicate:
                raise LocalError(
                    "Account creation failed. Try signing in or use another email.", 409
                ) from None
            raise


async def _authenticate(request, response, action, data, email):
    password = data["password"]
    token = secrets.token_hex(32)
    remember = data.get("remember") is True
    seconds = 30 * 86400 if remember else 12 * 3600
    result = {}
    if action == "register":
        check(bounded(data.get("name"), 80), "Enter a name of up to 80 characters.")
        user_id = str(uuid4())
        result["recoveryCode"] = new_code()
        stored = await hash_password(password)
    elif action == "login":
        user = await db.one("SELECT id,password_hash FROM users WHERE email=%s", email)
        stored = user["password_hash"] if user else None
        check(await matches(password, stored), "Incorrect email or password.", 401)
        user_id = user["id"]
    else:
        check(bounded(data.get("code"), 80), "Enter your recovery code.")
        code = code_hash(data["code"])
        user = await db.one("SELECT id,recovery_hash FROM users WHERE email=%s", email)
        check(
            user and hmac.compare_digest(user["recovery_hash"], code),
            "Incorrect email or recovery code.",
            401,
        )
        next_hash = await hash_password(password)
        result["recoveryCode"] = new_code()
        async with db.transaction() as execute:
            changed = await execute(
                "UPDATE users SET password_hash=%s,recovery_hash=%s WHERE id=%s AND recovery_hash=%s",
                next_hash,
                code_hash(result["recoveryCode"]),
                user["id"],
                code,
            )
            check(changed == 1, "This recovery code has expired.", 401)
            await execute("DELETE FROM sessions WHERE user_id=%s", user["id"])
        return result

    async with db.transaction() as execute:
        if action == "register":
            first = not await execute("SELECT 1 FROM users LIMIT 1 FOR UPDATE")
            legacy = first and await execute("SELECT 1 FROM chats LIMIT 1")
            if legacy:
                key = data.get("setupKey")
                check(
                    isinstance(key, str) and hmac.compare_digest(digest(key), digest(SETUP_KEY)),
                    "To claim your existing chats, open the private link printed when you started Sentinel.",
                    403,
                )
            await execute(
                "INSERT INTO users(id,display_name,email,password_hash,recovery_hash) VALUES(%s,%s,%s,%s,%s)",
                user_id,
                data["name"].strip(),
                email,
                stored,
                code_hash(result["recoveryCode"]),
            )
            if legacy:
                await execute(
                    "INSERT INTO chat_owners(chat_id,user_id) SELECT id,%s FROM chats", user_id
                )
        users = await execute("SELECT password_hash FROM users WHERE id=%s FOR UPDATE", user_id)
        check(users and users[0]["password_hash"] == stored, "Please sign in again.", 401)
        await execute(
            "DELETE FROM sessions WHERE expires_at <= UTC_TIMESTAMP() OR token_hash=%s",
            session_hash(request),
        )
        await execute(
            "INSERT INTO sessions(token_hash,user_id,expires_at) VALUES(%s,%s,TIMESTAMPADD(SECOND,%s,UTC_TIMESTAMP()))",
            digest(token),
            user_id,
            seconds,
        )
        await execute("UPDATE users SET last_login_at=CURRENT_TIMESTAMP WHERE id=%s", user_id)
    response.set_cookie(
        "sl", token, max_age=seconds if remember else None, httponly=True, samesite="strict"
    )
    return result
