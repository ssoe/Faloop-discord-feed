import os
import requests
from dotenv import load_dotenv

load_dotenv()

BASE_URL = "https://faloop.app"

SESSION_HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Origin": BASE_URL,
    "Referer": f"{BASE_URL}/",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
}


def getJWTsessionID(session: requests.Session) -> dict:
    """Step 1: Obtain an initial guest sessionId and JWT from Faloop."""
    url = f"{BASE_URL}/api/auth/user/refresh"
    session.headers.update(SESSION_HEADERS)
    session.headers["Origin"] = BASE_URL
    session.headers["Referer"] = f"{BASE_URL}/"

    response = session.post(url, json={"sessionId": None}, timeout=15)
    response.raise_for_status()
    payload = response.json()
    if not payload.get("success"):
        raise RuntimeError(f"Failed to refresh Faloop session: {payload}")
    return payload


def login(
    session: requests.Session,
    session_id: str,
    jwt_token: str,
    username: str,
    password: str,
) -> dict:
    """Step 2: Exchange credentials + guest session for an authenticated Faloop session."""
    url = f"{BASE_URL}/api/auth/user/login"
    session.headers.update(SESSION_HEADERS)
    session.headers["Origin"] = BASE_URL
    session.headers["Referer"] = f"{BASE_URL}/login"
    session.headers["Authorization"] = jwt_token

    data = {
        "sessionId": session_id,
        "username": username,
        "password": password,
        "rememberMe": False,
    }
    response = session.post(url, json=data, timeout=15)
    response.raise_for_status()
    payload = response.json()
    if not payload.get("success"):
        raise RuntimeError(f"Faloop login rejected: {payload}")
    return payload


def init_app_session(session: requests.Session, session_id: str, jwt_token: str) -> dict:
    """Step 3: Initialize Faloop's server-side app session & permissions before connecting Socket.IO."""
    url = f"{BASE_URL}/api/app"
    session.headers.update(SESSION_HEADERS)
    session.headers["Referer"] = f"{BASE_URL}/"
    session.headers["Authorization"] = jwt_token

    response = session.get(url, params={"sessionId": session_id}, timeout=15)
    response.raise_for_status()
    payload = response.json()
    if not payload.get("success"):
        raise RuntimeError(f"Faloop /api/app initialization failed: {payload}")
    return payload


def authenticate(username: str, password: str) -> tuple[str, str, dict]:
    """
    Performs the full 3-step Faloop authentication flow:
      1. POST /api/auth/user/refresh  -> guest sessionId + JWT
      2. POST /api/auth/user/login    -> authenticated sessionId + JWT
      3. GET  /api/app?sessionId=...  -> registers spawn/window access for the session

    Returns (session_id, jwt_token, app_session_info).
    """
    with requests.Session() as session:
        refresh_resp = getJWTsessionID(session)
        refresh_data = refresh_resp.get("data") or {}
        guest_sid = refresh_data.get("sessionId")
        guest_token = refresh_data.get("token")
        if not guest_sid or not guest_token:
            raise RuntimeError(f"Missing sessionId/token in refresh response: {refresh_resp}")

        login_resp = login(session, guest_sid, guest_token, username, password)
        login_data = login_resp.get("data") or {}
        auth_sid = login_data.get("sessionId") or guest_sid
        auth_token = login_data.get("token") or guest_token

        app_resp = init_app_session(session, auth_sid, auth_token)
        app_session = (app_resp.get("data") or {}).get("session") or {}
        return auth_sid, auth_token, app_session


if __name__ == "__main__":
    env_user = os.getenv("FALOOP_USERNAME")
    env_pass = os.getenv("FALOOP_PASSWORD")
    if not env_user or not env_pass:
        print("Error: FALOOP_USERNAME or FALOOP_PASSWORD not found in environment variables.")
    else:
        sid, _, app_sess = authenticate(env_user, env_pass)
        spawn_access = ((app_sess.get("access") or {}).get("mobStatus") or {}).get("spawns") or {}
        print(f"Login successful! sessionId={sid} | userId={app_sess.get('id')} | spawn_access_S={spawn_access.get('S')}")
