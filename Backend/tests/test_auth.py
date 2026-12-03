"""Registration, login and token checks."""
from datetime import datetime, timedelta, timezone

import jwt

import main


def test_register_success(client):
    r = client.post("/auth/register", json={"username": "shanki", "email": "shanki@example.com", "password": "shanki@123"})
    assert r.status_code == 201
    assert r.json()["message"] == "User registered"


def test_password_is_stored_as_argon2_hash(client):
    client.post("/auth/register", json={"username": "shanki", "email": "shanki@example.com", "password": "shanki@123"})
    db = main.SessionLocal()
    stored = db.query(main.User).filter_by(username="shanki").first().password_hash
    db.close()
    assert stored.startswith("$argon2") and "shanki@123" not in stored


def test_register_duplicate_user(client):
    body = {"username": "shanki", "email": "shanki@example.com", "password": "shanki@123"}
    client.post("/auth/register", json=body)
    r = client.post("/auth/register", json=body)
    assert r.status_code == 400
    assert r.json()["detail"] == "User already exists"


def test_register_invalid_email(client):
    r = client.post("/auth/register", json={"username": "shanki", "email": "shankiexample.com", "password": "shanki@123"})
    assert r.status_code == 422


def test_register_blank_password(client):
    r = client.post("/auth/register", json={"username": "shanki", "email": "shanki@example.com", "password": ""})
    assert r.status_code == 422


def test_login_returns_signed_jwt(client):
    client.post("/auth/register", json={"username": "shanki", "email": "shanki@example.com", "password": "shanki@123"})
    r = client.post("/auth/login", json={"username": "shanki", "password": "shanki@123"})
    assert r.status_code == 200
    token = r.json()["access_token"]
    payload = jwt.decode(token, main.SECRET_KEY, algorithms=["HS256"])
    assert payload["username"] == "shanki" and "exp" in payload


def test_login_wrong_password_and_unknown_user_give_same_error(client):
    client.post("/auth/register", json={"username": "shanki", "email": "shanki@example.com", "password": "shanki@123"})
    wrong_password = client.post("/auth/login", json={"username": "shanki", "password": "wrong"})
    unknown_user = client.post("/auth/login", json={"username": "nobody", "password": "shanki@123"})
    assert wrong_password.status_code == unknown_user.status_code == 401
    assert wrong_password.json()["detail"] == unknown_user.json()["detail"] == "Invalid username or password"


def test_login_blank_fields(client):
    r = client.post("/auth/login", json={"username": "", "password": ""})
    assert r.status_code == 422


def test_protected_route_without_token(client):
    r = client.get("/dashboard")
    assert r.status_code == 401
    assert r.json()["detail"] == "Not authenticated"


def test_old_style_forged_token_is_rejected(client, shanki):
    r = client.get("/dashboard", headers={"Authorization": "Bearer dummy_token_for_shanki"})
    assert r.status_code == 401


def test_token_signed_with_another_key_is_rejected(client, shanki):
    forged = jwt.encode({"sub": "1", "username": "shanki", "exp": datetime.now(timezone.utc) + timedelta(hours=1)},
                        "attacker-key-that-is-not-the-server-key", algorithm="HS256")
    r = client.get("/dashboard", headers={"Authorization": f"Bearer {forged}"})
    assert r.status_code == 401


def test_expired_token_is_rejected(client, shanki):
    expired = jwt.encode({"sub": "1", "username": "shanki", "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
                         main.SECRET_KEY, algorithm="HS256")
    r = client.get("/dashboard", headers={"Authorization": f"Bearer {expired}"})
    assert r.status_code == 401


def test_inactive_user_cannot_log_in_or_use_token(client, shanki):
    db = main.SessionLocal()
    db.query(main.User).filter_by(username="shanki").update({"is_active": False})
    db.commit(); db.close()
    assert client.get("/dashboard", headers=shanki).status_code == 401
    r = client.post("/auth/login", json={"username": "shanki", "password": "Secret@123"})
    assert r.status_code == 401
