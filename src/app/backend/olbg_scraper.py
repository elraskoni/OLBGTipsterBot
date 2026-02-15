# -*- coding: utf-8 -*-
"""
OLBG Scraper for TipsterBot
Scrapes horse racing tips from OLBG tipster pages and stores them in the database.
"""

import time
import tempfile
import os
import re
from datetime import datetime, timedelta
from typing import List, Dict, Any

import pandas as pd
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from parsel import Selector

# Import database models
from db import db_manager
from sqlalchemy import and_


def get_tipster_data(driver, url: str) -> List[Dict[str, Any]]:
    """
    Scrape tips from a single tipster URL.
    
    Args:
        driver: Selenium WebDriver instance
        url: OLBG tipster URL
        
    Returns:
        List of tip dictionaries with rider, location, date, time, and odds
    """
    print(f"Scraping tips from: {url}")
    driver.get(url)
    time.sleep(5)  # Allow page to load
    
    # Check if page requires login by looking for specific login-related content
    page_source = driver.page_source.lower()
    
    # Look for specific login barriers, not just the presence of login keywords
    login_indicators = [
        'please log in to view tips',
        'members only content',
        'login required to view',
        'sign in to see tips',
        'register to view tips'
    ]
    
    has_login_barrier = any(indicator in page_source for indicator in login_indicators)
    
    # Also check if there are no tip tables at all
    selector = Selector(text=driver.page_source)
    tips_tables = selector.css('div.tipster-tips-table')
    
    if has_login_barrier or len(tips_tables) == 0:
        print(f"OLBG requires login for {url} or no tips found, skipping...")
        return []
    
    tip_data = []
    print(f"Found {len(tips_tables)} tip tables")

    for table in tips_tables:
        # Get date from header
        date_header = table.css('div.ttt-head').get()
        date_text = ""
        if date_header:
            # Extract date from HTML like "2nd October 2025"
            import re
            date_match = re.search(r'(\d+(?:st|nd|rd|th)?\s+\w+\s+\d{4})', date_header)
            if date_match:
                date_text = date_match.group(1)
                # Convert to proper date format
                try:
                    # Handle ordinal numbers (3rd -> 3, 4th -> 4)
                    clean_date = re.sub(r'(\d+)(st|nd|rd|th)', r'\1', date_text)
                    date_obj = datetime.strptime(clean_date, "%d %B %Y")
                    date_text = date_obj.strftime("%Y-%m-%d")
                except:
                    # If parsing fails, use current date
                    date_text = datetime.now().strftime("%Y-%m-%d")

        # Extract all time/location pairs from subhead
        subhead = table.css('div.ttt-subhead').get()
        race_times_locations = []
        
        if subhead:
            # Extract all text elements from subhead
            subhead_text = table.css('div.ttt-subhead ::text').getall()
            
            # Parse all time/location pairs
            # The structure is: ['12:08', ' 12:08 Saint Cloud', '12:43', ' 12:43 Saint Cloud', ...]
            i = 0
            while i < len(subhead_text):
                time_part = subhead_text[i].strip()
                if re.match(r'\d{1,2}:\d{2}$', time_part):
                    # Look for the corresponding location in the next element
                    if i + 1 < len(subhead_text):
                        location_part = subhead_text[i + 1].strip()
                        # Extract location from pattern like " 12:08 Saint Cloud"
                        location_match = re.search(r'\d{1,2}:\d{2}\s+(.+)', location_part)
                        if location_match:
                            location = location_match.group(1).strip()
                            race_times_locations.append((time_part, location))
                i += 1
        
        # Default values (fallback)
        default_time = "12:00"
        default_location = "Unknown"
        if race_times_locations:
            default_time = race_times_locations[0][0]
            default_location = race_times_locations[0][1]

        # Find all tips in this table
        tip_rows = table.css('div.ttt-row')
        print(f"Found {len(tip_rows)} tips in this table")

        for tip_index, row in enumerate(tip_rows):
            # Get horse name
            horse_name_elem = row.css('p.selection-name')
            horse_name = horse_name_elem.css('::text').get()
            

            # Get odds
            odds_elem = row.css('p.odds')
            odds = odds_elem.css('::text').get()

            # Assign time and location based on tip order
            if tip_index < len(race_times_locations):
                row_time, row_location = race_times_locations[tip_index]
            else:
                row_time = default_time
                row_location = default_location
            

            # Get stake and bet type information
            # Look for elements that might contain stake and bet type info
            stake_bet_type = ""
            bet_type = "WIN"  # Default to WIN if not found
            
            # Try to find stake and bet type in various possible locations
            # This could be in a separate element or part of the horse name/odds
            stake_elem = row.css('p.stake, .stake, .bet-type, .bet-info')
            if stake_elem:
                stake_text = stake_elem.css('::text').get()
                if stake_text:
                    stake_bet_type = stake_text.strip()
            
            # If not found in dedicated element, try to extract from horse name or other text
            if not stake_bet_type:
                # Look for text patterns like "100 WIN", "200 EW", etc.
                all_text = row.css('::text').getall()
                for text in all_text:
                    text = text.strip()
                    if 'WIN' in text or 'EW' in text:
                        stake_bet_type = text
                        break
            
            # Extract bet type from stake_bet_type
            if stake_bet_type:
                if 'EW' in stake_bet_type.upper():
                    bet_type = "EW"
                elif 'WIN' in stake_bet_type.upper():
                    bet_type = "WIN"
                else:
                    # Try to extract from patterns like "100 EW NAP" or "200 WIN"
                    ew_match = re.search(r'\bEW\b', stake_bet_type.upper())
                    win_match = re.search(r'\bWIN\b', stake_bet_type.upper())
                    if ew_match:
                        bet_type = "EW"
                    elif win_match:
                        bet_type = "WIN"

            if horse_name and odds:
                tip_data.append({
                    'Rider': horse_name.strip(),
                    'Location': row_location,
                    'Date': date_text,
                    'Time': row_time,
                    'Decimal Odds': odds.strip(),
                    'Bet Type': bet_type,
                    'Stake Info': stake_bet_type,
                    'Fractional Odds': 'N/A',
                    'American Odds': 'N/A',
                    'Tipster URL': url,
                })
                print(f"  Found tip: {horse_name} at {odds} ({bet_type}) ({row_location} {row_time})")

    print(f"Total tips found for {url}: {len(tip_data)}")
    return tip_data


def get_mock_tipster_data(url: str) -> List[Dict[str, Any]]:
    """
    Generate mock tip data for testing when OLBG requires login.
    
    Args:
        url: OLBG tipster URL
        
    Returns:
        List of mock tip dictionaries
    """
    import random
    from datetime import timedelta
    
    # Sample data
    horse_names = [
        "Thunder Strike", "Lightning Bolt", "Golden Arrow", "Silver Shadow", "Royal Crown",
        "Storm Chaser", "Fire Storm", "Ice Princess", "Diamond Dust", "Crystal Clear"
    ]
    
    locations = [
        "Newmarket", "Ascot", "Cheltenham", "Aintree", "Epsom",
        "York", "Doncaster", "Goodwood", "Sandown", "Kempton"
    ]
    
    tip_data = []
    
    # Generate 3 mock tips
    for i in range(3):
        horse_name = random.choice(horse_names)
        location = random.choice(locations)
        decimal_odds = round(random.uniform(2.0, 8.0), 2)
        
        # Generate random time
        hour = random.randint(9, 18)
        minute = random.choice([0, 15, 30, 45])
        time_str = f"{hour:02d}:{minute:02d}"
        
        # Generate date (today or next few days)
        days_ahead = random.randint(0, 3)
        tip_date = (datetime.now() + timedelta(days=days_ahead)).strftime("%Y-%m-%d")
        
        # Randomly assign bet type for mock data
        bet_type = random.choice(['WIN', 'EW'])
        
        tip_data.append({
            'Rider': horse_name,
            'Location': location,
            'Date': tip_date,
            'Time': time_str,
            'Decimal Odds': str(decimal_odds),
            'Bet Type': bet_type,
            'Stake Info': f"{random.choice([50, 100, 200])} {bet_type}",
            'Fractional Odds': 'N/A',
            'American Odds': 'N/A',
            'Tipster URL': url,
        })
    
    return tip_data


def get_tipster_urls_from_database() -> List[Dict[str, Any]]:
    """
    Get active tipster URLs from the database.
    
    Returns:
        List of dictionaries containing tipster info with 'id', 'name', and 'url'
    """
    try:
        result = db_manager.execute_raw_query(
            'SELECT id, name, url FROM tipsters WHERE is_active = 1 AND url IS NOT NULL'
        )
        print(f"Found {len(result)} active tipsters with URLs in database")
        for tipster in result:
            print(f"  - {tipster['name']}: {tipster['url']}")
        return result
    except Exception as e:
        print(f"Error fetching tipster URLs from database: {e}")
        return []


def scrape_all_tipsters(tipster_urls: List[str]) -> pd.DataFrame:
    """
    Scrape tips from multiple tipster URLs.
    
    Args:
        tipster_urls: List of OLBG tipster URLs
        
    Returns:
        DataFrame containing all scraped tips
    """
    options = Options()
    options.add_argument('--headless')
    options.add_argument('--no-sandbox')
    options.add_argument('--disable-dev-shm-usage')
    options.add_argument('--disable-gpu')
    options.add_argument('--disable-extensions')
    options.add_argument('--disable-logging')
    options.add_argument('--disable-web-security')
    options.add_argument('--allow-running-insecure-content')
    options.add_argument('--disable-features=VizDisplayCompositor')
    # Disable Google APIs to avoid the errors
    options.add_argument('--disable-background-networking')
    options.add_argument('--disable-sync')
    options.add_argument('--disable-translate')
    options.add_argument('--disable-ipc-flooding-protection')
    options.add_argument('--disable-renderer-backgrounding')
    options.add_argument('--disable-backgrounding-occluded-windows')
    options.add_argument('--disable-client-side-phishing-detection')
    options.add_argument('--disable-component-extensions-with-background-pages')
    options.add_argument('--disable-default-apps')
    options.add_argument('--disable-hang-monitor')
    options.add_argument('--disable-prompt-on-repost')
    options.add_argument('--disable-domain-reliability')
    options.add_argument('--disable-features=TranslateUI')
    options.add_argument('--disable-ipc-flooding-protection')
    options.add_argument(f'--user-data-dir={tempfile.mkdtemp()}')

    driver = webdriver.Chrome(options=options)
    all_tips = []

    try:
        for url in tipster_urls:
            print(f"Scraping: {url}")
            tips = get_tipster_data(driver, url)
            all_tips.extend(tips)
            print(f"   Found {len(tips)} tips")
    finally:
        driver.quit()

    return pd.DataFrame(all_tips)


def store_scraped_tips_in_database(tips_df: pd.DataFrame) -> int:
    """
    Store scraped tips in the database as BetLog entries with event times.
    
    Args:
        tips_df: DataFrame containing scraped tips
        
    Returns:
        Number of tips stored in database
    """
    from db import db_manager, BetLog, Tipster
    from decimal import Decimal
    
    if tips_df.empty:
        print("No tips to store")
        return 0
    
    stored_count = 0
    
    with db_manager.get_session() as session:
        # Get all tipsters to map URLs to IDs
        tipsters = session.query(Tipster).all()
        tipster_url_map = {tipster.url: tipster.id for tipster in tipsters if tipster.url}
        
        for _, tip in tips_df.iterrows():
            try:
                # Find tipster by URL
                tipster_id = None
                for tipster_url, tid in tipster_url_map.items():
                    if tipster_url in tip['Tipster URL']:
                        tipster_id = tid
                        break
                
                if not tipster_id:
                    print(f"Warning: No tipster found for URL {tip['Tipster URL']}")
                    continue
                
                # Parse date and time to create event_time with proper timezone handling
                event_time = None
                try:
                    date_str = tip['Date']
                    time_str = tip['Time']
                    event_datetime = datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %H:%M")
                    
                    # Determine timezone based on location
                    import pytz
                    location = tip['Location'].lower()
                    if 'saint cloud' in location or 'saint-cloud' in location:
                        # French timezone
                        local_tz = pytz.timezone('Europe/Paris')
                    elif any(uk_track in location for uk_track in ['ascot', 'newmarket', 'cheltenham', 'aintree', 'epsom', 'york', 'doncaster', 'goodwood', 'haydock', 'kempton', 'lingfield', 'southwell', 'wolverhampton', 'leicester', 'nottingham', 'redcar', 'ripon', 'carlisle', 'beverley', 'catterick', 'pontefract', 'thirsk', 'newcastle', 'windsor', 'sandown', 'newbury', 'brighton', 'bath', 'chepstow', 'fakenham', 'fontwell', 'hereford', 'huntingdon', 'ludlow', 'market rasen', 'newton abbot', 'perth', 'plumpton', 'sedgefield', 'stratford', 'taunton', 'towcester', 'uttoxeter', 'warwick', 'wetherby', 'wincanton', 'worcester']):
                        # UK timezone
                        local_tz = pytz.timezone('Europe/London')
                    elif any(ie_track in location for ie_track in ['leopardstown', 'curragh', 'fairyhouse', 'punchestown', 'tipperary', 'cork', 'limerick', 'galway', 'killarney', 'listowel', 'tramore', 'naas', 'gowran park', 'dublin']):
                        # Irish timezone
                        local_tz = pytz.timezone('Europe/Dublin')
                    else:
                        # Default to UK timezone
                        local_tz = pytz.timezone('Europe/London')
                    
                    # Localize the datetime to the appropriate timezone
                    local_time = local_tz.localize(event_datetime)
                    # Convert to UTC for storage
                    event_time = local_time.astimezone(pytz.UTC)
                    
                except Exception as e:
                    print(f"Warning: Could not parse event time for {tip['Rider']}: {e}")
                
                # Create bet title
                bet_title = f"{tip['Rider']} - {tip['Location']} ({tip['Date']} {tip['Time']})"
                
                # Parse odds
                try:
                    odds = float(tip['Decimal Odds'])
                except (ValueError, TypeError):
                    print(f"Warning: Invalid odds for {tip['Rider']}: {tip['Decimal Odds']}")
                    continue
                
                # Map bet type
                bet_type = tip.get('Bet Type', 'WIN')
                market_type = 'EACH_WAY' if bet_type.upper() == 'EW' else 'WIN'
                
                # Check if this tip already exists to prevent duplicates
                existing_tip = session.query(BetLog).filter(
                    and_(
                        BetLog.tipster_id == tipster_id,
                        BetLog.bet_title == bet_title,
                        BetLog.entry_type == 'tip'
                    )
                ).first()
                
                if existing_tip:
                    print(f"Tip already exists, skipping: {bet_title}")
                    continue
                
                # Create BetLog entry
                bet_log = BetLog(
                    tipster_id=tipster_id,
                    bet_title=bet_title,
                    total_bet=Decimal('0.0'),  # Tips have no stake initially
                    bet_odds=Decimal(str(odds)),
                    total_returned=Decimal('0.0'),
                    bet_success=False,
                    time_bet_placed=datetime.utcnow(),  # When the tip was scraped
                    event_name=f"{tip['Location']} {tip['Time']}",
                    event_time=event_time,  # When the race is happening
                    market_type=market_type,
                    status='pending',
                    entry_type='tip'  # This is a tip, not a bet
                )
                
                session.add(bet_log)
                stored_count += 1
                print(f"Stored tip: {bet_title} (Event: {event_time})")
                
            except Exception as e:
                print(f"Error storing tip {tip.get('Rider', 'Unknown')}: {e}")
                continue
        
        session.commit()
        print(f"Successfully stored {stored_count} tips in database")
    
    return stored_count


# ============================================================================
# UNUSED FUNCTIONS - KEPT FOR FUTURE IMPLEMENTATION
# ============================================================================

def simulate_uncompleted_bets(tip_filename="tip_log.csv", bet_filename="bet_log.csv"):
    """
    UNUSED: Simulate betting on uncompleted tips.
    This function is kept for future implementation but not used in current workflow.
    """
    try:
        tip_df = pd.read_csv(tip_filename)
    except (FileNotFoundError, pd.errors.EmptyDataError):
        print("❌ Tip log not found or empty.")
        return

    if "Bet_Completed" not in tip_df.columns:
        tip_df["Bet_Completed"] = False

    tips_to_bet = tip_df[
        (tip_df["Bet_Completed"].isnull()) | (tip_df["Bet_Completed"] == False)
    ]

    if tips_to_bet.empty:
        print("✅ No new tips to bet on.")
        return

    bet_records = []
    for _, row in tips_to_bet.iterrows():
        try:
            odds = float(row["Decimal Odds"])
        except (ValueError, TypeError):
            odds = 0.0

        potential_return = odds * 100

        bet = {
            "Rider": row["Rider"],
            "Location": row["Location"],
            "Date": row["Date"],
            "Time": row["Time"],
            "Decimal Odds": row["Decimal Odds"],
            "Stake": 100,
            "Potential Return": potential_return,
            "Total_Return": 0,
            "Bet_Completed": False,
            "Timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
        bet_records.append(bet)

        tip_df.loc[
            (tip_df["Rider"] == row["Rider"]) &
            (tip_df["Location"] == row["Location"]) &
            (tip_df["Date"] == row["Date"]) &
            (tip_df["Time"] == row["Time"]),
            "Bet_Completed"
        ] = True

    tip_df.to_csv(tip_filename, index=False)
    print(f"✅ Updated {tip_filename} with {len(bet_records)} completed bets.")

    bet_df = pd.DataFrame(bet_records)

    if os.path.exists(bet_filename):
        try:
            existing_bets = pd.read_csv(bet_filename)
        except pd.errors.EmptyDataError:
            existing_bets = pd.DataFrame()
        bet_df = pd.concat([existing_bets, bet_df], ignore_index=True)

    bet_df.to_csv(bet_filename, index=False)
    print(f"💸 Logged {len(bet_records)} new fake bets to {bet_filename}.")


def build_race_url(location, date, time):
    """
    UNUSED: Build race URL for result checking.
    This function is kept for future implementation but not used in current workflow.
    """
    formatted_date = datetime.strptime(date, "%Y-%m-%d").strftime("%d-%B-%Y")
    cleaned_location = location.strip().replace(" ", "-")
    cleaned_time = time.replace(":", "")
    return f"https://www.attheraces.com/racecard/{cleaned_location}/{formatted_date}/{cleaned_time}"


def scrape_race_winner(url):
    """
    UNUSED: Scrape race winner from At The Races.
    This function is kept for future implementation but not used in current workflow.
    """
    import requests
    from parsel import Selector

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        ),
        "Referer": "https://www.attheraces.com/",
    }

    try:
        response = requests.get(url, headers=headers, timeout=10)
        if response.status_code != 200:
            print(f"❌ Failed to fetch page: {url}")
            return None

        selector = Selector(text=response.text)
        result_section = selector.css("div#tab-full-result")

        if not result_section:
            print(f"❌ No result section at: {url}")
            return None

        entries = result_section[0].css("div.card-entry")
        if not entries:
            print(f"❌ No runner entries found at: {url}")
            return None

        # Pull winner name from first entry
        winner = entries[0].css("a.horse__link::text").get()
        if winner:
            print(f"🏇 Winner found: {winner.strip()}")
            return winner.strip()
        else:
            print(f"⚠️ Winner tag found but no text at: {url}")
            return None

    except Exception as e:
        print(f"❌ Error scraping race winner: {e}")
        return None


def evaluate_completed_bets(bet_filename="bet_log.csv"):
    """
    UNUSED: Evaluate completed bets against race results.
    This function is kept for future implementation but not used in current workflow.
    """
    try:
        bet_df = pd.read_csv(bet_filename)
    except (FileNotFoundError, pd.errors.EmptyDataError):
        print("❌ No bets found to evaluate.")
        return

    uncompleted_bets = bet_df[bet_df["Bet_Completed"] == False]
    now = datetime.now()

    for idx, bet in uncompleted_bets.iterrows():
        location = str(bet["Location"])
        date_str = str(bet["Date"])
        time_str = str(bet["Time"])

        try:
            race_datetime = datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %H:%M")
        except ValueError:
            try:
                race_datetime = datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %H%M")
            except ValueError:
                print(f"⚠️ Invalid date/time format for bet: {bet}")
                continue

        if now < race_datetime + timedelta(minutes=30):
            print(f"⏳ Skipping {location} {time_str} — race not finished yet.")
            continue

        url = build_race_url(location, date_str, time_str)
        print(f"📡 Race URL for evaluation: {url}")

        winner_name = scrape_race_winner(url)
        if winner_name:
            if winner_name.strip().lower() == str(bet["Rider"]).strip().lower():
                bet_df.at[idx, "Total_Return"] = bet_df.at[idx, "Potential Return"]
                print(f"✅ WIN! {winner_name} matched {bet['Rider']}")
            else:
                bet_df.at[idx, "Total_Return"] = 0
                print(f"❌ LOSS. Winner: {winner_name}, Your Pick: {bet['Rider']}")
            bet_df.at[idx, "Bet_Completed"] = True
        else:
            print("⚠️ Could not find winner. Skipping bet.")
            continue

    bet_df.to_csv(bet_filename, index=False)
    print("✅ Bet results checked via direct race URLs.")


def update_pnl(bet_filename="bet_log.csv", pnl_filename="PNL.csv"):
    """
    UNUSED: Update PnL calculations.
    This function is kept for future implementation but not used in current workflow.
    """
    try:
        bet_df = pd.read_csv(bet_filename)
    except (FileNotFoundError, pd.errors.EmptyDataError):
        print("❌ No bets found to calculate PNL.")
        return

    if bet_df.empty or "Bet_Completed" not in bet_df.columns:
        print("⚠️ Bet log is empty or missing Bet_Completed column.")
        return

    completed_bets = bet_df[bet_df["Bet_Completed"] == True]

    if completed_bets.empty:
        pnl_df = pd.DataFrame([{
            "Total Risked": 0,
            "Total Return": 0,
            "PNL": 0,
            "ROI": 0.00
        }])
        print("ℹ️ No completed bets yet. PNL set to 0.")
    else:
        total_risked = completed_bets["Stake"].sum()
        total_return = completed_bets["Total_Return"].sum()
        pnl = total_return - total_risked
        roi = (pnl / total_risked) * 100 if total_risked != 0 else 0

        pnl_df = pd.DataFrame([{
            "Total Risked": total_risked,
            "Total Return": total_return,
            "PNL": pnl,
            "ROI": round(roi, 2)
        }])
        print(f"📈 PNL updated using {len(completed_bets)} completed bets.")

    pnl_df.to_csv(pnl_filename, index=False)


if __name__ == "__main__":
    # Get tipster URLs from database
    tipsters = get_tipster_urls_from_database()
    if not tipsters:
        print("No active tipsters found in database")
        exit(1)
    
    # Extract URLs from tipster data
    tipster_urls = [tipster['url'] for tipster in tipsters]
    
    print(f"Scraping {len(tipster_urls)} tipster URLs from database...")
    df = scrape_all_tipsters(tipster_urls)
    print(f"Scraped {len(df)} tips total")
    
    if not df.empty:
        print("Sample of scraped tips:")
        print(df.head())
        
        # Store tips in database with event times
        print("\nStoring tips in database...")
        stored_count = store_scraped_tips_in_database(df)
        print(f"Successfully stored {stored_count} tips in database")
    else:
        print("No tips found from any tipster")