# Faloop-discord-feed

Standalone Discord webhook feed for **S-Rank spawns and deaths** from [faloop.app](https://faloop.app/).
Made to work with HoneyHunts.

Join the Honeyhunts community [discord here](https://discord.gg/6sBwsQ3kyN)
## Features
- **Full S-Rank Spawn & Death lifecycle** over Faloop's current Socket.IO v4 `/legacy` stream (`/messaging/socket.io/` via Engine.IO v4 HTTP long-polling):
  - **Spawns (`spawn`):** Posts a Discord embed with world, mob name, zone, `(x, y)` coordinates, `/ctp` command, Sonar map image, and optional DC + expansion role pings (including Dawntrail).
  - **Coordinate updates (`spawn_location`):** Edits the active embed in-place if coordinates are added or corrected after the initial spawn report.
  - **Scheduled relay releases (`spawn_release`):** Updates scheduled spawn embeds once released.
  - **False spawns (`spawn_false`):** Crosses out the active embed as **False Spawn**.
  - **Deaths (`death` & `mobworldkill`):** Crosses out the active spawn embed as **Killed** and sends a death timestamp message, while ignoring *"Report Sniped"* clicks (`snipedNum`).
- **Complete ARR – Dawntrail Coordinates:** Uses `faloop_pois.json` (all 1,282 Faloop POIs including all 6 Dawntrail zones, with `hunts.db` fallback).
- **Resilient Reconnects:** Re-authenticates a fresh Faloop session automatically with exponential backoff whenever the socket disconnects.

> **Note on Regions:** Faloop restricts live **spawn** notifications to your authenticated Faloop account's region (e.g., EU accounts receive Light & Chaos spawns). Death timers are broadcast globally; by default `NOTIFY_DEATH_WITHOUT_SPAWN=false` only posts deaths for spawns this bot posted.

## Setup

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Copy `env_example.env` to `.env` and fill in your `FALOOP_USERNAME`, `FALOOP_PASSWORD`, `FALOOP_WEBHOOK`, and optional Discord role IDs.
3. Run the bot:
   ```bash
   python faloopSocketIO.py
   ```

Credits to [SlashNephy/Divination (FaloopIntegration)](https://github.com/SlashNephy/Divination/tree/master/FaloopIntegration) for the original Faloop integration protocol research.
