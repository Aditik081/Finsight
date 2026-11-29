import os
import hmac
import json
import base64
import hashlib
from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, HTTPException, Header
from pydantic import BaseModel, EmailStr
from database import db

users_collection = db["users"]

SECRET_KEY = os.getenv("JWT_SECRET", "finsight-super-secret-key-2026")

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


class SignupRequest(BaseModel):
    name: str
    email: str
    password: str


class LoginRequest(BaseModel):
    email: str
    password: str


def _hash_password(password: str, salt: str = None) -> str:
    salt = salt or os.urandom(16).hex()
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100_000)
    return f"{salt}${dk.hex()}"


def _verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt, _ = stored_hash.split("$", 1)
        return hmac.compare_digest(_hash_password(password, salt), stored_hash)
    except Exception:
        return False


def _create_token(user_id: str, email: str, name: str) -> str:
    payload = {
        "sub": user_id,
        "email": email,
        "name": name,
        "exp": int((datetime.now(timezone.utc) + timedelta(days=7)).timestamp())
    }
    raw = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode()
    sig = hmac.new(SECRET_KEY.encode(), raw.encode(), hashlib.sha256).hexdigest()
    return f"{raw}.{sig}"


def decode_token(token: str) -> dict:
    try:
        raw, sig = token.split(".", 1)
        expected_sig = hmac.new(SECRET_KEY.encode(), raw.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected_sig):
            raise ValueError("Invalid signature")
        payload = json.loads(base64.urlsafe_b64decode(raw.encode()).decode())
        if payload.get("exp", 0) < int(datetime.now(timezone.utc).timestamp()):
            raise ValueError("Token expired")
        return payload
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired token")


@router.post("/signup")
def signup(data: SignupRequest):
    email = data.email.strip().lower()
    name = data.name.strip()

    if not name or not email or len(data.password) < 6:
        raise HTTPException(
            status_code=400,
            detail="Name, valid email, and password (min 6 chars) are required."
        )

    if users_collection.find_one({"email": email}):
        raise HTTPException(status_code=409, detail="Email already registered.")

    user_doc = {
        "name": name,
        "email": email,
        "password_hash": _hash_password(data.password),
        "created_at": datetime.now(timezone.utc)
    }

    res = users_collection.insert_one(user_doc)
    user_id = str(res.inserted_id)
    token = _create_token(user_id, email, name)

    return {
        "token": token,
        "user": {"id": user_id, "name": name, "email": email}
    }


@router.post("/login")
def login(data: LoginRequest):
    email = data.email.strip().lower()
    user = users_collection.find_one({"email": email})

    if not user or not _verify_password(data.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    user_id = str(user["_id"])
    token = _create_token(user_id, user["email"], user["name"])

    return {
        "token": token,
        "user": {"id": user_id, "name": user["name"], "email": user["email"]}
    }


@router.get("/me")
def get_me(authorization: str = Header(default="")):
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing Bearer token")
    token = authorization.replace("Bearer ", "", 1).strip()
    return decode_token(token)