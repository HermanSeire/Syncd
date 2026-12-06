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

# Reject uploads bigger than 20 MB
app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024

# profile setup rules
MIN_EXTRA_PHOTOS = 2
BIO_MIN = 200
BIO_MAX = 1000

# Profile photos: allowed file types and where they're saved
ALLOWED_PHOTO_TYPES = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
UPLOAD_FOLDER = os.path.join("static", "uploads")

# Configure CS50 Library to use SQLite database
db = SQL("sqlite:///syncd.db")

# Spotify / Apple Music connection routes (see connection.py)
connection.init_app(app, db)


# The following function was generated with the help of Claude to enhance appearance the messaging feature
@app.context_processor
def inject_unread_count():
    """Make the number of unread messages available on every page (for the nav badge)."""
    if not session.get("user_id"):
        return {"unread_count": 0}
    rows = db.execute(
        "SELECT COUNT(*) AS n FROM messages WHERE receiver_id = ? AND read_at IS NULL",
        session["user_id"],
    )
    return {"unread_count": rows[0]["n"]}


@app.errorhandler(413)
def file_too_large(error):
    return apology("photo must be smaller than 20 MB", 413)


@app.after_request
def after_request(response):
    """Ensure responses aren't cached"""
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Expires"] = 0
    response.headers["Pragma"] = "no-cache"
    return response

# Pages an unfinished user is still allowed to use
SETUP_ALLOWED = {"index", "profile", "photo", "photos", "static", "logout", "login", "register"}

@app.before_request
def require_profile_complete():
    if (session.get("user_id")
        and request.endpoint is not None
        and request.endpoint not in SETUP_ALLOWED
        # The following line was generated with the help of Claude
        and request.blueprint != "connection"  # Spotify pages (connection.py) are part of setup
        and not profile_complete(session["user_id"])):
        flash("Finish setting up your profile before using Syncd!")
        return redirect("/profile")

# The following function was generated with the help of Claude to enhance the profile setup feature
@app.route("/")
def index():
    username = None
    next_steps = []
    if session.get("user_id"):
        rows = db.execute("SELECT username, bio, photo FROM users WHERE id = ?", session["user_id"])
        if rows:
            username = rows[0]["username"]

            # Suggest what the user should do next, most important first
            spotify = db.execute(
                "SELECT 1 FROM music_connections WHERE user_id = ? AND service = 'spotify'",
                session["user_id"],
            )
            if not spotify:
                next_steps.append({
                    "text": "Connect Spotify so we can match you by music taste",
                    "link": "/connect",
                    "button": "Connect Spotify",
                })
            if not rows[0]["photo"]:
                next_steps.append({
                    "text": "Add a profile photo",
                    "link": "/profile",
                    "button": "Add photo",
                })
            extra = db.execute(
                "SELECT COUNT(*) AS n FROM user_photos WHERE user_id = ?", session["user_id"]
            )[0]["n"]
            if extra < MIN_EXTRA_PHOTOS:
                next_steps.append({
                    "text": f"Add at least {MIN_EXTRA_PHOTOS} more photos",
                    "link": "/profile",
                    "button": "Add photos",
                })
            if len((rows[0]["bio"] or "").strip()) < BIO_MIN:
                next_steps.append({
                    "text": f"Write a bio of at least {BIO_MIN} characters",
                    "link": "/profile",
                    "button": "Write bio",
                })
    return render_template("index.html", username=username, next_steps=next_steps)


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

    # See if username was submitted
    if not username:
        return apology("must provide username", 400)

    # See if username isn't taken
    duplicates = db.execute("SELECT username FROM users WHERE username = ?", username)
    if len(duplicates) != 0:
        return apology("this username already exists", 400)

    # See if password was submitted and confirmed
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

    # See if username and password were submitted
    if not request.form.get("username"):
        return apology("must provide username", 403)
    if not request.form.get("password"):
        return apology("must provide password", 403)

    # See if username exists and password is correct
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
    if request.method == "POST":
        bio = (request.form.get("bio") or "").strip()
        if len(bio) < BIO_MIN or len(bio) > BIO_MAX:
            return apology(f"Bio must be {BIO_MIN}-{BIO_MAX} characters (yours is {len(bio)})", 400)
        db.execute("UPDATE users SET bio = ? WHERE id = ?", bio, session["user_id"])
        return redirect("/profile")

    rows = db.execute("SELECT username, bio, photo FROM users WHERE id = ?", session["user_id"])
    top_artists = db.execute("SELECT name FROM user_artists WHERE user_id = ? ORDER BY rank LIMIT 10",
    session["user_id"],
    )
    extra_photos = db.execute(
        "SELECT filename FROM user_photos WHERE user_id = ? ORDER BY id",
        session["user_id"],
    )
    return render_template(
        "profile.html",
        username=rows[0]["username"],
        bio=rows[0]["bio"],
        photo=rows[0]["photo"],
        top_artists=top_artists,
        extra_photos=extra_photos,
        bio_min=BIO_MIN,
        bio_max=BIO_MAX
    )

# The following function was generated with the help of Claude to enhance the profile setup feature by incorporating image upload management
def save_upload(file):
    """Validate and save uploaded image. Returns the filename if successful, or None if invalid."""
    if not file or file.filename == "":
        return None
    # Only accept image files, and keep their extension so browsers show them correctly
    extension = os.path.splitext(file.filename)[1].lower()
    if extension not in ALLOWED_PHOTO_TYPES:
        return None
    # Save under a random name so uploads can't clash or overwrite anything
    filename = f"{uuid.uuid4().hex}{extension}"
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    file.save(os.path.join(UPLOAD_FOLDER, filename))
    return filename

# The following function was generated with the help of Claude to enhance the profile setup feature by improving navigation after form submissions
def back_to_page(default="/profile"):
    """Where to redirect after a form: the hidden 'next' field, but only if it is a page on syncd."""
    page = request.form.get("next") or default
    if not page.startswith("/") or page.startswith("//"):
        page = default
    return redirect(page)


@app.route("/photo", methods=["POST"])
@login_required
def photo():
    filename = save_upload(request.files.get("photo"))
    if not filename:
        return apology("Photo must be a jpg, png, webp or gif", 400)

    # The following lines were generated with the help of Claude
    old_photo = db.execute("SELECT photo FROM users WHERE id = ?", session["user_id"])
    if old_photo and old_photo[0]["photo"]:
        old_path = os.path.join(UPLOAD_FOLDER, os.path.basename(old_photo[0]["photo"]))
        if os.path.isfile(old_path):
            os.remove(old_path)
    
    db.execute("UPDATE users SET photo = ? WHERE id = ?", filename, session["user_id"])
    return back_to_page()

@app.route("/photos", methods=["POST"])
@login_required
def photos():
    saved = 0
    for file in request.files.getlist("photos"):
        filename = save_upload(file)
        if filename:
            db.execute("INSERT INTO user_photos (user_id, filename) VALUES (?, ?)", session["user_id"], filename)
            saved += 1
    if saved == 0:
        return apology("Please upload at least one jpg, png, webp or gif", 400)
    return back_to_page()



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
            user = rows[0]
            user["shared"] = shared_artists(session["user_id"], user["id"])
            user["photos"] = photos_of(user["id"])
            return render_template("swipecard.html", user=user)
    if request.method == "POST":
        target_id = request.form.get("target_id")
        direction = request.form.get("direction")

        # Check the form before saving anything
        if direction not in ("0", "1"):
            return apology("invalid swipe", 400)
        try:
            target_id = int(target_id)
        except (TypeError, ValueError):
            return apology("invalid swipe", 400)
        if target_id == session["user_id"]:
            return apology("you can't swipe on yourself", 400)
        target = db.execute("SELECT username FROM users WHERE id = ?", target_id)
        if not target:
            return apology("user not found", 404)
        already = db.execute("SELECT 1 FROM swipes WHERE swiper_id = ? AND target_id = ?", session["user_id"], target_id)
        if already:
            return redirect("/swipecard")

        db.execute("INSERT INTO swipes (swiper_id, target_id, direction) VALUES (?, ?, ?)", session["user_id"], target_id, int(direction))
        if direction == "1":
            liked_back = db.execute("SELECT 1 FROM swipes WHERE swiper_id = ? AND target_id = ? AND direction = 1", target_id, session["user_id"])
            if liked_back:
                flash("It's a match! You and {} liked each other.".format(target[0]["username"]))
        # Liking from someone's full profile goes back there; from Discover, to the next card
        return back_to_page("/swipecard")

# The following function was generated with the help of Claude to enhance the user profile feature by showing the user other users' profiles in detail
@app.route("/user/<username>")
@login_required
def user_profile(username):
    """Another user's full profile: all their photos, bio and music."""
    rows = db.execute("SELECT id, username, bio, photo FROM users WHERE username = ?", username)
    if len(rows) != 1:
        return apology("user not found", 404)
    user = rows[0]
    me = session["user_id"]
    if user["id"] == me:
        return redirect("/profile")

    user["photos"] = photos_of(user["id"])
    user["score"] = music_score(me, user["id"])
    user["shared"] = shared_artists(me, user["id"], limit=10)
    user["top_artists"] = db.execute(
        "SELECT name FROM user_artists WHERE user_id = ? ORDER BY rank LIMIT 10", user["id"]
    )

    # What the buttons at the bottom should be: Like/Pass, Message, or nothing
    swiped = db.execute("SELECT direction FROM swipes WHERE swiper_id = ? AND target_id = ?", me, user["id"])
    user["swiped"] = swiped[0]["direction"] if swiped else None
    user["matched"] = is_match(me, user["id"])
    return render_template("user.html", user=user)


@app.route("/matches")
@login_required
def matches():
    me = session["user_id"]
    matches = db.execute("""
        SELECT users.id, users.username, users.bio, users.photo,
            -- Latest message between us (for the preview line)
            (SELECT body FROM messages
              WHERE (sender_id = ? AND receiver_id = users.id) OR (sender_id = users.id AND receiver_id = ?)
              ORDER BY sent_at DESC, id DESC LIMIT 1) AS last_body,
            (SELECT sender_id FROM messages
              WHERE (sender_id = ? AND receiver_id = users.id) OR (sender_id = users.id AND receiver_id = ?)
              ORDER BY sent_at DESC, id DESC LIMIT 1) AS last_sender,
            (SELECT MAX(sent_at) FROM messages
              WHERE (sender_id = ? AND receiver_id = users.id) OR (sender_id = users.id AND receiver_id = ?)) AS last_at,
            -- Messages they sent me that I haven't opened yet
            (SELECT COUNT(*) FROM messages
              WHERE sender_id = users.id AND receiver_id = ? AND read_at IS NULL) AS unread
        FROM swipes AS mine
        JOIN swipes AS theirs ON mine.target_id = theirs.swiper_id AND mine.swiper_id = theirs.target_id
        JOIN users ON users.id = mine.target_id
        WHERE mine.swiper_id = ? AND mine.direction = 1 AND theirs.direction = 1
        ORDER BY COALESCE(last_at, MAX(mine.swiped_at, theirs.swiped_at)) DESC
    """, me, me, me, me, me, me, me, me)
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
        body = (request.form.get("message") or "").strip()
        if not body or len(body) > 500:
            return apology("message must be between 1 and 500 characters", 400)
        db.execute("INSERT INTO messages (sender_id, receiver_id, body) VALUES (?, ?, ?)", session["user_id"], other_user_id, body)
        return redirect(f"/chat/{username}")

    # Opening the chat marks their messages to me as read
    db.execute(
        "UPDATE messages SET read_at = CURRENT_TIMESTAMP WHERE sender_id = ? AND receiver_id = ? AND read_at IS NULL",
        other_user_id, session["user_id"],
    )
    messages = db.execute("SELECT sender_id, receiver_id, body, sent_at FROM messages WHERE (sender_id = ? AND receiver_id = ?) OR (sender_id = ? AND receiver_id = ?) ORDER BY sent_at ASC, id ASC", session["user_id"], other_user_id, other_user_id, session["user_id"])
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
    return round(len(shared) / len(combined) * 100)

# The following function was generated with the help of Claude
def shared_artists(user_a, user_b, limit=3):
    """Names of artists both users listen to, best-ranked first (for "You both like ...")."""
    rows = db.execute(
        "SELECT a.name FROM user_artists AS a "
        "JOIN user_artists AS b ON a.artist_id = b.artist_id "
        "WHERE a.user_id = ? AND b.user_id = ? "
        "ORDER BY a.rank + b.rank LIMIT ?",
        user_a, user_b, limit
    )
    return [row["name"] for row in rows]

def photos_of(user_id):
    """Filenames of a user's extra photos, oldest first."""
    rows = db.execute("SELECT filename FROM user_photos WHERE user_id = ? ORDER BY id", user_id)
    return [row["filename"] for row in rows]

def profile_complete(user_id):
    """True when user has a profile photo at least 2 photos and a bio."""
    user = db.execute("SELECT bio, photo FROM users WHERE id = ?", user_id)
    if not user:
        return False 
    extra = db.execute("SELECT COUNT(*) AS n FROM user_photos WHERE user_id = ?", user_id
    )[0]["n"]
    return (bool(user[0]["photo"]) and len((user[0]["bio"] or "").strip()) >= BIO_MIN and extra >= MIN_EXTRA_PHOTOS)