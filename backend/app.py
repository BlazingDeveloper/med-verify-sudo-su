import os
import re
from datetime import datetime, timedelta, timezone
from functools import wraps

from bson import ObjectId
from dotenv import load_dotenv
from flask import Flask, g, jsonify, request, session
from pymongo import DESCENDING, MongoClient
from pymongo.errors import DuplicateKeyError
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash

from verifier import VerificationError, process_claim

MAX_INPUT = 10_000
UNKNOWN_USER_HASH = generate_password_hash("unknown")


class BadRequest(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def text_field(data, name, label, max_length, required=True):
    value = data.get(name) or ""
    if not isinstance(value, str):
        raise BadRequest(f"{label} must be text.")
    value = value.strip()
    if required and not value:
        raise BadRequest(f"{label} is required.")
    if len(value) > max_length:
        raise BadRequest(f"{label} is too long.")
    return value


def create_app(db, gemini, secret_key, secure_cookies=False):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=secret_key,
        MAX_CONTENT_LENGTH=100_000,
        PERMANENT_SESSION_LIFETIME=timedelta(days=14),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=secure_cookies,
    )
    db.users.create_index("email", unique=True)
    db.claims.create_index([("user_id", 1), ("checked_at", DESCENDING)])
    db.submissions.create_index([("user_id", 1), ("submitted_at", DESCENDING)])

    def body():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            raise BadRequest("Send a JSON object.")
        return data

    def signed_in(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            user_id = session.get("user_id")
            g.user = db.users.find_one({"_id": ObjectId(user_id)}) if user_id else None
            if not g.user:
                raise BadRequest("Please sign in.", 401)
            return view(*args, **kwargs)
        return wrapper

    def start_session(user):
        session.clear()
        session.permanent = True
        session["user_id"] = str(user["_id"])
        return public(user)

    def public(user):
        return {"username": user["username"], "email": user["email"]}

    @app.errorhandler(BadRequest)
    def bad_request(error):
        return jsonify(error=str(error)), error.status

    @app.errorhandler(VerificationError)
    def verification_failed(error):
        app.logger.warning("verification failed: %s", error.__cause__ or error)
        return jsonify(error=str(error)), 502

    @app.errorhandler(Exception)
    def unexpected(error):
        if isinstance(error, HTTPException):
            return jsonify(error=error.description), error.code
        app.logger.exception("unexpected error")
        return jsonify(error="Something went wrong. Please try again."), 500

    @app.get("/")
    def home():
        return jsonify(status="ok")

    # Accounts

    @app.post("/signup")
    def signup():
        data = body()
        username = text_field(data, "username", "Username", 50)
        email = text_field(data, "email", "Email", 200).lower()
        password = data.get("password")
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise BadRequest("Enter a valid email address.")
        if not isinstance(password, str) or not 8 <= len(password) <= 200:
            raise BadRequest("Use a password with at least 8 characters.")
        user = {
            "username": username, "email": email, "password_hash": generate_password_hash(password),
            "created_at": datetime.now(timezone.utc),
        }
        try:
            db.users.insert_one(user)
        except DuplicateKeyError:
            raise BadRequest("An account with this email already exists.", 409)
        return jsonify(start_session(user)), 201

    @app.post("/login")
    def login():
        data = body()
        email = text_field(data, "email", "Email", 200).lower()
        password = data.get("password")
        user = db.users.find_one({"email": email})
        # Checks a hash even for an unknown email, so the reply time gives nothing away.
        correct = isinstance(password, str) and check_password_hash(user["password_hash"] if user else UNKNOWN_USER_HASH, password[:200])
        if not user or not correct:
            raise BadRequest("Wrong email or password.", 401)
        return jsonify(start_session(user))

    @app.post("/logout")
    def logout():
        session.clear()
        return "", 204

    @app.get("/me")
    @signed_in
    def me():
        return jsonify(public(g.user))

    # Claims

    @app.post("/medverify/check")
    @signed_in
    def check_claim():
        text = text_field(body(), "input", "A claim or link", MAX_INPUT)
        result = process_claim(text, gemini)
        db.claims.insert_one({**result, "user_id": g.user["_id"], "input": text, "checked_at": datetime.now(timezone.utc)})
        return jsonify(result)

    def own(collection, sort_by):
        rows = []
        for row in collection.find({"user_id": g.user["_id"]}).sort(sort_by, DESCENDING).limit(50):
            row["id"] = str(row.pop("_id"))
            del row["user_id"]
            row[sort_by] = row[sort_by].replace(tzinfo=timezone.utc).isoformat()
            rows.append(row)
        return jsonify(rows)

    @app.get("/medverify/history")
    @signed_in
    def history():
        return own(db.claims, "checked_at")

    @app.get("/medverify/submissions")
    @signed_in
    def submissions():
        return own(db.submissions, "submitted_at")

    @app.post("/medverify/submissions")
    @signed_in
    def submit_claim():
        data = body()
        if data.get("verdict") not in ("correct", "incorrect"):
            raise BadRequest("Choose whether the claim is correct or incorrect.")
        db.submissions.insert_one({
            "user_id": g.user["_id"],
            "claim": text_field(data, "claim", "The claim", 2000),
            "verdict": data["verdict"],
            "reasoning": text_field(data, "reasoning", "Your reasoning", 5000, required=False),
            "sources": text_field(data, "sources", "Sources", 2000, required=False),
            "submitted_at": datetime.now(timezone.utc),
        })
        return "", 201

    return app


def main():
    load_dotenv()
    missing = [name for name in ("GEMINI_API_KEY", "MONGO_URI", "SECRET_KEY") if not os.environ.get(name)]
    if missing:
        raise SystemExit(f"Set {', '.join(missing)} in backend/.env. See .env.example")

    from google import genai
    from google.genai import types

    gemini = genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options=types.HttpOptions(timeout=30_000))
    db = MongoClient(os.environ["MONGO_URI"], serverSelectionTimeoutMS=5000).get_default_database("medverify")
    secure = os.environ.get("SECURE_COOKIES") == "true"
    # Not port 5000: macOS uses that one for AirPlay.
    create_app(db, gemini, os.environ["SECRET_KEY"], secure).run(port=int(os.environ.get("PORT", 5001)))


if __name__ == "__main__":
    main()
