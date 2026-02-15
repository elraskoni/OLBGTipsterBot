import time
import requests
from datetime import datetime
from typing import Dict, Tuple

# Import existing OLBG scraper
import sys
import os
sys.path.append(os.path.join(os.path.dirname(__file__), 'src', 'app', 'backend'))
import olbg_scraper

BACKEND_BASE = "http://localhost:8000"


def fetch_active_tipsters() -> list[dict]:
    resp = requests.get(f"{BACKEND_BASE}/tipsters", timeout=30)
    resp.raise_for_status()
    tipsters = resp.json()
    return [t for t in tipsters if t.get("is_active") and t.get("url")]


def load_existing_tips_index() -> set[Tuple[int, str, str]]:
    # Build a quick index of existing tips to avoid duplicates: (tipster_id, bet_title, entry_type)
    existing: set[Tuple[int, str, str]] = set()
    page = 0
    page_size = 200
    while True:
        resp = requests.get(f"{BACKEND_BASE}/bet-log?type=tip&skip={page*page_size}&limit={page_size}", timeout=60)
        resp.raise_for_status()
        items = resp.json()
        if not items:
            break
        for it in items:
            existing.add((it["tipster_id"], it["bet_title"], it.get("entry_type", "tip")))
        if len(items) < page_size:
            break
        page += 1
    return existing


def tip_to_betlog_payload(tip: dict, tipster: dict) -> Dict:
    # Construct a BetLog create payload marking as a tip
    date_str = tip.get('Date', '')
    location = tip.get('Location', 'Unknown')
    time_str = tip.get('Time', '')
    rider = tip.get('Rider', 'Unknown')
    
    # Format date for display (convert from 2025-10-02 to 2nd Oct 2025)
    try:
        date_obj = datetime.strptime(date_str, "%Y-%m-%d")
        formatted_date = date_obj.strftime("%d %b %Y")
    except:
        formatted_date = date_str
    
    bet_title = f"{rider} - {location} ({formatted_date} {time_str})".strip()
    # Parse odds safely
    try:
        bet_odds = float(tip.get("Decimal Odds") or 0)
    except Exception:
        bet_odds = 0.0

    # Use race datetime as placed time when available
    date_str = tip.get("Date")
    time_str = tip.get("Time")
    try:
        # Parse date and time separately, then combine
        date_obj = datetime.strptime(date_str, "%Y-%m-%d")
        time_obj = datetime.strptime(time_str, "%H:%M").time()
        placed_dt = datetime.combine(date_obj.date(), time_obj)
    except Exception:
        placed_dt = datetime.utcnow()

    # Extract bet type from scraped data
    bet_type = tip.get('Bet Type', 'WIN')  # Default to WIN if not found
    if bet_type == 'EW':
        market_type = 'EACH_WAY'
    else:
        market_type = 'WIN'
    
    return {
        "tipster_id": tipster["id"],
        "bet_title": bet_title,
        "total_bet": 0.0,
        "bet_odds": bet_odds,
        "total_returned": 0.0,
        "bet_success": False,
        "time_bet_placed": placed_dt.isoformat(),
        "event_name": f"{tip.get('Location', '')} {tip.get('Time', '')}".strip(),
        "market_type": market_type,
        "status": "pending",
        "entry_type": "tip",
    }


def upsert_tips(tips_df, tipsters: list[dict]):
    existing_index = load_existing_tips_index()

    # Build URL to tipster_id map
    url_to_tipster = {t["url"]: t for t in tipsters}

    # Iterate rows and post new tips
    for tip in tips_df.to_dict(orient="records"):
        tipster_url = tip.get("Tipster URL")
        tipster = url_to_tipster.get(tipster_url)
        if not tipster:
            continue

        payload = tip_to_betlog_payload(tip, tipster)
        key = (payload["tipster_id"], payload["bet_title"], "tip")
        if key in existing_index:
            continue

        resp = requests.post(f"{BACKEND_BASE}/bet-log", json=payload, timeout=30)
        if resp.ok:
            existing_index.add(key)
        else:
            print(f"Failed to create tip: {resp.status_code} {resp.text}")


def run_once():
    tipsters = fetch_active_tipsters()
    if not tipsters:
        print("No active tipsters with URLs found.")
        return
    tipster_urls = [t["url"] for t in tipsters if t.get("url")]
    df = olbg_scraper.scrape_all_tipsters(tipster_urls)
    if df is not None and not df.empty:
        upsert_tips(df, tipsters)


def main():
    print("Starting OLBG scraper service (every 5 minutes)...")
    while True:
        try:
            run_once()
        except Exception as e:
            print(f"Scraper iteration failed: {e}")
        time.sleep(300)  # 5 minutes


if __name__ == "__main__":
    main()


