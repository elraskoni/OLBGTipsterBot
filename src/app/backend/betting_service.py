"""
Betting service for TipsterBot.
Handles automatic bet finding and odds checking every 15 minutes.
"""

import asyncio
import logging
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_, func
import pytz

try:
    from .db import db_manager, BetLog, BetFinderEntry, Tipster, Settings
    from .betfair import BetfairAPI, create_betfair_client, get_odds_and_liquidity_for_tips
except ImportError:
    # When running directly, use absolute imports
    from db import db_manager, BetLog, BetFinderEntry, Tipster, Settings
    from betfair import BetfairAPI, create_betfair_client, get_odds_and_liquidity_for_tips

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class BettingService:
    """
    Service for managing automated bet finding and odds checking.
    """
    
    def __init__(self):
        self.betfair_client: Optional[BetfairAPI] = None
        self.is_running = False
        self.check_interval = 5 * 60  # 5 minutes in seconds
        
        # Country mapping for racecourses
        self.country_mapping = {
            'ascot': 'GB',
            'newmarket': 'GB', 
            'cheltenham': 'GB',
            'aintree': 'GB',
            'epsom': 'GB',
            'york': 'GB',
            'doncaster': 'GB',
            'goodwood': 'GB',
            'haydock': 'GB',
            'kempton': 'GB',
            'lingfield': 'GB',
            'southwell': 'GB',
            'wolverhampton': 'GB',
            'leicester': 'GB',
            'nottingham': 'GB',
            'redcar': 'GB',
            'ripon': 'GB',
            'carlisle': 'GB',
            'beverley': 'GB',
            'catterick': 'GB',
            'pontefract': 'GB',
            'thirsk': 'GB',
            'newcastle': 'GB',
            'windsor': 'GB',
            'sandown': 'GB',
            'newbury': 'GB',
            'brighton': 'GB',
            'bath': 'GB',
            'chepstow': 'GB',
            'fakenham': 'GB',
            'fontwell': 'GB',
            'hereford': 'GB',
            'huntingdon': 'GB',
            'ludlow': 'GB',
            'market rasen': 'GB',
            'newton abbot': 'GB',
            'perth': 'GB',
            'plumpton': 'GB',
            'sedgefield': 'GB',
            'stratford': 'GB',
            'taunton': 'GB',
            'towcester': 'GB',
            'uttoxeter': 'GB',
            'warwick': 'GB',
            'wetherby': 'GB',
            'wincanton': 'GB',
            'worcester': 'GB',
            'saint cloud': 'FR',
            'saint-cloud': 'FR',
            'longchamp': 'FR',
            'chantilly': 'FR',
            'deauville': 'FR',
            'auteuil': 'FR',
            'compiegne': 'FR',
            'vincennes': 'FR',
            'leopardstown': 'IE',
            'curragh': 'IE',
            'fairyhouse': 'IE',
            'punchestown': 'IE',
            'tipperary': 'IE',
            'cork': 'IE',
            'limerick': 'IE',
            'galway': 'IE',
            'killarney': 'IE',
            'listowel': 'IE',
            'tramore': 'IE',
            'naas': 'IE',
            'gowran park': 'IE',
            'dublin': 'IE'
        }
        
        # Timezone mapping for countries
        self.timezone_mapping = {
            'GB': 'Europe/London',
            'FR': 'Europe/Paris', 
            'IE': 'Europe/Dublin'
        }
    
    def _detect_country_from_tip(self, tip: BetLog) -> Optional[str]:
        """Detect country from tip title or event name."""
        tip_title = (tip.bet_title or "").lower()
        tip_event = (tip.event_name or "").lower()
        
        # Check for racecourse names in tip title and event name
        for racecourse, country in self.country_mapping.items():
            if racecourse in tip_title or racecourse in tip_event:
                return country
        
        return None
    
    def _adjust_time_for_timezone(self, tip: BetLog) -> Optional[datetime]:
        """Adjust tip time to UTC based on detected country."""
        if not tip.time_bet_placed:
            return None
            
        country = self._detect_country_from_tip(tip)
        if not country or country not in self.timezone_mapping:
            # Default to UK timezone if no country detected
            country = 'GB'
        
        try:
            # Get the timezone for the country
            tz_name = self.timezone_mapping[country]
            local_tz = pytz.timezone(tz_name)
            
            # Convert tip time to the local timezone, then to UTC
            if tip.time_bet_placed.tzinfo is None:
                # If tip time is naive, assume it's in local timezone
                local_time = local_tz.localize(tip.time_bet_placed)
            else:
                # If tip time already has timezone info, convert to local timezone
                local_time = tip.time_bet_placed.astimezone(local_tz)
            
            # Convert to UTC
            utc_time = local_time.astimezone(pytz.UTC)
            return utc_time
            
        except Exception as e:
            logger.error(f"Error adjusting time for timezone: {e}")
            return tip.time_bet_placed
    
    def _extract_race_time_from_tip(self, tip: BetLog) -> Optional[datetime]:
        """Extract race time from tip bet_title and convert to correct timezone."""
        if not tip.bet_title:
            return None
            
        # Extract time from bet title pattern like "Romeo At - Saint Cloud (03 Oct 2025 12:08)"
        import re
        time_match = re.search(r'\((\d{1,2}\s+\w+\s+\d{4}\s+\d{1,2}:\d{2})\)', tip.bet_title)
        if not time_match:
            return None
            
        time_str = time_match.group(1)  # "03 Oct 2025 12:08"
        
        try:
            # Parse the datetime
            race_datetime = datetime.strptime(time_str, "%d %b %Y %H:%M")
            
            # Detect country from tip to get correct timezone
            country = self._detect_country_from_tip(tip)
            if not country or country not in self.timezone_mapping:
                country = 'GB'  # Default to UK
            
            # Convert to the correct timezone
            tz_name = self.timezone_mapping[country]
            local_tz = pytz.timezone(tz_name)
            local_time = local_tz.localize(race_datetime)
            
            # Convert to UTC for storage
            utc_time = local_time.astimezone(pytz.UTC)
            
            logger.info(f"Race time conversion for '{tip.bet_title}': {time_str} ({country}) -> {utc_time} UTC")
            return utc_time
            
        except Exception as e:
            logger.error(f"Error parsing race time from tip '{tip.bet_title}': {e}")
            return None
        
    async def initialize(self):
        """Initialize the betting service with Betfair credentials."""
        try:
            # Get Betfair credentials from settings
            with db_manager.get_session() as session:
                settings = self._get_betfair_settings(session)
                
            if not settings:
                logger.error("Betfair credentials not found in settings")
                return False
                
            # Create Betfair client
            self.betfair_client = create_betfair_client(settings)
            
            if not self.betfair_client:
                logger.error("Failed to create Betfair client")
                return False
                
            logger.info("Betting service initialized successfully")
            return True
            
        except Exception as e:
            logger.error(f"Failed to initialize betting service: {e}")
            return False
    
    def _get_betfair_settings(self, session: Session) -> Optional[Dict[str, str]]:
        """Get Betfair settings from database."""
        try:
            settings_keys = [
                'betfair_username',  # preferred
                'betfair_password', 
                'betfair_app_key',  # preferred
                'betfair_cert_file',  # certificate file
                'betfair_key_file',  # key file
                # legacy keys (fallback)
                'betfair_email',
                'betfair_api_key'
            ]
            
            settings = {}
            for key in settings_keys:
                setting = session.query(Settings).filter(Settings.key == key).first()
                if setting:
                    settings[key] = setting.value
                    logger.info(f"Found setting {key}: {'*' * len(setting.value) if 'password' in key else setting.value}")
                else:
                    logger.warning(f"Setting {key} not found in database")

            # Map legacy keys to preferred keys if needed
            if 'betfair_username' not in settings and 'betfair_email' in settings:
                settings['betfair_username'] = settings['betfair_email']
                logger.info("Using legacy 'betfair_email' for 'betfair_username'")
            if 'betfair_app_key' not in settings and 'betfair_api_key' in settings:
                settings['betfair_app_key'] = settings['betfair_api_key']
                logger.info("Using legacy 'betfair_api_key' for 'betfair_app_key'")
                    
            # Check if we have minimum required settings
            required_keys = ['betfair_username', 'betfair_password', 'betfair_app_key']
            missing_keys = [key for key in required_keys if key not in settings]
            
            if missing_keys:
                logger.error(f"Missing required Betfair settings: {missing_keys}")
                return None
                
            logger.info("All required Betfair settings found")
            return settings
            
        except Exception as e:
            logger.error(f"Error getting Betfair settings: {e}")
            return None
    
    async def start(self):
        """Start the betting service."""
        if self.is_running:
            logger.warning("Betting service is already running")
            return
            
        if not await self.initialize():
            logger.error("Failed to initialize betting service")
            return
            
        self.is_running = True
        logger.info("Betting service started")
        
        # Start the main loop
        asyncio.create_task(self._main_loop())
    
    async def stop(self):
        """Stop the betting service."""
        self.is_running = False
        logger.info("Betting service stopped")
    
    async def _main_loop(self):
        """Main service loop that runs every 15 minutes."""
        while self.is_running:
            try:
                # First, update statuses of existing bets
                await self._update_bet_statuses()
                await self._check_pending_bets()
                await asyncio.sleep(self.check_interval)
            except Exception as e:
                logger.error(f"Error in betting service main loop: {e}")
                await asyncio.sleep(60)  # Wait 1 minute before retrying
    
    async def _check_pending_bets(self):
        """Check all pending tips and find matching odds on Betfair."""
        try:
            with db_manager.get_session() as session:
                # Update unmatched -> in_progress if matched on Betfair
                try:
                    open_bets = session.query(BetLog).filter(BetLog.entry_type == 'bet', BetLog.status == 'open').all()
                    for bet in open_bets:
                        try:
                            market_info = await self._find_matching_market(bet)
                            if market_info and self.betfair_client:
                                current_orders = self.betfair_client.get_current_orders([market_info['market_id']]) or {}
                                orders = (current_orders.get('currentOrders') or []) if isinstance(current_orders, dict) else []
                                # If no open order found for this selection, assume matched -> in_progress
                                still_unmatched = False
                                for o in orders:
                                    if o.get('selectionId') == market_info['selection_id']:
                                        # If order status explicitly indicates EXECUTION_COMPLETE, it's matched
                                        if (o.get('status') or '').upper() in ['EXECUTION_COMPLETE']:
                                            still_unmatched = False
                                        else:
                                            still_unmatched = True
                                            break
                                if not still_unmatched:
                                    bet.status = 'in_progress'
                                    session.commit()
                        except Exception:
                            continue
                except Exception:
                    pass

                # Cleanup expired bet-finder entries (event date in the past before today)
                try:
                    from datetime import datetime as _dt, timedelta as _td
                    cutoff = _dt.utcnow() - _td(days=1)
                    expired = session.query(BetFinderEntry).filter(
                        BetFinderEntry.event_time != None,
                        BetFinderEntry.event_time < cutoff
                    ).all()
                    for e in expired:
                        session.delete(e)
                    if expired:
                        session.commit()
                except Exception:
                    session.rollback()

                # Get all pending tips (not bets) that haven't been processed
                # Process both WIN and EACH_WAY tips
                pending_tips = session.query(BetLog).filter(
                    and_(
                        BetLog.entry_type == 'tip',
                        BetLog.status == 'pending',
                        BetLog.time_bet_placed > datetime.utcnow() - timedelta(hours=24)  # Only check tips from last 24 hours
                    )
                ).all()

                logger.info(f"Checking {len(pending_tips)} pending tips for odds")

                for tip in pending_tips:
                    await self._process_tip(session, tip)

        except Exception as e:
            logger.error(f"Error checking pending bets: {e}")
    
    async def _process_tip(self, session: Session, tip: BetLog):
        """Process a single tip and try to find matching odds."""
        try:
            # Check if this tip has already been processed recently (within last hour)
            from datetime import timedelta
            recent_entries = session.query(BetFinderEntry).filter(
                and_(
                    BetFinderEntry.tip_id == tip.id,
                    BetFinderEntry.created_at > datetime.utcnow() - timedelta(hours=1)
                )
            ).first()
            
            if recent_entries:
                logger.info(f"Tip {tip.id} already processed recently; attempting open bet if enabled")
                # Even if we've processed recently, we may still want to place an open bet
                # when automated betting is enabled. Find market and try placing an open bet.
                market_info_recent = await self._find_matching_market(tip)
                if market_info_recent:
                    await self._place_open_bet_if_enabled(session, tip, market_info_recent)
                return
            
            # Calculate target odds (tip odds + 2%)
            target_odds = float(tip.bet_odds) * 1.02
            
            # Extract race time and update tip if needed
            race_time = self._extract_race_time_from_tip(tip)
            if race_time and tip.event_time != race_time:
                tip.event_time = race_time
                session.commit()
                logger.info(f"Updated race time for tip {tip.id}: {race_time}")
            
            # Try to find matching market and selection
            market_info = await self._find_matching_market(tip)
            
            if not market_info:
                logger.info(f"No matching market found for tip: {tip.bet_title}")
                return
            
            # Enforce: Max 1 bet per horse per event date
            horse_name = self._extract_horse_name_from_title(tip.bet_title)
            if horse_name and self._has_existing_bet_for_horse_on_event_date(session, horse_name, tip.event_time):
                logger.info(f"Bet already exists for horse '{horse_name}' on this event date; skipping new bets")
                return

            # Handle different tip types
            if tip.market_type == 'WIN':
                # For WIN tips, just use WIN market odds
                await self._process_win_tip(session, tip, market_info, target_odds)
            elif tip.market_type == 'EACH_WAY':
                # For EACH_WAY tips, check for EACH_WAY market first, then fallback to WIN
                await self._process_each_way_tip(session, tip, market_info, target_odds)
            else:
                logger.warning(f"Unknown market type for tip {tip.id}: {tip.market_type}")
                
        except Exception as e:
            logger.error(f"Error processing tip {tip.id}: {e}")
    
    async def _process_win_tip(self, session: Session, tip: BetLog, market_info: Dict[str, Any], target_odds: float):
        """Process a WIN tip - just get WIN market odds."""
        try:
            # Get current odds for the WIN market
            current_odds = await self._get_current_odds(market_info['market_id'], market_info['selection_id'], 'WIN')
            
            if not current_odds:
                logger.info(f"Could not get current odds for WIN market: {market_info['market_id']}")
                return
                
            # Check if current odds meet our target
            best_back_odds = current_odds.get('best_back_odds', 0)
            liquidity = current_odds.get('liquidity', 0)
            
            # Check if we should add to bet finder (low liquidity or unsuitable odds)
            should_add_to_finder = False
            note = None
            
            if liquidity < 10:
                should_add_to_finder = True
                note = f"Low liquidity: £{liquidity:.2f}"
            elif best_back_odds < target_odds:
                should_add_to_finder = True
                note = f"Odds below target: {best_back_odds} < {target_odds}"
            
            if should_add_to_finder:
                # Add to bet finder with note
                await self._create_bet_finder_entry(session, tip, market_info, current_odds, target_odds, note, False)
                logger.info(f"Added WIN tip {tip.id} to bet finder: {note}")
                # Attempt to place an open bet immediately (tip odds + 0.5, rounded up to next .5)
                await self._place_open_bet_if_enabled(session, tip, market_info)
            else:
                # Found suitable odds - mark as suitable in bet finder but do not create bet log
                await self._create_bet_finder_entry(session, tip, market_info, current_odds, target_odds, "Suitable odds found", False)
                logger.info(f"Found suitable WIN odds for tip {tip.id}: {best_back_odds} >= {target_odds} - Marked as suitable in bet finder")
                
        except Exception as e:
            logger.error(f"Error processing WIN tip {tip.id}: {e}")
    
    async def _process_each_way_tip(self, session: Session, tip: BetLog, market_info: Dict[str, Any], target_odds: float):
        """Process an EACH_WAY tip - check for EACH_WAY market first, then fallback to WIN."""
        try:
            # Check if each-way betting is available for this market
            event_id = market_info.get('event_id')
            each_way_available = False
            if event_id:
                try:
                    from .betfair import check_each_way_availability
                except ImportError:
                    from betfair import check_each_way_availability
                try:
                    each_way_available = check_each_way_availability(self.betfair_client, market_info['market_id'], event_id)
                except Exception as e:
                    logger.error(f"Error checking each-way availability for market {market_info['market_id']}: {e}")
                    each_way_available = False
            
            # Try to find EACH_WAY market if available
            each_way_market_info = None
            if each_way_available:
                each_way_market_info = await self._find_each_way_market(tip)
            
            # Use EACH_WAY market if available, otherwise use WIN market
            if each_way_market_info:
                market_info = each_way_market_info
                market_type = 'EACH_WAY'
                info_note = ""
            else:
                market_type = 'WIN'
                info_note = "No each way market available"
            
            # Get current odds for the market
            current_odds = await self._get_current_odds(market_info['market_id'], market_info['selection_id'], market_type)
            
            if not current_odds:
                logger.info(f"Could not get current odds for market: {market_info['market_id']} (market type: {market_type})")
                return
                
            # Check if current odds meet our target
            best_back_odds = current_odds.get('best_back_odds', 0)
            liquidity = current_odds.get('liquidity', 0)
            
            # Check if we should add to bet finder (low liquidity or unsuitable odds)
            should_add_to_finder = False
            note = None
            
            if liquidity < 10:
                should_add_to_finder = True
                note = f"Low liquidity: £{liquidity:.2f}"
                if info_note:
                    note = f"{info_note}; {note}"
            elif best_back_odds < target_odds:
                should_add_to_finder = True
                note = f"Odds below target: {best_back_odds} < {target_odds}"
                if info_note:
                    note = f"{info_note}; {note}"
            elif info_note:
                # Even if odds are good, show the info note
                should_add_to_finder = True
                note = info_note
            
            if should_add_to_finder:
                # Add to bet finder with note
                await self._create_bet_finder_entry(session, tip, market_info, current_odds, target_odds, note, each_way_available)
                logger.info(f"Added EACH_WAY tip {tip.id} to bet finder: {note}")
                # Attempt to place an open bet immediately (tip odds + 0.5, rounded up to next .5)
                await self._place_open_bet_if_enabled(session, tip, market_info)
            else:
                # Found suitable odds - mark as suitable in bet finder but do not create bet log
                await self._create_bet_finder_entry(session, tip, market_info, current_odds, target_odds, "Suitable odds found", each_way_available)
                logger.info(f"Found suitable EACH_WAY odds for tip {tip.id}: {best_back_odds} >= {target_odds} - Marked as suitable in bet finder")
                
        except Exception as e:
            logger.error(f"Error processing EACH_WAY tip {tip.id}: {e}")
    
    def _get_stake_size(self, session: Session, tip: BetLog) -> float:
        """Resolve stake size from settings.
        Priority:
        1) bet_size_type == 'fixed' and fixed_bet_amount
        2) Legacy: bet_amount_type == 'fixed' and total_amount_bet_per_bet
        3) Fallback: tip.total_bet or £1 if unavailable
        """
        try:
            # Preferred keys
            size_type_setting = session.query(Settings).filter(Settings.key == 'bet_size_type').first()
            fixed_amount_setting = session.query(Settings).filter(Settings.key == 'fixed_bet_amount').first()

            size_type = (size_type_setting.value if size_type_setting else '').strip().lower()
            if size_type == 'fixed':
                try:
                    amount_value = float(fixed_amount_setting.value) if fixed_amount_setting else 1.0
                    return max(amount_value, 0.0)
                except Exception:
                    return 1.0

            # Legacy compatibility
            legacy_type_setting = session.query(Settings).filter(Settings.key == 'bet_amount_type').first()
            legacy_value_setting = session.query(Settings).filter(Settings.key == 'total_amount_bet_per_bet').first()
            legacy_type = (legacy_type_setting.value if legacy_type_setting else '').strip().lower()
            if legacy_type == 'fixed':
                try:
                    amount_value = float(legacy_value_setting.value) if legacy_value_setting else 1.0
                    return max(amount_value, 0.0)
                except Exception:
                    return 1.0

            # Fallbacks
            try:
                return max(float(tip.total_bet), 0.0)
            except Exception:
                return 1.0
        except Exception:
            return 1.0

    def _is_betting_enabled(self, session: Session) -> bool:
        """Check settings to determine if automated betting is enabled."""
        try:
            setting = session.query(Settings).filter(Settings.key == 'betting_enabled').first()
            if not setting:
                return False
            return str(setting.value).strip().lower() in ['1', 'true', 'yes', 'on']
        except Exception:
            return False

    @staticmethod
    def _extract_horse_name_from_title(bet_title: str) -> Optional[str]:
        if not bet_title:
            return None
        title = bet_title.lower()
        if ' - ' in title:
            return title.split(' - ')[0].strip()
        parts = title.split()
        return ' '.join(parts[:2]).strip() if parts else None

    def _has_existing_bet_for_horse_on_event_date(self, session: Session, horse_name: str, event_time: Optional[datetime]) -> bool:
        """Return True if there is any bet (open/pending/settled) for the same horse on the same event date."""
        try:
            if not event_time:
                return False
            event_date = event_time.date()
            # Match entries whose bet_title starts with the horse name and same event date
            q = session.query(BetLog).filter(
                and_(
                    func.lower(BetLog.bet_title).like(f"{horse_name}%"),
                    BetLog.entry_type == 'bet',
                    func.date(BetLog.event_time) == event_date
                )
            )
            return session.query(q.exists()).scalar()
        except Exception:
            return False

    def _compute_open_bet_price(self, tip: BetLog) -> float:
        """Compute open bet price as tip odds + 0.5, rounded UP to Betfair price ladder."""
        try:
            base_price = float(tip.bet_odds) + 0.5
            return self._round_to_betfair_price_ladder(base_price)
        except Exception:
            return 1.5

    @staticmethod
    def _round_to_betfair_price_ladder(price: float) -> float:
        """Round UP a price to the next valid Betfair tick on the official price ladder."""
        import math
        if price < 1.01:
            return 1.01
        # Define ladder as (lower_bound_inclusive, upper_bound_inclusive, tick_size)
        bands = [
            (1.01, 2.0, 0.01),
            (2.0, 3.0, 0.02),
            (3.0, 4.0, 0.05),
            (4.0, 6.0, 0.1),
            (6.0, 10.0, 0.2),
            (10.0, 20.0, 0.5),
            (20.0, 30.0, 1.0),
            (30.0, 50.0, 2.0),
            (50.0, 100.0, 5.0),
            (100.0, 1000.0, 10.0),
        ]
        for lower, upper, step in bands:
            if price <= upper:
                # Align up to next tick from the band's lower bound
                # Special-case the first band lower bound (1.01)
                base = lower
                ticks = max(0, math.ceil((price - base) / step))
                rounded = base + ticks * step
                # Clamp within band
                if rounded < base:
                    rounded = base
                if rounded > upper:
                    # Move to the first tick of the next band
                    continue
                return round(rounded, 2)
        return 1000.0

    def _has_existing_open_order(self, market_id: str, selection_id: int) -> bool:
        """Return True if an unmatched/open BACK order already exists on Betfair for this selection."""
        try:
            if not self.betfair_client:
                return False
            current = self.betfair_client.get_current_orders([market_id]) or {}
            orders = (current.get('currentOrders') or []) if isinstance(current, dict) else []
            for o in orders:
                if o.get('selectionId') == selection_id and (o.get('side') or '').upper() == 'BACK':
                    status = (o.get('status') or '').upper()
                    if status == 'EXECUTABLE':  # has unmatched size
                        return True
            return False
        except Exception:
            return False

    async def _place_open_bet_if_enabled(self, session: Session, tip: BetLog, market_info: Dict[str, Any]):
        """Place an open LIMIT BACK bet at computed odds and log as 'Open bet' if enabled and not duplicate."""
        try:
            if not self.betfair_client:
                return
            if not self._is_betting_enabled(session):
                logger.info("Betting disabled via settings; skipping open bet placement")
                return

            # Strict guard: prevent ANY duplicate bet for same horse on the same event date
            horse_name = self._extract_horse_name_from_title(tip.bet_title)
            if horse_name and self._has_existing_bet_for_horse_on_event_date(session, horse_name, tip.event_time):
                logger.info(f"Bet already exists for horse '{horse_name}' on this event date; skipping open bet")
                return

            # Validate the matched runner corresponds to the tip horse using match scoring
            try:
                matched_runner = (market_info.get('runner_name') or '').strip()
                expected_horse = (horse_name or '').strip()
                if not matched_runner or not expected_horse:
                    logger.info(f"Missing runner/horse names for tip {tip.id}; skipping open bet")
                    return
                try:
                    from .betfair import calculate_runner_match_score
                except ImportError:
                    from betfair import calculate_runner_match_score
                score = calculate_runner_match_score(expected_horse, matched_runner)
                if score <= 0:
                    logger.info(
                        f"Runner mismatch for tip {tip.id}: expected '{expected_horse}', got '{matched_runner}' (score {score}); skipping open bet"
                    )
                    return
            except Exception as e:
                # If we cannot confidently verify, don't place the open bet
                logger.info(f"Could not verify runner match for tip {tip.id}: {e}; skipping open bet")
                return

            # Enforce bet type matching for EACH_WAY tips
            try:
                tip_type = (tip.market_type or '').upper()
                actual_market_type = (market_info.get('market_type') or '').upper()
                # For WIN tips, do NOT place open bet on EACH_WAY markets
                if tip_type == 'WIN' and actual_market_type == 'EACH_WAY':
                    logger.info(
                        f"WIN tip {tip.id} matched to EACH_WAY market; skipping open bet until WIN market is found"
                    )
                    return
                if tip_type == 'EACH_WAY':
                    each_way_ok = False
                    # If the matched market itself is EACH_WAY, we're good
                    if actual_market_type == 'EACH_WAY':
                        each_way_ok = True
                    else:
                        # Otherwise, confirm an EACH_WAY market exists for the same event before placing
                        try:
                            from .betfair import check_each_way_availability
                        except ImportError:
                            from betfair import check_each_way_availability
                        event_id = market_info.get('event_id')
                        try:
                            each_way_ok = bool(check_each_way_availability(self.betfair_client, market_info['market_id'], event_id))
                        except Exception:
                            each_way_ok = False

                    if not each_way_ok:
                        logger.info(
                            f"EACH_WAY tip {tip.id} has no matching EACH_WAY market available; skipping open bet"
                        )
                        return
            except Exception as e:
                logger.error(f"Error validating bet type for tip {tip.id}: {e}")
                return

            # Compute LIMIT price
            open_price = self._compute_open_bet_price(tip)
            stake_size = self._get_stake_size(session, tip)

            # Skip if there is already an open (unmatched) BACK order on Betfair for this selection
            if self._has_existing_open_order(market_info['market_id'], market_info['selection_id']):
                logger.info(f"Open order already exists on Betfair for selection {market_info['selection_id']}; skipping duplicate open bet")
                return

            # Place LIMIT BACK order with PERSIST so it stays open if unmatched
            result = self.betfair_client.place_bet(
                market_id=market_info['market_id'],
                selection_id=market_info['selection_id'],
                handicap=0.0,
                side='BACK',
                order_type='LIMIT',
                price=open_price,
                size=stake_size,
                persistence_type='PERSIST'
            )
            # Validate placement succeeded before logging
            placement_ok = False
            try:
                if result and isinstance(result, dict):
                    reports = result.get('instructionReports') or result.get('instructionReports'.lower()) or []
                    if reports and isinstance(reports, list):
                        report = reports[0]
                        status = (report.get('status') or '').upper()
                        placement_ok = (status == 'SUCCESS')
                        if not placement_ok:
                            logger.warning(f"Betfair placement failed for tip {tip.id}: {report.get('errorCode') or report}")
                    else:
                        logger.warning(f"Unexpected Betfair response for place_bet: {result}")
                else:
                    logger.warning(f"No result from Betfair place_bet for tip {tip.id}")
            except Exception as e:
                logger.error(f"Error parsing Betfair placement result: {e}")
                placement_ok = False

            if not placement_ok:
                return

            # Log as Unmatched (open) bet only if placement succeeded
            open_bet_entry = BetLog(
                tipster_id=tip.tipster_id,
                bet_title=tip.bet_title,
                total_bet=stake_size,
                bet_odds=open_price,
                total_returned=0.0,
                bet_success=False,
                time_bet_placed=datetime.utcnow(),
                event_name=market_info['event_name'],
                event_time=tip.event_time,
                market_type=tip.market_type,
                status='open',
                entry_type='bet',
                created_at=datetime.utcnow()
            )
            session.add(open_bet_entry)

            # If there are BetFinderEntry rows for this tip, mark them as placed (no duplicates kept)
            finder_entries = session.query(BetFinderEntry).filter(
                and_(
                    BetFinderEntry.tipster_id == tip.tipster_id,
                    BetFinderEntry.tip_id == tip.id
                )
            ).all()
            if finder_entries:
                for fe in finder_entries:
                    fe.status = 'placed'
                    fe.updated_at = datetime.utcnow()

            session.commit()
            logger.info(f"Placed open bet for tip {tip.id} at {open_price} and logged as 'open'")
        except Exception as e:
            logger.error(f"Error placing open bet for tip {tip.id}: {e}")

    async def _find_each_way_market(self, tip: BetLog) -> Optional[Dict[str, Any]]:
        """Find EACH_WAY market for a tip."""
        try:
            if not self.betfair_client:
                return None
            
            # Extract racecourse and date from tip title
            tip_title = tip.bet_title.lower()
            tip_racecourse = None
            tip_date = None
            tip_time = None
            
            # Extract racecourse, date, and time from bet title (e.g., "Ribenska - Ascot (03 Oct 2025 14:20)")
            if ' - ' in tip_title:
                parts = tip_title.split(' - ')
                if len(parts) >= 2:
                    location_part = parts[1]
                    # Extract date and time from pattern like "(03 Oct 2025 14:20)"
                    import re
                    datetime_match = re.search(r'\((\d+\s+\w+\s+\d{4})\s+(\d{1,2}:\d{2})\)', location_part)
                    if datetime_match:
                        tip_date = datetime_match.group(1)  # "03 Oct 2025"
                        tip_time = datetime_match.group(2)  # "14:20"
                    
                    # Remove date/time pattern to get racecourse
                    location_part = re.sub(r'\s*\(\d+\s+\w+\s+\d{4}\s+\d{1,2}:\d{2}\)', '', location_part)
                    tip_racecourse = location_part.strip().lower()
            
            if not tip_racecourse:
                logger.warning(f"Could not extract racecourse from tip: {tip.bet_title}")
                return None
            
            if not tip_date:
                logger.warning(f"Could not extract date from tip: {tip.bet_title}")
                return None
            
            # Search for EACH_WAY markets with racecourse-specific text query
            markets = self.betfair_client.get_market_catalogue(
                event_type_ids=["7"],  # Horse racing
                market_type_codes=["EACH_WAY"],
                text_query=tip_racecourse  # Search for racecourse name in event names
            )
            
            if not markets:
                logger.info(f"No EACH_WAY markets found for racecourse: {tip_racecourse}")
                return None
            
            logger.info(f"Found {len(markets)} EACH_WAY markets for {tip_racecourse}")
            
            # Filter by date and time
            filtered_markets = []
            for market in markets:
                event_name = market.get('event', {}).get('name', '').lower()
                market_start_time = market.get('marketStartTime', '')
                
                # Filter by date
                date_parts = tip_date.split()  # ["03", "Oct", "2025"]
                if len(date_parts) >= 2:
                    day = date_parts[0]  # "03"
                    month = date_parts[1]  # "Oct"
                    
                    # Convert day to different formats for matching
                    day_formats = [day, day.lstrip('0'), f"{int(day)}st", f"{int(day)}nd", f"{int(day)}rd", f"{int(day)}th"]
                    if int(day) == 1:
                        day_formats.extend(["1st", "first"])
                    elif int(day) == 2:
                        day_formats.extend(["2nd", "second"])
                    elif int(day) == 3:
                        day_formats.extend(["3rd", "third"])
                    
                    # Check if any day format and month appear in event name or market start time
                    event_has_date = any(day_fmt in event_name for day_fmt in day_formats) and month.lower() in event_name.lower()
                    market_has_date = any(day_fmt in market_start_time for day_fmt in day_formats) and month.lower() in market_start_time.lower()
                    
                    logger.info(f"Date check for {event_name}: event_has_date={event_has_date}, market_has_date={market_has_date}")
                    logger.info(f"  Looking for day formats {day_formats} and month '{month.lower()}'")
                    logger.info(f"  Event name: '{event_name}'")
                    logger.info(f"  Market start time: '{market_start_time}'")
                    
                    if not event_has_date and not market_has_date:
                        logger.info(f"  Skipping market due to date mismatch")
                        continue
                    else:
                        logger.info(f"  Date match found")
                else:
                    logger.info(f"  Skipping market due to invalid date format: {tip_date}")
                    continue
                
                # If we have a specific time, try to match it
                if tip_time:
                    try:
                        # Parse the tip time (e.g., "14:20")
                        tip_hour, tip_minute = map(int, tip_time.split(':'))
                        
                        # Parse market start time (e.g., "2025-10-03T13:20:00.000Z")
                        from datetime import datetime
                        market_dt = datetime.fromisoformat(market_start_time.replace('Z', '+00:00'))
                        
                        # Convert tip time to UTC (UK is UTC+1 in October)
                        # Tip time is in UK time, market time is in UTC
                        tip_utc_hour = tip_hour - 1  # Convert UK time to UTC
                        if tip_utc_hour < 0:
                            tip_utc_hour += 24
                        
                        # Check if the times match (within 30 minutes)
                        time_diff = abs((market_dt.hour * 60 + market_dt.minute) - (tip_utc_hour * 60 + tip_minute))
                        if time_diff > 30:  # More than 30 minutes difference
                            logger.info(f"Time mismatch: tip {tip_time} UK ({tip_utc_hour:02d}:{tip_minute:02d} UTC) vs market {market_dt.strftime('%H:%M')} UTC (diff: {time_diff} min)")
                            continue
                            
                        logger.info(f"Time match found: tip {tip_time} UK ({tip_utc_hour:02d}:{tip_minute:02d} UTC) vs market {market_dt.strftime('%H:%M')} UTC (diff: {time_diff} min)")
                    except Exception as e:
                        logger.warning(f"Error parsing times for comparison: {e}")
                        # If we can't parse times, include the market anyway
                
                filtered_markets.append(market)
                logger.info(f"Added market: {event_name} at {market_start_time}")
            
            if not filtered_markets:
                logger.info(f"No EACH_WAY markets found for {tip_racecourse} on {tip_date} at {tip_time}")
                return None
            
            logger.info(f"Filtered to {len(filtered_markets)} EACH_WAY markets matching date/time")
            
            # Convert tip to dictionary format for the matching function
            tip_data = {
                'bet_title': tip.bet_title,
                'event_name': tip.event_name,
                'bet_odds': float(tip.bet_odds),
                'total_bet': float(tip.total_bet),
                'market_type': 'EACH_WAY'
            }
            
            # Use the flexible matching function
            try:
                from .betfair import find_flexible_market_match
            except ImportError:
                from betfair import find_flexible_market_match
            best_match = find_flexible_market_match(tip_data, filtered_markets)
            
            if best_match:
                logger.info(f"Found EACH_WAY match for tip '{tip.bet_title}': {best_match['runner_name']} in {best_match['event_name']}")
                return best_match
            else:
                logger.info(f"No EACH_WAY market found for tip: {tip.bet_title}")
                return None
                
        except Exception as e:
            logger.error(f"Error finding EACH_WAY market: {e}")
            return None
    
    async def _find_matching_market(self, tip: BetLog) -> Optional[Dict[str, Any]]:
        """Find matching market and selection on Betfair for a tip."""
        try:
            if not self.betfair_client:
                return None
            
            # Extract racecourse and date from tip title
            tip_title = tip.bet_title.lower()
            tip_racecourse = None
            tip_date = None
            
            # Extract racecourse and date from bet title (e.g., "Ribenska - Ascot (03 Oct 2025 14:20)")
            if ' - ' in tip_title:
                parts = tip_title.split(' - ')
                if len(parts) >= 2:
                    location_part = parts[1]
                    # Extract date from pattern like "(03 Oct 2025 14:20)"
                    import re
                    date_match = re.search(r'\((\d+\s+\w+\s+\d{4})\s+\d{1,2}:\d{2}\)', location_part)
                    if date_match:
                        tip_date = date_match.group(1)  # "03 Oct 2025"
                    
                    # Remove date/time pattern to get racecourse
                    location_part = re.sub(r'\s*\(\d+\s+\w+\s+\d{4}\s+\d{1,2}:\d{2}\)', '', location_part)
                    tip_racecourse = location_part.strip().lower()
            
            if not tip_racecourse:
                logger.warning(f"Could not extract racecourse from tip: {tip.bet_title}")
                return None
            
            if not tip_date:
                logger.warning(f"Could not extract date from tip: {tip.bet_title}")
                return None
            
            # Determine market type codes based on tip's market_type
            # Prefer querying WIN first for WIN tips
            market_type_codes = ["WIN", "EACH_WAY"] if (tip.market_type or '').upper() != 'WIN' else ["WIN"]
            
            # Search for horse racing markets with racecourse-specific text query
            # This will significantly reduce the number of markets returned
            markets = self.betfair_client.get_market_catalogue(
                event_type_ids=["7"],  # Horse racing
                market_type_codes=market_type_codes,
                text_query=tip_racecourse  # Search for racecourse name in event names
            )
            
            if not markets:
                return None
            
            # Additional filtering to ensure we get the right racecourse and date
            filtered_markets = []
            for market in markets:
                event_name = market.get('event', {}).get('name', '').lower()
                event_country = market.get('event', {}).get('countryCode', '').upper()
                market_start_time = market.get('marketStartTime', '')
                
                # CRITICAL: Filter by date first - only check races on the correct date
                # Make date matching more flexible by checking for day and month
                date_parts = tip_date.split()  # ["03", "Oct", "2025"]
                if len(date_parts) >= 2:
                    day = date_parts[0]  # "03"
                    month = date_parts[1]  # "Oct"
                    # Check if day and month appear in event name or market start time
                    if not (day in event_name and month.lower() in event_name.lower()) and not (day in market_start_time and month.lower() in market_start_time.lower()):
                        continue
                else:
                    # If we can't parse the date, skip this market
                    continue
                
                # For Ascot, prioritize UK/Ireland and reject New Zealand
                if 'ascot' in tip_racecourse:
                    # Reject if it's clearly New Zealand
                    if event_country in ['NZL', 'NZ'] or 'nzl' in event_name or 'new zealand' in event_name or 'ascot park' in event_name:
                        continue
                    # Only match if it's UK/Ireland or if country is not specified (but not NZ)
                    elif event_country in ['GB', 'IE'] or 'uk' in event_name or 'ireland' in event_name or 'england' in event_name or event_country == '':
                        filtered_markets.append(market)
                else:
                    # For other racecourses, accept all matches from text query that match the date
                    filtered_markets.append(market)
            
            # Defer logging until after fallback is attempted to avoid contradictory logs
            if not filtered_markets:
                # Fallback: Try any date for this racecourse
                for market in markets:
                    event_name = market.get('event', {}).get('name', '').lower()
                    event_country = market.get('event', {}).get('countryCode', '').upper()
                    
                    # For Ascot, prioritize UK/Ireland and reject New Zealand
                    if 'ascot' in tip_racecourse:
                        # Reject if it's clearly New Zealand
                        if event_country in ['NZL', 'NZ'] or 'nzl' in event_name or 'new zealand' in event_name or 'ascot park' in event_name:
                            continue
                        # Only match if it's UK/Ireland or if country is not specified (but not NZ)
                        elif event_country in ['GB', 'IE'] or 'uk' in event_name or 'ireland' in event_name or 'england' in event_name or event_country == '':
                            filtered_markets.append(market)
                    else:
                        # For other racecourses, accept all matches from text query
                        filtered_markets.append(market)
                
                # After fallback, log only once depending on outcome
                if not filtered_markets:
                    logger.warning(f"Failed to find matching racecourse and date: racecourse='{tip_racecourse}', date='{tip_date}'")
                    return None
                # If we did find some after fallback, don't emit a prior failure log
            
            # Convert tip to dictionary format
            tip_data = {
                'bet_title': tip.bet_title,
                'event_name': tip.event_name,
                'bet_odds': float(tip.bet_odds),
                'total_bet': float(tip.total_bet),
                'market_type': (tip.market_type or 'WIN')
            }

            # Use location/date/horse matching first (ignore time), fallback to flexible matching
            try:
                from .betfair import find_market_by_location_date_horse, find_flexible_market_match
            except ImportError:
                from betfair import find_market_by_location_date_horse, find_flexible_market_match

            best_match = find_market_by_location_date_horse(tip_data, filtered_markets) or \
                         find_flexible_market_match(tip_data, filtered_markets)
            
            if best_match:
                logger.info(f"Found match for tip '{tip.bet_title}': {best_match['runner_name']} in {best_match['event_name']}")
                return best_match
            else:
                logger.info(f"No matching market found for tip: {tip.bet_title}")
                return None
                
        except Exception as e:
            logger.error(f"Error finding matching market: {e}")
            return None
    
    
    async def _get_current_odds(self, market_id: str, selection_id: int, market_type: str = None) -> Optional[Dict[str, Any]]:
        """Get current odds for a specific selection with market type validation."""
        try:
            if not self.betfair_client:
                return None
                
            market_books = self.betfair_client.get_market_book([market_id])
            
            if not market_books or len(market_books) == 0:
                return None
                
            market_book = market_books[0]
            market_name = market_book.get('marketName', '').upper()
            
            # Check if the market type is available (be more flexible)
            if market_type:
                market_name_upper = market_name.upper()
                # For horse racing, most markets are WIN markets unless explicitly EACH_WAY
                is_each_way_market = 'EACH_WAY' in market_name_upper or 'E/W' in market_name_upper
                is_win_market = not is_each_way_market  # Default to WIN if not EACH_WAY
                
                # EACH_WAY bets can be placed on WIN markets, so only reject if it's explicitly EACH_WAY market and we need WIN
                if market_type.upper() == 'WIN' and is_each_way_market:
                    logger.info(f"WIN market not available for market: {market_name}")
                    return None
                # Don't reject EACH_WAY bets on WIN markets - they can be placed there
            
            runners = market_book.get('runners', [])
            
            for runner in runners:
                if runner.get('selectionId') == selection_id:
                    # Check if runner is available for betting
                    runner_status = runner.get('status', 'ACTIVE')
                    if runner_status not in ['ACTIVE', 'SUSPENDED']:
                        logger.info(f"Runner {selection_id} not available for betting (status: {runner_status})")
                        return None
                    
                    # Get best back odds
                    best_back = runner.get('ex', {}).get('availableToBack', [])
                    best_back_odds = best_back[0].get('price') if best_back else 0
                    
                    # Calculate total liquidity
                    liquidity = sum(back.get('size', 0) for back in best_back)
                    
                    # Check liquidity but don't reject - just log it
                    if liquidity < 10:
                        logger.info(f"Low liquidity for runner {selection_id}: {liquidity}")
                    
                    return {
                        'best_back_odds': best_back_odds,
                        'liquidity': liquidity,
                        'status': runner_status,
                        'market_available': True
                    }
                    
            return None
            
        except Exception as e:
            logger.error(f"Error getting current odds: {e}")
            return None
    
    async def _create_bet_finder_entry(self, session: Session, tip: BetLog, market_info: Dict[str, Any], 
                                     current_odds: Dict[str, Any], target_odds: float, note: str = None, each_way_available: bool = False):
        """Create a bet finder entry in the database."""
        try:
            # Determine desired status based on context/note
            desired_status = 'monitoring'
            if note and 'suitable odds found' in note.lower():
                desired_status = 'suitable'

            # Upsert by tip (across any status); prefer most recent entry
            existing_entries = session.query(BetFinderEntry).filter(
                and_(
                    BetFinderEntry.tipster_id == tip.tipster_id,
                    BetFinderEntry.tip_id == tip.id
                )
            ).order_by(BetFinderEntry.created_at.desc()).all()
            existing_entry = existing_entries[0] if existing_entries else None
            
            # Determine market type info message using actual market type from Betfair
            actual_market_type = market_info.get('market_type', 'WIN')
            market_type_info = self._get_market_type_info(tip.market_type, market_info.get('market_name', ''), actual_market_type, each_way_available)
            
            # Add note to market type info if provided
            if note:
                if market_type_info:
                    market_type_info = f"{market_type_info}; {note}"
                else:
                    market_type_info = note
            
            if existing_entry:
                # Update existing entry
                existing_entry.current_odds = current_odds['best_back_odds']
                existing_entry.total_bet = tip.total_bet
                existing_entry.event_name = market_info['event_name']
                existing_entry.event_time = tip.event_time  # Store the race time
                existing_entry.market_type = tip.market_type  # Use the tip's market type (WIN/EACH_WAY)
                existing_entry.market_id = market_info.get('market_id', '')
                existing_entry.runner_id = current_odds.get('runner_id', '')
                existing_entry.liquidity = current_odds.get('liquidity', 0.0)
                existing_entry.market_type_info = market_type_info  # Add market type info
                # Transition status unless it is already placed
                if (existing_entry.status or '').lower() != 'placed':
                    existing_entry.status = desired_status
                existing_entry.updated_at = datetime.utcnow()
                logger.info(f"Updated bet finder entry for tip {tip.id}")
            else:
                # Create new entry
                bet_finder_entry = BetFinderEntry(
                    tipster_id=tip.tipster_id,
                    tip_id=tip.id,
                    bet_title=tip.bet_title,
                    tipster_odds=tip.bet_odds,  # Original tipster odds
                    target_odds=target_odds,
                    current_odds=current_odds['best_back_odds'],
                    total_bet=tip.total_bet,
                    event_name=market_info['event_name'],
                    event_time=tip.event_time,  # Store the race time
                    market_type=tip.market_type,  # Use the tip's market type (WIN/EACH_WAY)
                    market_id=market_info.get('market_id', ''),
                    runner_id=current_odds.get('runner_id', ''),
                    liquidity=current_odds.get('liquidity', 0.0),
                    market_type_info=market_type_info,  # Add market type info
                    status=desired_status,
                    created_at=datetime.utcnow()
                )
                session.add(bet_finder_entry)
                logger.info(f"Created bet finder entry for tip {tip.id}")
            
            # If multiple existing entries were found, keep the latest and remove older duplicates
            if existing_entries and len(existing_entries) > 1:
                for stale in existing_entries[1:]:
                    try:
                        session.delete(stale)
                    except Exception:
                        continue

            session.commit()
            
        except Exception as e:
            logger.error(f"Error creating bet finder entry: {e}")
            session.rollback()
    
    def _get_market_type_info(self, tip_market_type: str, market_name: str, actual_market_type: str = None, each_way_available: bool = None) -> str:
        """Generate info message about market type compatibility."""
        if not tip_market_type:
            return ""
        
        # Use actual each-way availability from Betfair API if available
        if each_way_available is not None:
            if tip_market_type.upper() == 'EACH_WAY':
                if each_way_available:
                    return ""  # EACH_WAY tip and each-way market is available
                else:
                    return "No each way market available"  # EACH_WAY tip but no each-way market
            elif tip_market_type.upper() == 'WIN':
                if each_way_available:
                    return "Each way market available"  # WIN tip but each-way market is available
                else:
                    return ""  # WIN tip and no each-way market (normal)
        
        # Fallback to market type logic if each-way availability not known
        if actual_market_type:
            actual_market_type_upper = actual_market_type.upper()
            
            # Check if the actual market supports the tip's market type
            if tip_market_type.upper() == 'EACH_WAY':
                if actual_market_type_upper == 'EACH_WAY':
                    return ""  # Perfect match - EACH_WAY tip on EACH_WAY market
                elif actual_market_type_upper == 'WIN':
                    # WIN markets don't support EACH_WAY betting - this is a fallback
                    return "No each way market available"  # EACH_WAY tip but only WIN market found
                else:
                    return f"Market type {actual_market_type_upper} not suitable for each way"
            elif tip_market_type.upper() == 'WIN':
                if actual_market_type_upper == 'WIN':
                    return ""  # Perfect match
                elif actual_market_type_upper == 'EACH_WAY':
                    return "Each way market available"  # WIN tip on EACH_WAY market
                else:
                    return f"Market type {actual_market_type_upper} not suitable for win"
        
        # Fallback to old logic if actual market type not available
        if not market_name:
            return ""
        
        market_name_upper = market_name.upper()
        is_each_way_market = 'EACH_WAY' in market_name_upper or 'E/W' in market_name_upper
        is_win_market = not is_each_way_market
        
        # For horse racing, most markets are WIN markets that support both WIN and EACH_WAY bets
        # Only show "No each way available" if it's explicitly an EACH_WAY-only market and we need WIN
        if tip_market_type.upper() == 'WIN' and is_each_way_market:
            return "Each way market available"
        elif tip_market_type.upper() == 'EACH_WAY' and is_each_way_market:
            # This is correct - EACH_WAY tip on EACH_WAY market
            return ""
        elif tip_market_type.upper() == 'EACH_WAY' and is_win_market:
            # EACH_WAY bets can be placed on WIN markets, so this is fine
            return ""
        else:
            return ""
    
    async def _remove_bet_finder_entry(self, session: Session, tip: BetLog):
        """Remove bet finder entry for a tip."""
        try:
            existing_entry = session.query(BetFinderEntry).filter(
                and_(
                    BetFinderEntry.tipster_id == tip.tipster_id,
                    BetFinderEntry.tip_id == tip.id,
                    BetFinderEntry.status == 'monitoring'
                )
            ).first()
            
            if existing_entry:
                session.delete(existing_entry)
                session.commit()
                logger.info(f"Removed bet finder entry for tip {tip.id}")
            
        except Exception as e:
            logger.error(f"Error removing bet finder entry: {e}")
            session.rollback()
    
    async def _create_bet_log_entry(self, session: Session, tip: BetLog, market_info: Dict[str, Any], 
                                  current_odds: Dict[str, Any], target_odds: float):
        """Create a bet log entry when odds are suitable."""
        try:
            # Check if we already have a bet entry for this tip (within the last hour to prevent duplicates)
            from datetime import timedelta
            recent_bet = session.query(BetLog).filter(
                and_(
                    BetLog.tipster_id == tip.tipster_id,
                    BetLog.bet_title == tip.bet_title,
                    BetLog.entry_type == 'bet',
                    BetLog.status == 'pending',
                    BetLog.created_at > datetime.utcnow() - timedelta(hours=1)
                )
            ).first()
            
            if recent_bet:
                logger.info(f"Bet entry already exists for tip {tip.id} within the last hour, skipping duplicate creation")
                return
            
            # Create bet log entry
            bet_entry = BetLog(
                tipster_id=tip.tipster_id,
                bet_title=tip.bet_title,
                total_bet=tip.total_bet,
                bet_odds=current_odds['best_back_odds'],
                total_returned=0.0,
                bet_success=False,
                time_bet_placed=tip.time_bet_placed,
                event_name=market_info['event_name'],
                market_type=tip.market_type,  # Use the tip's market type (WIN/EACH_WAY)
                status='pending',
                entry_type='bet',
                created_at=datetime.utcnow()
            )
            session.add(bet_entry)
            session.commit()
            logger.info(f"Created bet log entry for tip {tip.id}")
            
        except Exception as e:
            logger.error(f"Error creating bet log entry: {e}")
            session.rollback()
    
    async def get_bet_finder_entries(self) -> List[Dict[str, Any]]:
        """Get all non-expired bet finder entries (monitoring/suitable/placed)."""
        try:
            with db_manager.get_session() as session:
                from datetime import datetime as _dt, timedelta as _td
                cutoff = _dt.utcnow() - _td(days=1)
                entries = session.query(BetFinderEntry).filter(
                    BetFinderEntry.status.in_(['monitoring', 'suitable', 'placed']),
                    or_(BetFinderEntry.event_time == None, BetFinderEntry.event_time >= cutoff)
                ).order_by(BetFinderEntry.created_at.desc()).all()

                # Dedupe in-memory by (tipster_id, tip_id): keep newest only
                latest_by_tip = {}
                for entry in entries:
                    key = (entry.tipster_id, entry.tip_id)
                    if key not in latest_by_tip:
                        latest_by_tip[key] = entry
                        continue
                    try:
                        if (entry.created_at or _dt.min) > (latest_by_tip[key].created_at or _dt.min):
                            latest_by_tip[key] = entry
                    except Exception:
                        pass

                result = []
                for entry in latest_by_tip.values():
                    # Get tipster name
                    tipster = session.query(Tipster).filter(Tipster.id == entry.tipster_id).first()
                    # Compute market match boolean (Y/N) based on tip's market_type and info
                    info_lower = (entry.market_type_info or '').lower()
                    tip_market = (entry.market_type or '').upper() if hasattr(entry, 'market_type') else ''
                    if tip_market == 'EACH_WAY':
                        market_match = ('no each way market available' not in info_lower) and ('not suitable for each way' not in info_lower)
                    else:
                        market_match = True
                    
                    result.append({
                        'id': entry.id,
                        'tipster_name': tipster.name if tipster else 'Unknown',
                        'bet_title': entry.bet_title,
                        'total_bet': float(entry.total_bet),
                        'tipster_odds': float(entry.tipster_odds),
                        'bet_odds': float(entry.current_odds),
                        'target_odds': float(entry.target_odds),
                        'event_name': entry.event_name,
                        'event_time': entry.event_time.isoformat() if entry.event_time else None,
                        'market_type': entry.market_type,
                        'market_type_info': entry.market_type_info or '',
                        'market_id': entry.market_id,
                        'runner_id': entry.runner_id,
                        'liquidity': float(entry.liquidity),
                        'market_match': market_match,
                        'status': entry.status,
                        'time_bet_placed': entry.created_at.isoformat() if entry.created_at else None,  # For backward compatibility
                        'created_at': entry.created_at.isoformat() if entry.created_at else None,
                        'updated_at': entry.updated_at.isoformat() if entry.updated_at else None
                    })
                    
                return result
                
        except Exception as e:
            logger.error(f"Error getting bet finder entries: {e}")
            return []
    
    async def remove_bet_finder_entry(self, entry_id: int) -> bool:
        """Remove a bet finder entry (when bet is placed or cancelled)."""
        try:
            with db_manager.get_session() as session:
                entry = session.query(BetFinderEntry).filter(
                    BetFinderEntry.id == entry_id
                ).first()
                
                if entry:
                    session.delete(entry)
                    session.commit()
                    logger.info(f"Removed bet finder entry {entry_id}")
                    return True
                    
                return False
                
        except Exception as e:
            logger.error(f"Error removing bet finder entry: {e}")
            return False
    
    async def get_tips_with_odds_and_liquidity(self) -> List[Dict[str, Any]]:
        """Get all pending tips with Betfair odds and liquidity information."""
        try:
            if not self.betfair_client:
                logger.error("Betfair client not initialized")
                return []
            
            with db_manager.get_session() as session:
                # Get all pending tips from the last 24 hours
                pending_tips = session.query(BetLog).filter(
                    and_(
                        BetLog.entry_type == 'tip',
                        BetLog.status == 'pending',
                        BetLog.time_bet_placed > datetime.utcnow() - timedelta(hours=24)
                    )
                ).all()
                
                if not pending_tips:
                    logger.info("No pending tips found")
                    return []
                
                # Convert to dictionary format for the API
                tips_data = []
                for tip in pending_tips:
                    tipster = session.query(Tipster).filter(Tipster.id == tip.tipster_id).first()
                    tips_data.append({
                        'id': tip.id,
                        'bet_title': tip.bet_title,
                        'event_name': tip.event_name,
                        'bet_odds': float(tip.bet_odds),
                        'total_bet': float(tip.total_bet),
                        'tipster_name': tipster.name if tipster else 'Unknown',
                        'time_bet_placed': tip.time_bet_placed.isoformat() if tip.time_bet_placed else None
                    })
                
                # Get odds and liquidity from Betfair
                tips_with_odds = get_odds_and_liquidity_for_tips(self.betfair_client, tips_data)
                
                logger.info(f"Retrieved odds and liquidity for {len(tips_with_odds)} tips")
                return tips_with_odds
                
        except Exception as e:
            logger.error(f"Error getting tips with odds and liquidity: {e}")
            return []

    def _did_selection_win(self, market_book: Dict[str, Any], selection_id: int) -> Optional[bool]:
        try:
            runners = market_book.get('runners', [])
            for runner in runners:
                if runner.get('selectionId') == selection_id:
                    status = (runner.get('status') or '').upper()
                    if status == 'WINNER':
                        return True
                    if status in ['LOSER', 'REMOVED_VACANT', 'REMOVED']:  # removed treated as not a win
                        return False
            return None
        except Exception:
            return None

    async def _update_bet_statuses(self):
        """Settle bets whose events have finished by checking Betfair results and update BetLog, including PnL."""
        try:
            if not self.betfair_client:
                return
            with db_manager.get_session() as session:
                # Consider bets that are open or pending and event time has passed
                unsettled_bets = session.query(BetLog).filter(
                    and_(
                        BetLog.entry_type == 'bet',
                        BetLog.status.in_(['open', 'pending']),
                        BetLog.event_time != None,
                        BetLog.event_time < datetime.utcnow() - timedelta(minutes=15)
                    )
                ).all()

                if not unsettled_bets:
                    return

                for bet in unsettled_bets:
                    # Find market and selection again based on the bet title
                    try:
                        market_info = await self._find_matching_market(bet)  # reuse matching
                    except Exception:
                        market_info = None

                    if not market_info:
                        # If no market info, and bet was 'open', mark as settled with no return
                        if bet.status == 'open':
                            bet.status = 'settled'
                            bet.bet_success = False
                            bet.total_returned = 0.0
                            bet.settled_at = datetime.utcnow()
                            session.commit()
                        continue

                    market_id = market_info.get('market_id')
                    selection_id = market_info.get('selection_id')
                    if not market_id or not selection_id:
                        continue

                    # Get market results and determine outcome
                    try:
                        market_books = self.betfair_client.get_market_book([market_id])
                    except Exception:
                        market_books = None

                    if not market_books or len(market_books) == 0:
                        continue

                    did_win = self._did_selection_win(market_books[0], selection_id)
                    if did_win is None:
                        continue

                    bet.status = 'settled'
                    bet.bet_success = bool(did_win)
                    if did_win:
                        try:
                            bet.total_returned = float(bet.total_bet) * float(bet.bet_odds)
                        except Exception:
                            bet.total_returned = 0.0
                    else:
                        bet.total_returned = 0.0
                    bet.settled_at = datetime.utcnow()
                    session.commit()
        except Exception as e:
            logger.error(f"Error updating bet statuses: {e}")

# Global betting service instance
betting_service = BettingService()

async def start_betting_service():
    """Start the betting service."""
    await betting_service.start()

async def stop_betting_service():
    """Stop the betting service."""
    await betting_service.stop()

def get_betting_service():
    """Get the global betting service instance."""
    return betting_service
