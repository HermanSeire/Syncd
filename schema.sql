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

CREATE TABLE swipes (swiper_id INTEGER NOT NULL, 
    target_id INTEGER NOT NULL, 
    direction INTEGER NOT NULL CHECK (direction IN ('0', '1')), 
    swiped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (swiper_id, target_id),
    FOREIGN KEY (swiper_id) REFERENCES users (id),
    FOREIGN KEY (target_id) REFERENCES users (id)
    );

CREATE TABLE messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sender_id INTEGER NOT NULL,
    receiver_id INTEGER NOT NULL,
    body TEXT NOT NULL,
    sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    read_at TIMESTAMP,  -- NULL until the receiver opens the chat
    FOREIGN KEY (sender_id) REFERENCES users (id),
    FOREIGN KEY (receiver_id) REFERENCES users (id)
);

CREATE TABLE user_artists (
    user_id INTEGER NOT NULL,
    artist_id TEXT NOT NULL,
    name TEXT NOT NULL,
    rank INTEGER NOT NULL,
    PRIMARY KEY (user_id, artist_id),
    FOREIGN KEY (user_id) REFERENCES users (id)
);

CREATE TABLE user_photos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    filename TEXT NOT NULL,
    uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users (id)
);