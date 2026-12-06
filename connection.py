# The following functions were generated with the help of Claude to add the music connection feature

"""Connect a Syncd account to Spotify or Apple Music.

Spotify uses the OAuth 2.0 authorization code flow: we send the user to
Spotify, Spotify sends them back to /connect/spotify/callback with a code,
and we trade that code for tokens.

Apple Music uses MusicKit JS in the browser: we hand the page a signed
"developer token", MusicKit asks the user to sign in with their Apple ID,
and the page posts the resulting "Music User Token" back to us.

A user can have at most one connected service at a time; connecting a new
one replaces the old one.
"""

import os
import secrets
import time
from urllib.parse import urlencode

import jwt
import requests
from flask import Blueprint, flash, jsonify, redirect, render_template, request, session, url_for

from helpers import login_required

bp = Blueprint("connection", __name__)

SERVICES = {"spotify": "Spotify", "apple": "Apple Music"}

SPOTIFY_AUTH_URL = "https://accounts.spotify.com/authorize"
SPOTIFY_TOKEN_URL = "https://accounts.spotify.com/api/token"
SPOTIFY_API_URL = "https://api.spotify.com/v1"
SPOTIFY_SCOPES = "user-read-email user-top-read user-read-recently-played"

# Apple lets developer tokens live up to 6 months; keep ours shorter.
APPLE_TOKEN_TTL = 60 * 60 * 12

db = None


def init_app(app, database):
    """Register the routes and make sure the connections table exists."""
    global db
    db = database
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS music_connections (
            user_id INTEGER PRIMARY KEY NOT NULL,
            service TEXT NOT NULL CHECK (service IN ('spotify', 'apple')),
            access_token TEXT NOT NULL,
            refresh_token TEXT,
            expires_at INTEGER,
            external_id TEXT,
            display_name TEXT,
            connected_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
        """
    )
    app.register_blueprint(bp)


def get_connection(user_id):
    """Return the user's music connection row, or None."""
    rows = db.execute("SELECT * FROM music_connections WHERE user_id = ?", user_id)
    return rows[0] if rows else None


def save_connection(user_id, service, access_token, refresh_token=None,
                    expires_at=None, external_id=None, display_name=None):
    """Store (or replace) the user's single music connection."""
    db.execute("DELETE FROM music_connections WHERE user_id = ?", user_id)
    db.execute(
        """
        INSERT INTO music_connections
            (user_id, service, access_token, refresh_token, expires_at, external_id, display_name)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        user_id, service, access_token, refresh_token, expires_at, external_id, display_name,
    )


# ---------------------------------------------------------------- config


def spotify_config():
    client_id = os.environ.get("SPOTIFY_CLIENT_ID")
    client_secret = os.environ.get("SPOTIFY_CLIENT_SECRET")
    if not client_id or not client_secret:
        return None
    return {
        "client_id": client_id,
        "client_secret": client_secret,
        # Spotify rejects "localhost" redirect URIs; use the loopback IP.
        "redirect_uri": os.environ.get(
            "SPOTIFY_REDIRECT_URI", "http://127.0.0.1:5000/connect/spotify/callback"
        ),
    }


def apple_config():
    team_id = os.environ.get("APPLE_TEAM_ID")
    key_id = os.environ.get("APPLE_KEY_ID")
    key_path = os.environ.get("APPLE_PRIVATE_KEY_PATH")
    if not team_id or not key_id or not key_path or not os.path.isfile(key_path):
        return None
    return {"team_id": team_id, "key_id": key_id, "key_path": key_path}


def apple_developer_token():
    """Sign a MusicKit developer token (ES256 JWT) with the .p8 key."""
    config = apple_config()
    with open(config["key_path"]) as f:
        private_key = f.read()
    now = int(time.time())
    return jwt.encode(
        {"iss": config["team_id"], "iat": now, "exp": now + APPLE_TOKEN_TTL},
        private_key,
        algorithm="ES256",
        headers={"kid": config["key_id"]},
    )


# ---------------------------------------------------------------- pages


@bp.route("/connect")
@login_required
def connect():
    connection = get_connection(session["user_id"])
    artist_count = db.execute(
        "SELECT COUNT(*) AS n FROM user_artists WHERE user_id = ?", session["user_id"]
    )[0]["n"]
    return render_template(
        "connect.html",
        connection=connection,
        artist_count=artist_count,
        service_name=SERVICES.get(connection["service"]) if connection else None,
        spotify_ready=spotify_config() is not None,
        apple_ready=apple_config() is not None,
    )


@bp.route("/disconnect", methods=["POST"])
@login_required
def disconnect():
    db.execute("DELETE FROM music_connections WHERE user_id = ?", session["user_id"])
    db.execute("DELETE FROM user_artists WHERE user_id = ?", session["user_id"])
    flash("Music service disconnected.")
    return redirect(url_for("connection.connect"))


@bp.route("/connect/refresh", methods=["POST"])
@login_required
def refresh_music():
    """Re-download the user's top artists from Spotify."""
    connection = get_connection(session["user_id"])
    if not connection or connection["service"] != "spotify":
        flash("Connect Spotify first.", "error")
        return redirect(url_for("connection.connect"))
    try:
        save_top_artists(session["user_id"])
    except requests.RequestException:
        flash("Couldn't reach Spotify. Please try again.", "error")
        return redirect(url_for("connection.connect"))
    flash("Your music was refreshed!")
    return redirect(url_for("connection.connect"))


# ---------------------------------------------------------------- Spotify


@bp.route("/connect/spotify")
@login_required
def spotify_start():
    config = spotify_config()
    if not config:
        flash("Spotify isn't configured on this server yet.", "error")
        return redirect(url_for("connection.connect"))

    # Random state ties the callback to this browser session (CSRF guard).
    state = secrets.token_urlsafe(16)
    session["spotify_state"] = state
    params = {
        "client_id": config["client_id"],
        "response_type": "code",
        "redirect_uri": config["redirect_uri"],
        "scope": SPOTIFY_SCOPES,
        "state": state,
        "show_dialog": "true",
    }
    return redirect(f"{SPOTIFY_AUTH_URL}?{urlencode(params)}")


@bp.route("/connect/spotify/callback")
@login_required
def spotify_callback():
    config = spotify_config()
    expected_state = session.pop("spotify_state", None)

    if request.args.get("error"):
        flash("Spotify connection was cancelled.", "error")
        return redirect(url_for("connection.connect"))
    if not config or not expected_state or request.args.get("state") != expected_state:
        flash("Spotify connection failed: invalid state. Please try again.", "error")
        return redirect(url_for("connection.connect"))

    code = request.args.get("code")
    try:
        token_response = requests.post(
            SPOTIFY_TOKEN_URL,
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": config["redirect_uri"],
            },
            auth=(config["client_id"], config["client_secret"]),
            timeout=10,
        )
        token_response.raise_for_status()
        tokens = token_response.json()

        profile_response = requests.get(
            f"{SPOTIFY_API_URL}/me",
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
            timeout=10,
        )
        profile_response.raise_for_status()
        profile = profile_response.json()
    except requests.RequestException:
        flash("Couldn't reach Spotify. Please try again.", "error")
        return redirect(url_for("connection.connect"))

    save_connection(
        session["user_id"],
        "spotify",
        tokens["access_token"],
        refresh_token=tokens.get("refresh_token"),
        expires_at=int(time.time()) + tokens.get("expires_in", 3600),
        external_id=profile.get("id"),
        display_name=profile.get("display_name") or profile.get("id"),
    )
    try:
        save_top_artists(session["user_id"])
    except requests.RequestException:
        flash("Connected, but couldn't load your top artists yet.", "error")
    flash("Spotify connected!")
    return redirect(url_for("connection.connect"))


def spotify_access_token(user_id):
    """Return a valid Spotify access token for the user, refreshing if needed.

    Use this whenever Syncd calls the Spotify API on a user's behalf.
    Returns None if the user hasn't connected Spotify.
    """
    connection = get_connection(user_id)
    if not connection or connection["service"] != "spotify":
        return None
    if connection["expires_at"] and connection["expires_at"] > time.time() + 60:
        return connection["access_token"]

    config = spotify_config()
    response = requests.post(
        SPOTIFY_TOKEN_URL,
        data={"grant_type": "refresh_token", "refresh_token": connection["refresh_token"]},
        auth=(config["client_id"], config["client_secret"]),
        timeout=10,
    )
    response.raise_for_status()
    tokens = response.json()
    db.execute(
        """
        UPDATE music_connections
        SET access_token = ?, refresh_token = ?, expires_at = ?
        WHERE user_id = ?
        """,
        tokens["access_token"],
        tokens.get("refresh_token", connection["refresh_token"]),
        int(time.time()) + tokens.get("expires_in", 3600),
        user_id,
    )
    return tokens["access_token"]


# ---------------------------------------------------------------- Apple Music


@bp.route("/connect/apple/developer-token")
@login_required
def apple_token():
    if not apple_config():
        return jsonify(error="Apple Music isn't configured on this server yet."), 503
    return jsonify(token=apple_developer_token())


@bp.route("/connect/apple", methods=["POST"])
@login_required
def apple_save():
    data = request.get_json(silent=True) or {}
    music_user_token = data.get("music_user_token")
    if not music_user_token:
        return jsonify(error="Missing Music User Token."), 400

    # Confirm the token works before saving it.
    try:
        response = requests.get(
            "https://api.music.apple.com/v1/me/storefront",
            headers={
                "Authorization": f"Bearer {apple_developer_token()}",
                "Music-User-Token": music_user_token,
            },
            timeout=10,
        )
        response.raise_for_status()
        storefront = response.json()["data"][0]["id"]
    except (requests.RequestException, KeyError, IndexError):
        return jsonify(error="Apple Music rejected the sign-in. Please try again."), 400

    save_connection(
        session["user_id"],
        "apple",
        music_user_token,
        display_name=f"Apple Music ({storefront.upper()} storefront)",
    )
    flash("Apple Music connected!")
    return jsonify(ok=True)

def save_top_artists(user_id):
    """Fetch the user's top 50 Spotify artists and store them."""
    token = spotify_access_token(user_id)
    if not token:
        return

    response = requests.get(
        f"{SPOTIFY_API_URL}/me/top/artists",
        headers={"Authorization": f"Bearer {token}"},
        params={"limit": 50, "time_range": "medium_term"},
        timeout=10,
    )
    response.raise_for_status()
    artists = response.json().get("items", [])

    db.execute("DELETE FROM user_artists WHERE user_id = ?", user_id)
    for rank, artist in enumerate(artists, start=1):
        db.execute(
            "INSERT INTO user_artists (user_id, artist_id, name, rank) VALUES (?, ?, ?, ?)",
            user_id, artist["id"], artist["name"], rank,
        )