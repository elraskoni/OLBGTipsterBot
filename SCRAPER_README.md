# OLBG Scraper Service

This document explains how the OLBG scraper service works in the TipsterBot application.

## Overview

The scraper service automatically fetches horse racing tips from OLBG tipster pages every 5 minutes and stores them in the database as "tips" (distinct from actual bets).

## Files

- `src/app/backend/olbg_scraper.py` - Core scraping functionality
- `start_scraper.py` - Background service that runs every 5 minutes
- `test_scraper.py` - Test script to verify scraper works

## How It Works

1. **Scraping**: Uses Selenium with headless Chrome to load OLBG tipster pages
2. **Data Extraction**: Parses rider name, race location, date/time, and odds
3. **Deduplication**: Prevents duplicate tips by checking existing database entries
4. **Storage**: Stores tips in `bet_log` table with `entry_type='tip'`

## Key Features

- **Expired Tip Filtering**: Automatically skips tips for races that have already started
- **Duplicate Prevention**: Checks existing database entries to avoid duplicates
- **Error Handling**: Continues running even if individual tipsters fail
- **Database Integration**: Directly stores tips in the application database

## Running the Service

### Prerequisites

1. Backend server must be running (`python start_backend.py`)
2. Chrome browser installed
3. Required Python packages installed

### Start the Scraper Service

```bash
python start_scraper.py
```

The service will:
- Fetch active tipsters from the backend API
- Scrape tips from their OLBG pages
- Store new tips in the database
- Repeat every 5 minutes

### Test the Scraper

```bash
python test_scraper.py
```

This will test the scraper with a single tipster URL to verify it's working.

## Database Schema

Tips are stored in the `bet_log` table with:
- `entry_type = 'tip'` (to distinguish from actual bets)
- `total_bet = 0.0` (no money staked on tips)
- `status = 'pending'` (tips are always pending)
- `bet_title` = "Rider - Location Time"
- `event_name` = "Location Time"
- `market_type` = "Tip"

## Frontend Integration

The Bet Log page now includes a filter dropdown:
- **All**: Shows both tips and bets
- **Bets**: Shows only actual bets (entry_type='bet')
- **Tips**: Shows only scraped tips (entry_type='tip')

## Configuration

- **Scraping Interval**: 5 minutes (configurable in `start_scraper.py`)
- **Backend URL**: `http://172.17.80.1:8000` (configurable in `start_scraper.py`)
- **Chrome Options**: Headless mode with no-sandbox for server environments

## Troubleshooting

1. **Chrome not found**: Install Chrome browser
2. **Connection errors**: Ensure backend server is running
3. **No tips found**: Check if tipster URLs are valid and active
4. **Duplicate tips**: The service automatically prevents duplicates

## Future Enhancements

The following functions are kept in the code but not used (marked as UNUSED):
- `simulate_uncompleted_bets()` - For future betting simulation
- `scrape_race_winner()` - For future result checking
- `evaluate_completed_bets()` - For future bet evaluation
- `update_pnl()` - For future PnL calculations

These can be implemented later when the betting logic is added.
