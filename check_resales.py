#!/usr/bin/env python3
"""Watch a tixforgigs.shop event for new resale tickets and alert via Telegram.

Polls the shop's public JSON API, compares the resale listings against the
listing IDs stored in state/resales.json, and sends one Telegram message
whenever new ON_SALE resale tickets appear.

Designed to run from a GitHub Actions cron job (every 5 minutes). The
workflow commits state/resales.json back to the repo, so each listing is
only announced once.

Usage:
    python3 check_resales.py                 # normal check (used by Actions)
    python3 check_resales.py --test-telegram # send a test message and exit

Environment:
    TELEGRAM_BOT_TOKEN   bot token from @BotFather (required to send alerts)
    TELEGRAM_CHAT_ID     target chat id (required to send alerts)
    EVENT_ID             event id to watch (default: 75574)
"""

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

EVENT_ID = os.environ.get("EVENT_ID", "75574")
EVENT_URL = f"https://tixforgigs.shop/de/events/{EVENT_ID}"
API_URL = f"https://api.tixforgigs.shop/common/v4.6/events/{EVENT_ID}"
STATE_FILE = Path(__file__).resolve().parent / "state" / "resales.json"

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)
FETCH_RETRIES = 3
FETCH_TIMEOUT = 20  # seconds
MAX_LISTED_PER_MESSAGE = 20  # avoid hitting Telegram's 4096-char message limit
MAX_SEEN_IDS = 5000


def log(message: str) -> None:
    print(message, flush=True)


def http_get_json(url: str) -> dict:
    """GET a URL and parse the JSON body, with a few retries."""
    last_error = None
    for attempt in range(1, FETCH_RETRIES + 1):
        try:
            request = urllib.request.Request(
                url,
                headers={"Accept": "application/json", "User-Agent": USER_AGENT},
            )
            with urllib.request.urlopen(request, timeout=FETCH_TIMEOUT) as response:
                return json.load(response)
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as err:
            last_error = err
            if attempt < FETCH_RETRIES:
                wait = 5 * attempt
                log(f"fetch attempt {attempt}/{FETCH_RETRIES} failed: {err!r}; retrying in {wait}s")
                time.sleep(wait)
    raise SystemExit(f"could not fetch {url}: {last_error}")


def extract_resales(event: dict) -> list[dict]:
    """Flatten resaleGroups into a list of useful resale records."""
    records = []
    for group in event.get("resaleGroups") or []:
        for resale in group.get("resales") or []:
            records.append(
                {
                    "id": resale.get("id"),
                    "state": resale.get("state"),
                    "type": resale.get("type"),
                    "title": group.get("title"),
                    "price": (resale.get("priceInfo") or {}).get("totalPrice"),
                }
            )
    return records


def format_price(money) -> str:
    """Format a TixforGigs Money object (value in cents) for humans."""
    if not isinstance(money, dict) or money.get("value") is None:
        return "price unknown"
    total_cents = round(money["value"])
    euros, cents = divmod(abs(total_cents), 100)
    sign = "-" if total_cents < 0 else ""
    amount = f"{sign}{euros:,}".replace(",", ".") + f",{cents:02d}"
    currency = money.get("currency", "")
    return f"{amount} {currency}".strip()


def load_state() -> dict:
    if STATE_FILE.exists():
        try:
            state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            if isinstance(state, dict):
                return state
            log("state file has unexpected structure, starting fresh")
        except (json.JSONDecodeError, OSError) as err:
            log(f"state file unreadable ({err!r}), starting fresh")
    return {"seen_ids": []}


def save_state(state: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def send_telegram(text: str) -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        raise SystemExit(
            "TELEGRAM_BOT_TOKEN and/or TELEGRAM_CHAT_ID are not set. "
            "See README.md, section 'Add secrets'."
        )
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = urllib.parse.urlencode(
        {"chat_id": chat_id, "text": text, "disable_web_page_preview": "true"}
    ).encode()
    try:
        with urllib.request.urlopen(
            urllib.request.Request(url, data=payload), timeout=FETCH_TIMEOUT
        ) as response:
            result = json.load(response)
    except urllib.error.HTTPError as err:
        body = err.read().decode("utf-8", "replace")
        raise SystemExit(f"Telegram API error {err.code}: {body[:300]}") from err
    except (urllib.error.URLError, TimeoutError, OSError) as err:
        raise SystemExit(f"could not reach Telegram: {err!r}") from err
    if not result.get("ok"):
        raise SystemExit(f"Telegram API error: {result}")


def build_message(event: dict, new_resales: list[dict]) -> str:
    title = event.get("title") or f"Event {EVENT_ID}"
    lines = [f"\U0001f39f {len(new_resales)} new resale ticket(s) \u2014 {title}", ""]
    for resale in new_resales[:MAX_LISTED_PER_MESSAGE]:
        line = f"\u2022 {resale['title'] or 'Ticket'} \u2014 {format_price(resale['price'])}"
        if resale.get("type"):
            line += f" ({resale['type'].lower()})"
        lines.append(line)
    if len(new_resales) > MAX_LISTED_PER_MESSAGE:
        lines.append(f"\u2026 and {len(new_resales) - MAX_LISTED_PER_MESSAGE} more")
    lines.append("")
    lines.append(EVENT_URL)
    return "\n".join(lines)


def main() -> None:
    if "--test-telegram" in sys.argv:
        send_telegram("Test from resale watch \U0001f39f setup works, you will be alerted about new resale tickets.")
        log("test message sent")
        return

    event = http_get_json(API_URL)
    if not isinstance(event.get("id"), int):
        raise SystemExit(f"unexpected API response (no event id): {str(event)[:300]}")

    resales = extract_resales(event)
    on_sale = [r for r in resales if str(r.get("state", "")).upper() == "ON_SALE"]

    state = load_state()
    seen = set(state.get("seen_ids") or [])
    new_resales = [r for r in on_sale if r["id"] is not None and r["id"] not in seen]

    if not new_resales:
        log(
            f"no new resale tickets "
            f"({len(on_sale)} on sale, {len(seen)} previously seen, "
            f"dbVersion={event.get('dbVersion')})"
        )
        return

    send_telegram(build_message(event, new_resales))

    seen.update(r["id"] for r in new_resales)
    state["seen_ids"] = sorted(seen)[-MAX_SEEN_IDS:]
    save_state(state)
    log(f"notified about {len(new_resales)} new resale ticket(s)")


if __name__ == "__main__":
    main()