# Decision 0002 — YouTube as an option (Creator Studio)

_Date: 2026-12-02 · Status: accepted (developer: „YouTube erstmal als Option, aber voll funktionsfähig, falls ausgewählt")_

## What we needed

Real channel numbers in Compago: subscribers, views, videos, analytics over time, per video.
Never invented numbers. Without a connection Compago stays fully offline, as before.

## What it does

- **Off by default.** Nothing goes to the internet until the user connects a channel on the
  page "Creator Studio". Disconnecting deletes the stored access and revokes it at Google.
- **Sign-in in the browser** (Google's own page). Compago never sees the password.
  Method: OAuth 2.0 for installed apps with PKCE and a loopback address (127.0.0.1),
  as Google recommends for desktop programs.
- **Read only.** Scopes: `youtube.readonly` and `yt-analytics.readonly`. Compago cannot
  upload, delete or change anything on the channel.
- **Stored encrypted.** The refresh token and the app key are encrypted with Windows DPAPI
  (`CryptProtectData`): only the user's Windows account on this PC can read them. The file is
  `secrets.bin` next to the database. Backups of the database do not contain it.
- **Numbers are kept locally** (tables `yt_*`, migration 17), so the page works offline and
  shows "Stand: …" with the time of the last sync.
- **Quota-friendly.** One sync costs a few API units (Google allows 10 000 per day). It runs
  on request and at most every 3 hours automatically while Compago is open.

## Why no new library

Google's Python client (`google-api-python-client`, `google-auth-oauthlib`) would add about
ten packages. The few calls Compago needs are plain HTTPS + JSON, which Python's standard
library (`urllib`, `http.server`, `json`) handles. DPAPI is called through `ctypes`.
So `requirements.txt` stays unchanged.

## What the user has to do once

Google only allows sign-ins for apps that have a key ("OAuth client") from the Google Cloud
Console. The steps are shown on the Creator Studio page and in the README:

1. console.cloud.google.com → new project (any name).
2. Enable "YouTube Data API v3" and "YouTube Analytics API".
3. OAuth consent screen: "External", add your own Google address as a test user.
4. Credentials → Create → OAuth client ID → **Desktop app**. Copy Client-ID and secret into Compago.

## Other platforms

`integrations/platforms.py` lists TikTok, Instagram and Twitch with the same interface, but
they are not built: each needs its own developer approval and decision.

## How it is tested

Against a local fake Google server (`tests/fake_google.py`): sign-in, token refresh, expired
access, quota error, offline, sync, analytics. Not tested against the real Google account —
that needs the user's own key.
