Syncd

Made by Herman Seire and Julian Lynch

Syncd is a dating app where you get matched based on the music you listen to. We built it because we think music taste says a lot about someone. If you both have the same artist on repeat, you probably have something to talk about.

You make a profile with some photos and a bio, connect your Spotify, and start swiping. Syncd looks at your top artists and compares them with everyone else's, so the people you have the most in common with show up first. Each card shows how much your taste overlaps and which artists you both like. If two people like each other, it's a match and you can start chatting.

## Video


## Requirements

- Python 3.9 or newer
- sqlite3
- These packages: cs50, flask>=3.0, flask-session, pyjwt[crypto], python-dotenv, requests
- A Spotify account and a Spotify Developer app, which is free

## Setup

1) Clone the repo and go into the folder:

git clone https://github.com/HermanSeire/Syncd.git
cd Syncd


2) Make a virtual environment and turn it on:

python3 -m venv .venv
source .venv/bin/activate


3) Install everything:

pip install -r requirements.txt


4) The database isn't in the repo, so make it from the schema:

sqlite3 syncd.db < schema.sql


5) Then you'll need a `.env` file with your Spotify keys (next section).

## Configuration

To read people's top artists, Syncd uses the Spotify API, which means you need your own keys. It takes about five minutes:

1. Go to https://developer.spotify.com/dashboard and make a new app.
2. For the redirect URI, put `http://127.0.0.1:5001/connect/spotify/callback`. It has to be `127.0.0.1`, not `localhost`, because Spotify won't accept `localhost`.
3. Tick "Web API" and save.
4. In the app's settings, copy the Client ID and Client Secret.
5. New Spotify apps are in development mode, which means only people you add under "User Management" can log in. Add every Spotify account you want to test with, or it won't let them connect.

Then make a file called `.env` in the Syncd folder that looks like this, with your own values:

SPOTIFY_CLIENT_ID=your_client_id
SPOTIFY_CLIENT_SECRET=your_client_secret
SPOTIFY_REDIRECT_URI=http://127.0.0.1:5001/connect/spotify/callback


Heads up: the port (5001) has to be the same everywhere: in `.env`, in the Spotify dashboard, and when you run Flask.

## Running

flask --app app run --port 5001


Go to http://127.0.0.1:5001 and you should see the "Welcome to Syncd" page with Register and Log in buttons.

## Using it

Start by registering. The home page will give you a checklist of what's left to set up.

Before you can swipe, you have to finish your profile: a profile picture, at least 2 more photos, and a bio between 200 and 1000 characters. We made this required so nobody's swiping on empty profiles. Everything else stays locked until you're done.

Next, hit "Connect music" in the nav bar and log in with Spotify. Your top artists get saved and show up on your profile.

Then go to Discover. People you have the most music in common with come first, and you'll see your match percentage and a few artists you both like. Click their name or photo to see their full profile, with all their photos and their top artists. You can like or pass them.

If you both like each other, you'll get an "It's a match!" message, and they'll show up under Matches. From there you can open their profile or click their row to chat. New messages show up without refreshing the page, and the red number in the nav bar tells you how many you haven't read.

To try matching yourself, you'll need two accounts. The easiest way is a normal window and a private window, with a full profile in each, and then like each other from both sides.