# Resale Watch — Bucht der Träumer 2027

Get a **Telegram message** whenever new resale tickets appear on
[tixforgigs.shop](https://tixforgigs.shop/de/events/75574) for
*Bucht der Träumer\* 2027* (event 75574).

The shop does not release new ticket products — only resold tickets become
available. This watcher polls the shop's public JSON API every 5 minutes and
notifies you the moment a new resale listing (`state: ON_SALE`) shows up.
Each listing is announced exactly once.

It is read-only: it never logs in, never buys anything.

**How it works:** a GitHub Actions workflow runs `check_resales.py` every
5 minutes. The script compares current resale listings against the IDs in
`state/resales.json` and sends a Telegram message for anything new. The
workflow commits the updated state file back to this repo (that commit is
also a log of what was detected and when).

---

## Setup (one-time, ~5 minutes)

### 1. Create a Telegram bot

1. In Telegram, open **[t.me/BotFather](https://t.me/BotFather)** and send `/newbot`.
2. Pick a display name (e.g. `Resale Watch`) and a username (must end in `bot`,
   e.g. `my_resale_watch_bot`).
3. BotFather replies with a **token** that looks like `123456789:AAH-...`.
   Keep it secret — anyone with it can write to your bot's chat.

### 2. Find your chat ID

1. In Telegram, open a chat with your new bot and send it any message (e.g. `hi`).
2. Visit `https://api.telegram.org/bot<TOKEN>/getUpdates` in a browser,
   replacing `<TOKEN>` with your bot token.
3. In the JSON response, look for `result → 0 → message → chat → id`.
   That number is your **chat ID**.
   *(If `result` is empty, send the bot another message and reload.)*

### 3. Get the repo onto your GitHub

- **Fork:** use the *Fork* button on this repository (or ask whoever hosts it
  to share it as a template).
- **Or create your own repo:** create a new **empty** repository on GitHub and
  push these files into it:

  ```sh
  git remote add origin https://github.com/YOU/YOUR-REPO.git
  git push -u origin main
  ```

Public or private both work:

- **Public repo** (recommended): GitHub Actions is free and unlimited.
- **Private repo**: also works, but a 5-minute interval uses roughly
  ~2,500–3,000 Actions minutes per month (free plan allows 2,000; paid plans
  more). If you're on the free plan and hit the limit, raise the cron interval
  in `.github/workflows/resale-watch.yml` (e.g. `*/10 * * * *`).

### 4. Add the secrets

In your repo: **Settings → Secrets and variables → Actions → New repository secret**

| Name                | Value                                  |
| ------------------- | -------------------------------------- |
| `TELEGRAM_BOT_TOKEN`| the token from BotFather (step 1)      |
| `TELEGRAM_CHAT_ID`  | your chat ID from step 2               |

Also check **Settings → Actions → General → Workflow permissions** is set to
**"Read and write permissions"** (needed so the bot can commit the state file).

### 5. Test it

1. Open the **Actions** tab. If GitHub asks you to enable workflows, do so.
2. Select **Resale watch** in the left sidebar → **Run workflow** (top right).
3. Tick **`test_notification`** and click **Run workflow**.
4. After ~30 seconds you should receive a test message from your bot. ✅

Done — the watcher now runs automatically every 5 minutes.

---

## Notes & troubleshooting

- **Timing:** GitHub cron is best-effort; checks can occasionally be a few
  minutes late during peak load. This is normal.
- **Silence after ~2 months:** if a repo sees no activity for 60 days, GitHub
  disables scheduled workflows. If alerts stop arriving for no reason, open
  the Actions tab and re-enable the workflow (any commit re-enables it too).
- **Reset alerts / re-announce:** delete `state/resales.json` on GitHub (or
  empty its `seen_ids` list) and the next check will announce all current
  listings again.
- **Failed runs:** open the failed run's log.
  - `Telegram API error 401` → wrong bot token in the secrets.
  - `Telegram API error 400 ... chat not found` → wrong chat ID, or the bot
    was never started (send it a message first, step 2).
  - `could not fetch` / HTTP 403 from the ticket API → the shop may be
    rate-limiting or blocking datacenter IPs. The script already retries 3×;
    if it persists, wait and see if the next runs recover, or run the script
    locally for a while.
- **API used:** `GET https://api.tixforgigs.shop/common/v4.6/events/75574`
  (public, no auth). If the shop changes its API, the script fails loudly
  instead of silently doing nothing.
- **Watch a different event:** set the `EVENT_ID` environment variable in the
  workflow (or edit `check_resales.py`), and update `EVENT_URL`/`API_URL`
  accordingly.
- **Security (public repo):** the watcher executes whatever is on `main`, and
  anyone can open PRs on a public repo. Unmerged PR code never runs (the
  workflow only triggers on schedule/manual runs) — so the one rule that
  matters: **never merge a PR you didn't write yourself.** Review any diff
  before merging, even tiny ones.

## Run locally (optional)

```sh
TELEGRAM_BOT_TOKEN=... TELEGRAM_CHAT_ID=... python3 check_resales.py
# test message only:
TELEGRAM_BOT_TOKEN=... TELEGRAM_CHAT_ID=... python3 check_resales.py --test-telegram
```

Requires Python 3.9+, no third-party packages.