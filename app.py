import os
import uuid
from cs50 import SQL
from dotenv import load_dotenv
from flask import Flask, flash, redirect, render_template, request, session
from flask_session import Session
from werkzeug.security import check_password_hash, generate_password_hash

import connection
from helpers import apology, login_required
# Load API keys (Spotify, Apple Music) from .env
load_dotenv()

# Configure application
app = Flask(__name__)

# Configure session to use filesystem (instead of signed cookies)
app.config["SESSION_PERMANENT"] = False
app.config["SESSION_TYPE"] = "filesystem"
Session(app)

# Configure CS50 Library to use SQLite database
db = SQL("sqlite:///syncd.db")

# Spotify / Apple Music connection routes (see connection.py)
connection.init_app(app, db)


@app.after_request
def after_request(response):
    """Ensure responses aren't cached"""
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Expires"] = 0
    response.headers["Pragma"] = "no-cache"
    return response


@app.route("/")
def index():
    username = None
    if session.get("user_id"):
        rows = db.execute("SELECT username FROM users WHERE id = ?", session["user_id"])
        if rows:
            username = rows[0]["username"]
    return render_template("index.html", username=username)


@app.route("/about")
def about():
    return redirect("/")


@app.route("/contact")
def contact():
    return redirect("/")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template("register.html")

    username = request.form.get("username")
    password = request.form.get("password")

    # Ensure username was submitted
    if not username:
        return apology("must provide username", 400)

    # Ensure username isn't taken
    duplicates = db.execute("SELECT username FROM users WHERE username = ?", username)
    if len(duplicates) != 0:
        return apology("this username already exists", 400)

    # Ensure password was submitted and confirmed
    if not password:
        return apology("must provide password", 400)
    if password != request.form.get("confirmation"):
        return apology("passwords do not match", 400)

    # Insert user and log them in
    session["user_id"] = db.execute(
        "INSERT INTO users (username, hash) VALUES(?, ?)",
        username,
        generate_password_hash(password, method="pbkdf2:sha256"),
    )

    # Redirect user to home page
    return redirect("/")


@app.route("/login", methods=["GET", "POST"])
def login():
    # Forget any user_id
    session.clear()

    if request.method == "GET":
        return render_template("login.html")

    # Ensure username and password were submitted
    if not request.form.get("username"):
        return apology("must provide username", 403)
    if not request.form.get("password"):
        return apology("must provide password", 403)

    # Ensure username exists and password is correct
    rows = db.execute("SELECT * FROM users WHERE username = ?", request.form.get("username"))
    if len(rows) != 1 or not check_password_hash(rows[0]["hash"], request.form.get("password")):
        return apology("invalid username and/or password", 403)

    # Remember which user has logged in
    session["user_id"] = rows[0]["id"]

    # Redirect user to home page
    return redirect("/")


@app.route("/logout")
def logout():
    # Forget any user_id
    session.clear()

    # Redirect user to home page
    return redirect("/")

@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    rows = db.execute("SELECT username, bio, photo FROM users WHERE id = ?", session["user_id"])
    if request.method == "GET":
        return render_template("profile.html", bio=rows[0]["bio"], photo=rows[0]["photo"], username=rows[0]["username"])
    else:
        rows = db.execute("SELECT bio, photo FROM users WHERE id = ?", session["user_id"])
        if request.method == "POST":
            bio = request.form.get("bio")
            db.execute("UPDATE users SET bio = ? WHERE id = ?", bio, session["user_id"])
            return redirect("/profile")

@app.route("/photo", methods=["GET", "POST"])
@login_required
def photo():
    file = request.files.get("photo")
    if not file or file.filename == "":
        return apology("must provide a photo", 400)

    filename = f"{uuid.uuid4().hex}"
    file.save(os.path.join("static","uploads",filename))

    db.execute("UPDATE users SET photo = ? WHERE id = ?", filename, session["user_id"])
    return redirect("/profile")

@app.route("/swipecard", methods=["GET", "POST"])
@login_required
def swipecard():
    rows = db.execute("SELECT id, username, bio, photo FROM users WHERE id != ? AND id NOT IN (SELECT target_id FROM swipes WHERE swiper_id = ?)", session["user_id"], session["user_id"])
    if request.method == "GET":
        for row in rows:
            row["score"] = music_score(session["user_id"], row["id"])
        rows.sort(key=lambda row: row["score"] if row["score"] is not None else -1, reverse=True)
        if not rows:
            return render_template("swipecard.html", user=None)
        else:
            return render_template("swipecard.html", user=rows[0])
    if request.method == "POST":
        target_id = request.form.get("target_id")
        direction = request.form.get("direction")
        db.execute("INSERT INTO swipes (swiper_id, target_id, direction) VALUES (?, ?, ?)", session["user_id"], target_id, direction)
        if direction == "1":
                liked_back = db.execute("SELECT 1 FROM swipes WHERE swiper_id = ? AND target_id = ? AND direction = 1", target_id, session["user_id"])
                if liked_back:
                    flash("It's a match! You and {} liked each other.".format(rows[0]["username"]))
        return redirect("/swipecard")

@app.route("/matches")
@login_required
def matches():
    matches = db.execute("""
        SELECT users.username, users.bio, users.photo FROM swipes AS mine
        JOIN swipes AS theirs ON mine.target_id = theirs.swiper_id AND mine.swiper_id = theirs.target_id
        JOIN users ON users.id = mine.target_id
        WHERE mine.swiper_id = ? AND mine.direction = 1 AND theirs.direction = 1
    """, session["user_id"])
    return render_template("matches.html", matches=matches)

@app.route("/chat/<username>", methods=["GET", "POST"])
@login_required
def chat(username):
    rows = db.execute("SELECT id FROM users WHERE username = ?", username)
    if len(rows) != 1:
        return apology("user not found", 404)
    other_user_id = rows[0]["id"]
    if not is_match(session["user_id"], other_user_id):
        return apology("you are not matched with this user", 403)
    if request.method == "POST":
        body = request.form.get("message")
        if not body:
            return apology("must provide a message", 400)
        if not body or len(body) > 500:
            return apology("message must be between 1 and 500 characters", 400)
        db.execute("INSERT INTO messages (sender_id, receiver_id, body) VALUES (?, ?, ?)", session["user_id"], other_user_id, body)
        return redirect(f"/chat/{username}")
    messages = db.execute("SELECT sender_id, receiver_id, body, sent_at FROM messages WHERE (sender_id = ? AND receiver_id = ?) OR (sender_id = ? AND receiver_id = ?) ORDER BY sent_at ASC", session["user_id"], other_user_id, other_user_id, session["user_id"])
    return render_template("chat.html", messages=messages, username=username)

def is_match(a, b):
    rows = db.execute(
        "SELECT 1 FROM swipes AS x JOIN swipes AS y "
        "ON x.swiper_id = y.target_id AND x.target_id = y.swiper_id "
        "WHERE x.swiper_id = ? AND x.target_id = ? AND x.direction = 1 AND y.direction = 1",
        a, b
    )
    return len(rows) > 0

def music_score(user_a, user_b):
    rows_a = db.execute("SELECT artist_id FROM user_artists WHERE user_id = ?", user_a)
    rows_b = db.execute("SELECT artist_id FROM user_artists WHERE user_id = ?", user_b)

    artists_a = {row["artist_id"] for row in rows_a}
    artists_b = {row["artist_id"] for row in rows_b}

    if not artists_a or not artists_b:
        return None

    shared = artists_a & artists_b
    combined = artists_a | artists_b
    if round(len(shared) / len(combined) * 100) == 0:
        return ("No shared artists yet.")
    return round(len(shared) / len(combined) * 100)