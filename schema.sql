CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
    username TEXT NOT NULL UNIQUE,
    bio TEXT,
    photo TEXT,
    hash TEXT NOT NULL
);
CREATE UNIQUE INDEX username ON users (username);

-- One connected music service (Spotify or Apple Music) per user
CREATE TABLE music_connections (
    user_id INTEGER PRIMARY KEY NOT NULL,
    service TEXT NOT NULL CHECK (service IN ('spotify', 'apple')),
    access_token TEXT NOT NULL,
    refresh_token TEXT,
    expires_at INTEGER,
    external_id TEXT,
    display_name TEXT,
    connected_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users (id)
);
