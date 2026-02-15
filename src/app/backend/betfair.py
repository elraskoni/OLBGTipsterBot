"""
Betfair API integration module for TipsterBot.
Handles authentication and betting operations with Betfair.
"""

import requests
import json
import logging
import os
from typing import Optional, Dict, Any, List
from datetime import datetime, timedelta
import ssl
import certifi

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class BetfairAPI:
    """
    Betfair API client for handling betting operations.
    """
    
    def __init__(self, username: str, password: str, app_key: str, cert_file: str = None, key_file: str = None):
        """
        Initialize Betfair API client.
        
        Args:
            username: Betfair username
            password: Betfair password
            app_key: Betfair application key
            cert_file: Path to certificate file (optional)
            key_file: Path to key file (optional)
        """
        self.username = username
        self.password = password
        self.app_key = app_key
        self.cert_file = cert_file
        self.key_file = key_file
        
        # API endpoints
        self.login_url = "https://api.betfair.com/exchange/betting/json-rpc/v1"
        self.api_url = "https://api.betfair.com/exchange/betting/json-rpc/v1"
        self.account_url = "https://api.betfair.com/exchange/account/json-rpc/v1"
        
        # Session management
        self.session_token = None
        self.session_expires = None
        self.session = requests.Session()
        
        # Set up SSL context
        self.session.verify = certifi.where()
    
    def login(self) -> bool:
        """
        Authenticate with Betfair API using the official Exchange API.
        First tries interactive login, then falls back to certificate-based login.
        
        Returns:
            bool: True if login successful, False otherwise
        """
        # Try interactive login first
        if self._try_interactive_login():
            return True
        
        # If interactive login fails, try certificate-based login
        if self.cert_file and self.key_file:
            return self._try_certificate_login()
        
        logger.error("Both interactive and certificate login failed")
        return False
    
    def _try_interactive_login(self) -> bool:
        """Try interactive login method."""
        try:
            login_data = {
                "username": self.username,
                "password": self.password
            }
            
            headers = {
                "X-Application": self.app_key,
                "Content-Type": "application/x-www-form-urlencoded"
            }
            
            # Use the interactive login endpoint
            response = self.session.post(
                "https://identitysso.betfair.com/api/login",
                data=login_data,
                headers=headers
            )
            
            logger.info(f"Interactive login response status: {response.status_code}")
            
            if response.status_code == 200:
                try:
                    result = response.json()
                    if result.get("status") == "SUCCESS":
                        self.session_token = result.get("token")
                        self.session_expires = datetime.now() + timedelta(hours=4)
                        logger.info("Successfully authenticated with Betfair API (interactive)")
                        return True
                except json.JSONDecodeError:
                    # If we get HTML instead of JSON, interactive login is not available
                    logger.info("Interactive login not available, trying certificate login")
                    return False
            return False
            
        except Exception as e:
            logger.error(f"Interactive login error: {e}")
            return False
    
    def _try_certificate_login(self) -> bool:
        """Try certificate-based login method."""
        try:
            import requests
            from requests.adapters import HTTPAdapter
            from urllib3.util.retry import Retry
            
            # Check if certificate files exist
            if not os.path.exists(self.cert_file):
                logger.error(f"Certificate file not found: {self.cert_file}")
                return False
            if not os.path.exists(self.key_file):
                logger.error(f"Key file not found: {self.key_file}")
                return False
            
            logger.info(f"Using certificate file: {self.cert_file}")
            logger.info(f"Using key file: {self.key_file}")
            
            # Create a new session with certificate support
            cert_session = requests.Session()
            
            # Set up retry strategy
            retry_strategy = Retry(
                total=3,
                backoff_factor=1,
                status_forcelist=[429, 500, 502, 503, 504],
            )
            adapter = HTTPAdapter(max_retries=retry_strategy)
            cert_session.mount("https://", adapter)
            
            login_data = {
                "username": self.username,
                "password": self.password
            }
            
            headers = {
                "X-Application": self.app_key,
                "Content-Type": "application/x-www-form-urlencoded"
            }
            
            logger.info("Attempting certificate-based login...")
            
            # Use certificate-based login endpoint
            response = cert_session.post(
                "https://identitysso-cert.betfair.com/api/certlogin",
                data=login_data,
                headers=headers,
                cert=(self.cert_file, self.key_file),
                verify=True
            )
            
            logger.info(f"Certificate login response status: {response.status_code}")
            logger.info(f"Certificate login response headers: {dict(response.headers)}")
            
            if response.status_code == 200:
                try:
                    result = response.json()
                    logger.info(f"Certificate login response: {result}")
                    if result.get("loginStatus") == "SUCCESS":
                        self.session_token = result.get("sessionToken")
                        self.session_expires = datetime.now() + timedelta(hours=4)
                        logger.info("Successfully authenticated with Betfair API (certificate)")
                        return True
                    else:
                        logger.error(f"Certificate login failed: {result.get('error', 'Unknown error')}")
                        return False
                except json.JSONDecodeError as json_err:
                    logger.error(f"Invalid JSON response from certificate login: {json_err}")
                    logger.error(f"Response content: {response.text[:500]}...")
                    return False
            else:
                logger.error(f"Certificate login request failed with status code: {response.status_code}")
                logger.error(f"Response content: {response.text[:500]}...")
                return False
                
        except Exception as e:
            logger.error(f"Certificate login error: {e}")
            import traceback
            logger.error(f"Traceback: {traceback.format_exc()}")
            return False
    
    def is_session_valid(self) -> bool:
        """
        Check if current session is still valid.
        
        Returns:
            bool: True if session is valid, False otherwise
        """
        if not self.session_token or not self.session_expires:
            return False
        return datetime.now() < self.session_expires
    
    def ensure_authenticated(self) -> bool:
        """
        Ensure we have a valid session, re-authenticate if necessary.
        
        Returns:
            bool: True if authenticated, False otherwise
        """
        if not self.is_session_valid():
            return self.login()
        return True
    
    def _make_request(self, method: str, params: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Make a request to Betfair API.
        
        Args:
            method: API method name
            params: Method parameters
            
        Returns:
            Dict containing API response or None if failed
        """
        if not self.ensure_authenticated():
            logger.error("Failed to authenticate with Betfair API")
            return None
        
        headers = {
            "X-Application": self.app_key,
            "X-Authentication": self.session_token,
            "Content-Type": "application/json"
        }
        
        # Use JSON-RPC format for API calls
        payload = {
            "jsonrpc": "2.0",
            "method": method,
            "params": params,
            "id": 1
        }
        
        try:
            response = self.session.post(
                self.api_url,
                headers=headers,
                json=payload
            )
            
            if response.status_code == 200:
                try:
                    result = response.json()
                except json.JSONDecodeError as json_err:
                    logger.error(f"Invalid JSON response from Betfair API: {json_err}")
                    logger.error(f"Response content: {response.text[:500]}...")
                    return None
                
                # JSON-RPC API returns data in "result" field
                if "result" in result:
                    return result["result"]
                else:
                    logger.error(f"API error: {result.get('error', 'Unknown error')}")
                    logger.error(f"Full response: {result}")
                    return None
            else:
                logger.error(f"API request failed with status code: {response.status_code}")
                logger.error(f"Response content: {response.text[:500]}...")
                return None
                
        except Exception as e:
            logger.error(f"API request error: {e}")
            return None
    
    def get_account_funds(self) -> Optional[Dict[str, Any]]:
        """
        Get account balance and funds information.
        
        Returns:
            Dict containing account funds or None if failed
        """
        if not self.ensure_authenticated():
            logger.error("Failed to authenticate with Betfair API")
            return None
        headers = {
            "X-Application": self.app_key,
            "X-Authentication": self.session_token,
            "Content-Type": "application/json"
        }
        payload = {
            "jsonrpc": "2.0",
            "method": "AccountAPING/v1.0/getAccountFunds",
            "params": {},
            "id": 1
        }
        try:
            response = self.session.post(
                self.account_url,
                headers=headers,
                json=payload
            )
            if response.status_code == 200:
                try:
                    result = response.json()
                except json.JSONDecodeError as json_err:
                    logger.error(f"Invalid JSON response from Betfair Account API: {json_err}")
                    logger.error(f"Response content: {response.text[:500]}...")
                    return None
                if "result" in result:
                    return result["result"]
                else:
                    logger.error(f"Account API error: {result.get('error', 'Unknown error')}")
                    logger.error(f"Full response: {result}")
                    return None
            else:
                logger.error(f"Account API request failed with status code: {response.status_code}")
                logger.error(f"Response content: {response.text[:500]}...")
                return None
        except Exception as e:
            logger.error(f"Account API request error: {e}")
            return None
    
    def get_race_cards(self, event_ids: List[str]) -> Optional[List[Dict[str, Any]]]:
        """
        Get race card information for specified events.
        
        Args:
            event_ids: List of event IDs
            
        Returns:
            List of race cards or None if failed
        """
        params = {
            "filter": {
                "eventIds": event_ids
            },
            "maxResults": 1000
        }
        return self._make_request("SportsAPING/v1.0/listRaceDetails", params)
    
    def get_market_catalogue(self, event_type_ids: List[str] = None, market_type_codes: List[str] = None, text_query: str = None) -> Optional[List[Dict[str, Any]]]:
        """
        Get market catalogue for specified criteria.
        
        Args:
            event_type_ids: List of event type IDs (e.g., ["7"] for horse racing)
            market_type_codes: List of market type codes (e.g., ["WIN", "PLACE"])
            text_query: Text to search for in event names (e.g., "Ascot", "Newmarket")
            
        Returns:
            List of markets or None if failed
        """
        filter_dict = {}
        if event_type_ids:
            filter_dict["eventTypeIds"] = event_type_ids
        if market_type_codes:
            filter_dict["marketTypeCodes"] = market_type_codes
        if text_query:
            filter_dict["textQuery"] = text_query
        
        params = {
            "filter": filter_dict,
            "maxResults": 1000,
            "marketProjection": ["EVENT", "EVENT_TYPE", "MARKET_START_TIME", "RUNNER_DESCRIPTION"]
        }
        return self._make_request("SportsAPING/v1.0/listMarketCatalogue", params)
    
    def get_market_book(self, market_ids: List[str], price_projection: Dict[str, Any] = None) -> Optional[List[Dict[str, Any]]]:
        """
        Get market book with current odds and availability.
        
        Args:
            market_ids: List of market IDs
            price_projection: Price projection parameters
            
        Returns:
            List of market books or None if failed
        """
        params = {
            "marketIds": market_ids,
            "priceProjection": price_projection or {"priceData": ["EX_BEST_OFFERS"]},
            "orderProjection": "ALL",
            "matchProjection": "ROLLED_UP_BY_PRICE"
        }
        return self._make_request("SportsAPING/v1.0/listMarketBook", params)
    
    def place_bet(self, market_id: str, selection_id: int, handicap: float, side: str, 
                  order_type: str, price: float, size: float, persistence_type: str = "LAPSE") -> Optional[Dict[str, Any]]:
        """
        Place a bet on Betfair.
        
        Args:
            market_id: Market ID
            selection_id: Selection ID (runner ID)
            handicap: Handicap value
            side: "BACK" or "LAY"
            order_type: "LIMIT" or "MARKET_ON_CLOSE"
            price: Price (odds)
            size: Stake size
            persistence_type: "LAPSE", "PERSIST", or "MARKET_ON_CLOSE"
            
        Returns:
            Dict containing bet placement result or None if failed
        """
        instructions = [{
            "selectionId": selection_id,
            "handicap": handicap,
            "side": side,
            "orderType": order_type,
            "limitOrder": {
                "price": price,
                "size": size,
                "persistenceType": persistence_type
            }
        }]
        
        params = {
            "marketId": market_id,
            "instructions": instructions
        }
        
        return self._make_request("SportsAPING/v1.0/placeOrders", params)
    
    def get_current_orders(self, market_ids: List[str] = None) -> Optional[Dict[str, Any]]:
        """
        Get current open orders.
        
        Args:
            market_ids: List of market IDs to filter by (optional)
            
        Returns:
            Dict containing current orders or None if failed
        """
        params = {}
        if market_ids:
            params["marketIds"] = market_ids
        
        return self._make_request("SportsAPING/v1.0/listCurrentOrders", params)
    
    def cancel_orders(self, market_id: str, bet_ids: List[str]) -> Optional[Dict[str, Any]]:
        """
        Cancel specified orders.
        
        Args:
            market_id: Market ID
            bet_ids: List of bet IDs to cancel
            
        Returns:
            Dict containing cancellation result or None if failed
        """
        instructions = [{
            "betId": bet_id,
            "sizeReduction": None
        } for bet_id in bet_ids]
        
        params = {
            "marketId": market_id,
            "instructions": instructions
        }
        
        return self._make_request("SportsAPING/v1.0/cancelOrders", params)
    
    def get_race_results(self, market_ids: List[str]) -> Optional[List[Dict[str, Any]]]:
        """
        Get race results for specified markets.
        
        Args:
            market_ids: List of market IDs
            
        Returns:
            List of race results or None if failed
        """
        params = {
            "marketIds": market_ids
        }
        return self._make_request("SportsAPING/v1.0/listMarketBook", params)

# Example usage and configuration
def create_betfair_client(settings: Dict[str, str]) -> Optional[BetfairAPI]:
    """
    Create a Betfair API client from settings.
    
    Args:
        settings: Dictionary containing Betfair credentials
        
    Returns:
        BetfairAPI instance or None if creation failed
    """
    try:
        username = settings.get("betfair_username")
        password = settings.get("betfair_password")
        app_key = settings.get("betfair_app_key")
        cert_file = settings.get("betfair_cert_file")
        key_file = settings.get("betfair_key_file")
        
        logger.info(f"Creating Betfair client with settings:")
        logger.info(f"  Username: {username}")
        logger.info(f"  App Key: {app_key}")
        logger.info(f"  Cert File: {cert_file}")
        logger.info(f"  Key File: {key_file}")
        
        if not all([username, password, app_key]):
            logger.error("Missing required Betfair credentials")
            logger.error(f"Available settings keys: {list(settings.keys())}")
            return None
        
        client = BetfairAPI(
            username=username,
            password=password,
            app_key=app_key,
            cert_file=cert_file,
            key_file=key_file
        )
        
        # Test authentication
        if client.login():
            return client
        else:
            logger.error("Failed to authenticate with Betfair API")
            return None
            
    except Exception as e:
        logger.error(f"Failed to create Betfair client: {e}")
        import traceback
        logger.error(f"Traceback: {traceback.format_exc()}")
        return None

# Utility functions for common operations
def get_horse_racing_markets(api: BetfairAPI, event_ids: List[str] = None) -> Optional[List[Dict[str, Any]]]:
    """
    Get horse racing markets for today.
    
    Args:
        api: BetfairAPI instance
        event_ids: Optional list of specific event IDs
        
    Returns:
        List of horse racing markets or None if failed
    """
    # Get horse racing event type ID (7)
    markets = api.get_market_catalogue(
        event_type_ids=["7"],
        market_type_codes=["WIN", "PLACE", "EACH_WAY"]
    )
    
    if not markets:
        return None
    
    # Filter by event IDs if provided
    if event_ids:
        markets = [m for m in markets if m.get("event", {}).get("id") in event_ids]
    
    return markets

def get_race_odds(api: BetfairAPI, market_id: str) -> Optional[Dict[str, Any]]:
    """
    Get current odds for a specific race market.
    
    Args:
        api: BetfairAPI instance
        market_id: Market ID
        
    Returns:
        Market book with current odds or None if failed
    """
    market_books = api.get_market_book([market_id])
    if market_books and len(market_books) > 0:
        return market_books[0]
    return None

def get_odds_and_liquidity_for_tips(api: BetfairAPI, tips: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Get odds and liquidity for a list of tips.
    
    Args:
        api: BetfairAPI instance
        tips: List of tip dictionaries with bet_title, event_name, etc.
        
    Returns:
        List of tips with odds and liquidity information added
    """
    if not api or not api.is_session_valid():
        logger.error("Betfair API not authenticated")
        return []
    
    try:
        # Get horse racing markets for today - try different regions
        all_markets = []
        
        # Try UK/Ireland markets first (most likely for our tips)
        uk_markets = api.get_market_catalogue(
            event_type_ids=["7"],  # Horse racing
            market_type_codes=["WIN", "PLACE", "EACH_WAY"],
            # Add time filter for today's races
        )
        if uk_markets:
            all_markets.extend(uk_markets)
            logger.info(f"Found {len(uk_markets)} UK/Ireland horse racing markets")
        
        # Also try other regions if we don't have enough matches
        if len(all_markets) < 50:  # If we have fewer than 50 markets, try other regions
            other_markets = api.get_market_catalogue(
                event_type_ids=["7"],  # Horse racing
                market_type_codes=["WIN", "PLACE", "EACH_WAY"]
            )
            if other_markets:
                # Filter out duplicates
                existing_ids = {m['marketId'] for m in all_markets}
                new_markets = [m for m in other_markets if m['marketId'] not in existing_ids]
                all_markets.extend(new_markets)
                logger.info(f"Added {len(new_markets)} additional horse racing markets")
        
        if not all_markets:
            logger.warning("No horse racing markets found")
            return []
        
        logger.info(f"Processing {len(tips)} tips against {len(all_markets)} markets")
        
        # Process each tip
        results = []
        for tip in tips:
            tip_with_odds = tip.copy()
            tip_with_odds['betfair_odds'] = None
            tip_with_odds['betfair_liquidity'] = 0
            tip_with_odds['betfair_market_id'] = None
            tip_with_odds['betfair_selection_id'] = None
            tip_with_odds['betfair_runner_name'] = None
            tip_with_odds['betfair_event_name'] = None
            tip_with_odds['betfair_market_name'] = None
            
            # Try to find matching market and runner using location/date/horse matching (ignore time)
            try:
                best_match = find_market_by_location_date_horse(tip, all_markets)
            except Exception:
                # Fallback to previous flexible matching
                best_match = find_flexible_market_match(tip, all_markets)
            if best_match:
                logger.info(f"Found match for '{tip['bet_title']}': {best_match['runner_name']} in {best_match['event_name']}")
                # Get current odds for the selection
                market_book = api.get_market_book([best_match['market_id']])
                if market_book and len(market_book) > 0:
                    # Check if each-way betting is available for this market
                    event_id = best_match.get('event_id')
                    each_way_available = False
                    if event_id:
                        each_way_available = check_each_way_availability(api, best_match['market_id'], event_id)
                    
                    # Pass actual market type from the match to check availability
                    actual_market_type = best_match.get('market_type', 'WIN')
                    odds_info = extract_odds_from_market_book(market_book[0], best_match['selection_id'], actual_market_type)
                    if odds_info:
                        # Add each-way availability info
                        odds_info['each_way_available'] = each_way_available
                        tip_with_odds.update(odds_info)
                        tip_with_odds['betfair_market_id'] = best_match['market_id']
                        tip_with_odds['betfair_selection_id'] = best_match['selection_id']
                        tip_with_odds['betfair_runner_name'] = best_match['runner_name']
                        tip_with_odds['betfair_event_name'] = best_match['event_name']
                        tip_with_odds['betfair_market_name'] = best_match['market_name']
                    else:
                        # Market not available for this bet type
                        tip_with_odds['betfair_odds'] = 'N/A'
                        tip_with_odds['betfair_liquidity'] = 0
                        tip_with_odds['betfair_status'] = 'NOT_AVAILABLE'
                        tip_with_odds['betfair_market_id'] = best_match['market_id']
                        tip_with_odds['betfair_selection_id'] = best_match['selection_id']
                        tip_with_odds['betfair_runner_name'] = best_match['runner_name']
                        tip_with_odds['betfair_event_name'] = best_match['event_name']
                        tip_with_odds['betfair_market_name'] = best_match['market_name']
            else:
                logger.info(f"No match found for '{tip['bet_title']}'")
            
            results.append(tip_with_odds)
        
        return results
        
    except Exception as e:
        logger.error(f"Error getting odds and liquidity for tips: {e}")
        return []

def find_flexible_market_match(tip: Dict[str, Any], markets: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """
    Find the best matching market and runner for a tip using flexible matching.
    This function:
    1. Extracts racecourse and time from tip
    2. Finds all races for that racecourse on the target date
    3. Matches by last 2 digits of time (e.g., 08 matches 11:08, 12:08, 13:08)
    4. Falls back to original matching if flexible matching fails
    """
    tip_title = (tip.get('bet_title') or '').lower()
    tip_event = (tip.get('event_name') or '').lower()
    tip_market_type = tip.get('market_type', '').upper()
    
    # Extract racecourse and time from bet title
    import re
    time_match = re.search(r'\((\d{1,2}\s+\w+\s+\d{4}\s+\d{1,2}:\d{2})\)', tip_title)
    if not time_match:
        # Fall back to original matching if we can't extract time
        return find_best_market_match(tip, markets)
    
    time_str = time_match.group(1)  # "03 Oct 2025 12:08"
    tip_racecourse = None
    tip_time_minutes = None
    
    # Extract racecourse from bet title
    if ' - ' in tip_title:
        parts = tip_title.split(' - ')
        if len(parts) >= 2:
            location_part = parts[1]
            location_part = re.sub(r'\s*\(\d+\s+\w+\s+\d{4}\s+\d{1,2}:\d{2}\)', '', location_part)
            tip_racecourse = location_part.strip().lower()
    
    # Extract time minutes (last 2 digits)
    time_parts = time_str.split()
    if len(time_parts) >= 4:
        time_part = time_parts[-1]  # "12:08"
        if ':' in time_part:
            tip_time_minutes = time_part.split(':')[1]  # "08"
    
    if not tip_racecourse or not tip_time_minutes:
        # Fall back to original matching if we can't extract racecourse or time
        return find_best_market_match(tip, markets)
    
    logger.info(f"Flexible matching for '{tip_title}': racecourse='{tip_racecourse}', time_minutes='{tip_time_minutes}'")
    
    # Find all markets for this racecourse with country validation
    racecourse_markets = []
    for market in markets:
        market_name = market.get('marketName', '').lower()
        event_name = market.get('event', {}).get('name', '').lower()
        event_country = market.get('event', {}).get('countryCode', '').upper()
        
        # Check if this market is for our racecourse with proper country matching
        is_racecourse_match = False
        
        # First, check for country-specific validation BEFORE matching racecourse names
        # For Ascot, prioritize UK/Ireland and reject New Zealand
        if 'ascot' in tip_racecourse:
            # Reject if it's clearly New Zealand
            if event_country in ['NZL', 'NZ'] or 'nzl' in event_name or 'new zealand' in event_name or 'ascot park' in event_name.lower():
                is_racecourse_match = False
            # Only match if it's UK/Ireland or if country is not specified (but not NZ)
            elif event_country in ['GB', 'IE'] or 'uk' in event_name or 'ireland' in event_name or 'england' in event_name or event_country == '':
                # Now check for racecourse name match
                if tip_racecourse in event_name or tip_racecourse in market_name:
                    is_racecourse_match = True
                else:
                    # Check for variations (spaces, hyphens)
                    racecourse_variations = [
                        tip_racecourse,
                        tip_racecourse.replace(' ', '-'),
                        tip_racecourse.replace('-', ' '),
                        tip_racecourse.replace(' ', '')
                    ]
                    
                    for variation in racecourse_variations:
                        if variation in event_name or variation in market_name:
                            is_racecourse_match = True
                            break
        else:
            # For other racecourses, use the original logic
            if tip_racecourse in event_name or tip_racecourse in market_name:
                is_racecourse_match = True
            else:
                # Check for variations (spaces, hyphens)
                racecourse_variations = [
                    tip_racecourse,
                    tip_racecourse.replace(' ', '-'),
                    tip_racecourse.replace('-', ' '),
                    tip_racecourse.replace(' ', '')
                ]
                
                for variation in racecourse_variations:
                    if variation in event_name or variation in market_name:
                        is_racecourse_match = True
                        break
            
            # Additional country-specific validation for other UK racecourses
            if is_racecourse_match and tip_racecourse in ['newmarket', 'cheltenham', 'aintree', 'epsom', 'york', 'doncaster', 'goodwood']:
                if event_country not in ['GB', 'IE'] and event_country != '':
                    is_racecourse_match = False
        
        if is_racecourse_match:
            racecourse_markets.append(market)
    
    logger.info(f"Found {len(racecourse_markets)} markets for racecourse '{tip_racecourse}'")
    
    if not racecourse_markets:
        # Fall back to original matching if no racecourse-specific markets found
        return find_best_market_match(tip, markets)
    
    # Extract horse name from tip title (everything before the first " - ")
    if ' - ' in tip_title:
        horse_name = tip_title.split(' - ')[0].strip()
    else:
        # Fallback: take first word or two
        tip_words = tip_title.split()
        horse_name = ' '.join(tip_words[:2]) if len(tip_words) >= 2 else tip_title
    
    best_match = None
    best_score = 0
    
    # Try to match by time (last 2 digits) and horse name
    for market in racecourse_markets:
        market_name = market.get('marketName', '').lower()
        event_name = market.get('event', {}).get('name', '').lower()
        
        # Check if market type matches using the actual marketType field from API
        if tip_market_type:
            market_type_code = market.get('marketType', '').upper()
            
            # For EACH_WAY tips, allow EACH_WAY or WIN markets
            if tip_market_type == 'EACH_WAY':
                if market_type_code not in ['EACH_WAY', 'WIN']:
                    continue
            # For WIN tips, only allow WIN markets
            elif tip_market_type == 'WIN':
                if market_type_code not in ['WIN']:
                    continue
        
        # Check if time matches (last 2 digits or full time)
        time_match_score = 0
        
        # Try to extract time from event name or market name
        event_time_match = re.search(r'(\d{1,2}:\d{2})', event_name)
        market_time_match = re.search(r'(\d{1,2}:\d{2})', market_name)
        
        if event_time_match:
            event_time = event_time_match.group(1)
            event_minutes = event_time.split(':')[1]
            if tip_time_minutes == event_minutes:
                time_match_score = 20  # High score for time match
        elif market_time_match:
            market_time = market_time_match.group(1)
            market_minutes = market_time.split(':')[1]
            if tip_time_minutes == market_minutes:
                time_match_score = 20  # High score for time match
        elif tip_time_minutes in event_name or tip_time_minutes in market_name:
            time_match_score = 15  # Lower score for partial match
        
        # Find the best matching runner in this market
        runners = market.get('runners', [])
        horse_found_in_race = False
        
        for runner in runners:
            runner_name = runner.get('runnerName', '').lower()
            runner_score = calculate_runner_match_score(horse_name, runner_name)
            
            # Only log if we found a match to reduce terminal output
            if runner_score > 0:
                logger.info(f"Found horse match: '{runner_name}' for '{horse_name}' (score: {runner_score})")
            
            # If we found a horse match, mark that the horse is in this race
            if runner_score > 0:
                horse_found_in_race = True
            
            total_score = time_match_score + runner_score
            if total_score > best_score:
                best_score = total_score
                best_match = {
                    'market_id': market['marketId'],
                    'selection_id': runner['selectionId'],
                    'runner_name': runner['runnerName'],
                    'market_name': market['marketName'],
                    'event_name': market['event']['name'],
                    'market_type': market.get('marketType', 'WIN'),  # Include actual market type from API
                    'event_id': market.get('event', {}).get('id')  # Include event ID for each-way checking
                }
                logger.info(f"New best match: {runner['runnerName']} in {market['event']['name']} (score: {total_score})")
                # CRITICAL: Stop checking other markets once we find a good match
                # This prevents multiple tips from getting the same market/selection
                break
        
        # CRITICAL: Only accept this market if the horse is actually racing in it
        if not horse_found_in_race:
            continue
        
        # If we found a good match with the horse in the race, stop looking at other markets
        if best_match and horse_found_in_race:
            break
    
    if best_match:
        logger.info(f"Flexible matching found: {best_match['runner_name']} in {best_match['event_name']} (score: {best_score})")
        return best_match
    else:
        # Try WIN market fallback if EACH_WAY was requested but not found
        if tip_market_type == 'EACH_WAY':
            logger.info("EACH_WAY market not found, trying WIN market fallback...")
            # Try to find WIN market for the same horse
            for market in racecourse_markets:
                market_name = market.get('marketName', '').lower()
                event_name = market.get('event', {}).get('name', '').lower()
                
                # Look for WIN markets (not EACH_WAY only)
                if 'each_way' in market_name and 'win' not in market_name:
                    continue  # Skip EACH_WAY only markets
                
                # Check if time matches
                time_match_score = 0
                event_time_match = re.search(r'(\d{1,2}:\d{2})', event_name)
                market_time_match = re.search(r'(\d{1,2}:\d{2})', market_name)
                
                if event_time_match:
                    event_time = event_time_match.group(1)
                    event_minutes = event_time.split(':')[1]
                    if tip_time_minutes == event_minutes:
                        time_match_score = 20
                elif market_time_match:
                    market_time = market_time_match.group(1)
                    market_minutes = market_time.split(':')[1]
                    if tip_time_minutes == market_minutes:
                        time_match_score = 20
                elif tip_time_minutes in event_name or tip_time_minutes in market_name:
                    time_match_score = 15
                
                # Find the horse in this market
                runners = market.get('runners', [])
                for runner in runners:
                    runner_name = runner.get('runnerName', '').lower()
                    runner_score = calculate_runner_match_score(horse_name, runner_name)
                    
                    if runner_score > 0:
                        total_score = time_match_score + runner_score
                        if total_score > best_score:
                            best_score = total_score
                            best_match = {
                                'market_id': market['marketId'],
                                'selection_id': runner['selectionId'],
                                'runner_name': runner['runnerName'],
                                'market_name': market['marketName'],
                                'event_name': market['event']['name'],
                                'market_type': market.get('marketType', 'WIN'),  # Include actual market type from API
                                'event_id': market.get('event', {}).get('id'),  # Include event ID for each-way checking
                                'market_type_fallback': 'WIN'  # Mark as WIN fallback
                            }
                            logger.info(f"WIN fallback match: {runner['runnerName']} in {market['event']['name']} (score: {total_score})")
            
            if best_match:
                logger.info(f"WIN fallback found: {best_match['runner_name']} in {best_match['event_name']} (score: {best_score})")
                return best_match
        
        logger.info("Flexible matching failed - no suitable market found")
        return None

def find_market_by_location_date_horse(tip: Dict[str, Any], markets: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """
    Find a market by matching only location (racecourse), date, and horse name.
    Time is ignored. Prefer a market type that supports the requested bet type
    (EACH_WAY prefers EACH_WAY market if available, otherwise WIN; WIN can use
    WIN or EACH_WAY markets).

    Args:
        tip: Dict with keys bet_title, market_type, etc.
        markets: Market catalogue list

    Returns:
        Match dict or None
    """
    import re
    from datetime import datetime as _dt

    tip_title = (tip.get('bet_title') or '').lower()
    tip_market_type = (tip.get('market_type') or 'WIN').upper()

    # Extract horse name from tip title (before " - ")
    if ' - ' in tip_title:
        horse_name = tip_title.split(' - ')[0].strip()
    else:
        words = tip_title.split()
        horse_name = ' '.join(words[:2]) if len(words) >= 2 else tip_title

    # Extract racecourse from tip title (after " - " and before date)
    tip_racecourse = None
    if ' - ' in tip_title:
        parts = tip_title.split(' - ')
        if len(parts) >= 2:
            location_part = parts[1]
            location_part = re.sub(r'\s*\(\d+\s+\w+\s+\d{4}(?:\s+\d{1,2}:\d{2})?\)', '', location_part)
            tip_racecourse = location_part.strip().lower()

    # Extract date (ignore time) e.g., "(07 Oct 2025 17:35)" or "(07 Oct 2025)"
    date_match = re.search(r'\((\d{1,2}\s+\w+\s+\d{4})', tip_title)
    if not tip_racecourse or not date_match:
        return None
    tip_date_str = date_match.group(1)  # e.g., "07 Oct 2025"
    try:
        tip_date = _dt.strptime(tip_date_str, "%d %b %Y").date()
    except Exception:
        return None

    # Helper to test racecourse name flexibly
    def is_racecourse_match(name: str, racecourse: str) -> bool:
        if not name or not racecourse:
            return False
        name_l = name.lower()
        variations = [
            racecourse,
            racecourse.replace(' ', '-'),
            racecourse.replace('-', ' '),
            racecourse.replace(' ', '')
        ]
        return any(v in name_l for v in variations)

    # Pass 1: filter by racecourse and date
    candidates: List[Dict[str, Any]] = []
    for market in markets:
        event = market.get('event', {})
        event_name = (event.get('name') or '').lower()
        market_name = (market.get('marketName') or '').lower()
        market_start_time = market.get('marketStartTime') or ''

        if not (is_racecourse_match(event_name, tip_racecourse) or is_racecourse_match(market_name, tip_racecourse)):
            continue

        # Compare dates via ISO marketStartTime
        iso_date_matches = False
        try:
            market_dt = _dt.fromisoformat(market_start_time.replace('Z', '+00:00'))
            iso_date_matches = (market_dt.date() == tip_date)
        except Exception:
            iso_date_matches = False

        # Fallback: textual month/day check in event name if ISO fails
        if not iso_date_matches:
            day_str = str(int(tip_date_str.split()[0]))  # "7" from "07"
            month_str = tip_date_str.split()[1].lower()  # "oct"
            if not (day_str in event_name and month_str in event_name):
                continue

        candidates.append(market)

    if candidates:
        logger.info(f"Found matching racecourse and date: racecourse='{tip_racecourse}', date='{tip_date_str}'")
    else:
        logger.info(f"Failed to find matching racecourse and date: racecourse='{tip_racecourse}', date='{tip_date_str}'")
        return None

    # Pass 2: find the horse in candidates, prefer correct market type
    preferred_match: Optional[Dict[str, Any]] = None
    fallback_match: Optional[Dict[str, Any]] = None
    found_horse_in_any_race = False

    for market in candidates:
        market_type_code = (market.get('marketType') or '').upper()
        runners = market.get('runners', [])
        for runner in runners:
            runner_name = (runner.get('runnerName') or '').lower()
            if calculate_runner_match_score(horse_name, runner_name) > 0:
                found_horse_in_any_race = True
                match_info = {
                    'market_id': market['marketId'],
                    'selection_id': runner['selectionId'],
                    'runner_name': runner['runnerName'],
                    'market_name': market.get('marketName'),
                    'event_name': market.get('event', {}).get('name'),
                    'market_type': market_type_code or 'WIN',
                    'event_id': market.get('event', {}).get('id'),
                }
                # Choose according to tip type
                if tip_market_type == 'EACH_WAY':
                    if market_type_code == 'EACH_WAY':
                        logger.info("Found race containing horse")
                        logger.info("Found matching bet type")
                        return match_info
                    # store WIN as fallback if EACH_WAY not found yet
                    if fallback_match is None and market_type_code in ['WIN', '']:
                        fallback_match = match_info
                else:  # WIN tip
                    # Prefer WIN market, but EACH_WAY is acceptable
                    if market_type_code in ['WIN', '']:
                        logger.info("Found race containing horse")
                        logger.info("Found matching bet type")
                        return match_info
                    if preferred_match is None and market_type_code == 'EACH_WAY':
                        preferred_match = match_info

    if not found_horse_in_any_race:
        logger.info("Didn't find race containing horse")
        return None

    # Return fallback according to tip type
    if tip_market_type == 'EACH_WAY' and fallback_match:
        logger.info("Found race containing horse")
        logger.info("Didn't find matching bet type")
        return fallback_match
    if tip_market_type == 'WIN' and preferred_match:
        logger.info("Found race containing horse")
        logger.info("Didn't find matching bet type")
        return preferred_match

    return None

def find_best_market_match(tip: Dict[str, Any], markets: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """
    Find the best matching market and runner for a tip.
    
    Args:
        tip: Tip dictionary with bet_title, event_name, etc.
        markets: List of available markets
        
    Returns:
        Dictionary with market_id, selection_id, runner_name or None
    """
    tip_title = (tip.get('bet_title') or '').lower()
    tip_event = (tip.get('event_name') or '').lower()
    tip_market_type = tip.get('market_type', '').upper()
    
    best_match = None
    best_score = 0
    
    # Extract horse name from tip title (everything before the first " - ")
    if ' - ' in tip_title:
        horse_name = tip_title.split(' - ')[0].strip()
    else:
        # Fallback: take first word or two
        tip_words = tip_title.split()
        horse_name = ' '.join(tip_words[:2]) if len(tip_words) >= 2 else tip_title
    
    # Extract racecourse from tip title or event name
    racecourse_keywords = ['ascot', 'newmarket', 'saint cloud', 'cheltenham', 'aintree', 'epsom', 'york', 'doncaster', 'goodwood', 'haydock', 'kempton', 'lingfield', 'southwell', 'wolverhampton', 'leicester', 'nottingham', 'redcar', 'ripon', 'carlisle', 'beverley', 'catterick', 'pontefract', 'thirsk', 'newcastle', 'southwell', 'windsor', 'sandown', 'newbury', 'brighton', 'bath', 'chepstow', 'fakenham', 'fontwell', 'hereford', 'huntingdon', 'ludlow', 'market rasen', 'newton abbot', 'perth', 'plumpton', 'sedgefield', 'stratford', 'taunton', 'towcester', 'uttoxeter', 'warwick', 'wetherby', 'wincanton', 'worcester']
    
    tip_racecourse = None
    for keyword in racecourse_keywords:
        if keyword in tip_title or keyword in tip_event:
            tip_racecourse = keyword
            break
    
    for market in markets:
        market_name = market.get('marketName', '').lower()
        event_name = market.get('event', {}).get('name', '').lower()
        
        # Check if market type matches the tip's market type
        if tip_market_type:
            market_type_code = market.get('marketType', '').upper()
            if tip_market_type == 'EACH_WAY' and market_type_code != 'EACH_WAY':
                continue
            elif tip_market_type == 'WIN' and market_type_code != 'WIN':
                continue
        
        # Check if this market could match our tip
        market_score = calculate_market_match_score(tip_title, tip_event, market_name, event_name, tip_racecourse)
        
        if market_score > 0:  # Only consider markets with some match
            # Find the best matching runner in this market
            runners = market.get('runners', [])
            horse_found_in_race = False
            
            for runner in runners:
                runner_name = runner.get('runnerName', '').lower()
                runner_score = calculate_runner_match_score(horse_name, runner_name)
                
                # If we found a horse match, mark that the horse is in this race
                if runner_score > 0:
                    horse_found_in_race = True
                
                total_score = market_score + runner_score
                if total_score > best_score:
                    best_score = total_score
                    best_match = {
                        'market_id': market['marketId'],
                        'selection_id': runner['selectionId'],
                        'runner_name': runner['runnerName'],
                        'market_name': market['marketName'],
                        'event_name': market['event']['name']
                    }
            
            # CRITICAL: Only accept this market if the horse is actually racing in it
            if not horse_found_in_race:
                logger.info(f"Horse '{horse_name}' not found in race at {market['event']['name']}, rejecting this market")
                continue
    
    return best_match

def calculate_market_match_score(tip_title: str, tip_event: str, market_name: str, event_name: str, tip_racecourse: str = None) -> int:
    """Calculate how well a market matches a tip."""
    score = 0
    
    # Extract location from bet title (e.g., "Romeo At - Saint Cloud (03 Oct 2025 12:08)")
    tip_location = None
    if ' - ' in tip_title:
        parts = tip_title.split(' - ')
        if len(parts) >= 2:
            # Extract location from the second part before the date/time
            location_part = parts[1]
            # Remove date/time pattern like "(03 Oct 2025 12:08)"
            import re
            location_part = re.sub(r'\s*\(\d+\s+\w+\s+\d{4}\s+\d{1,2}:\d{2}\)', '', location_part)
            tip_location = location_part.strip().lower()
    
    # CRITICAL: Location must match between bet title and event
    if tip_location and tip_racecourse:
        # Both locations must match exactly (case insensitive)
        if tip_location == tip_racecourse.lower():
            score += 30  # High score for exact location match
        else:
            # If locations don't match, this is not a valid match
            return 0  # Return 0 to reject this market
    elif tip_racecourse and tip_racecourse in event_name:
        score += 20
    elif tip_racecourse and tip_racecourse in market_name:
        score += 15
    
    # Event name matching
    if tip_event and tip_event in event_name:
        score += 10
    elif tip_event and tip_event in market_name:
        score += 8
    
    # Date matching (if we can extract date from tip)
    if 'oct' in tip_title.lower() and 'oct' in event_name.lower():
        score += 5
    if '2025' in tip_title.lower() and '2025' in event_name.lower():
        score += 3
    
    # Market name matching
    if any(word in market_name for word in tip_title.split() if len(word) > 3):
        score += 5
    
    return score

def calculate_runner_match_score(horse_name: str, runner_name: str) -> int:
    """Calculate how well a runner matches a tip. Only accept exact matches."""
    if not horse_name or not runner_name:
        return 0
    
    # Only accept exact matches for horse names
    if horse_name.lower().strip() == runner_name.lower().strip():
        return 20
    
    # For multi-word horse names, check if all words match (in any order)
    horse_words = [word.strip().lower() for word in horse_name.split() if word.strip()]
    runner_words = [word.strip().lower() for word in runner_name.split() if word.strip()]
    
    if not horse_words or not runner_words:
        return 0
    
    # All horse words must be present in runner name
    if all(horse_word in runner_words for horse_word in horse_words):
        return 20
    
    # No partial matches accepted - return 0 for any non-exact match
    return 0

def check_each_way_availability(api: BetfairAPI, market_id: str, event_id: str = None) -> bool:
    """
    Check if each-way betting is available for a specific market.
    
    Each-way betting is available if there's an EACH_WAY market for the same event.
    
    Args:
        api: BetfairAPI instance
        market_id: Market ID to check
        event_id: Event ID (if known, to avoid extra API call)
        
    Returns:
        True if each-way betting is available, False otherwise
    """
    try:
        # First check if the current market is already an EACH_WAY market
        markets = api.get_market_catalogue(
            event_type_ids=["7"],  # Horse racing
            market_type_codes=["EACH_WAY"]
        )
        
        if not markets:
            return False
        
        # Check if the current market_id is an EACH_WAY market
        for market in markets:
            if market.get('marketId') == market_id:
                logger.info(f"Market {market_id} is already an EACH_WAY market")
                return True
        
        # If we have an event_id, check for EACH_WAY markets for that specific event
        if event_id:
            for market in markets:
                if market.get('event', {}).get('id') == event_id:
                    logger.info(f"Found EACH_WAY market for event {event_id}: {market.get('marketName')}")
                    return True
            logger.info(f"No EACH_WAY market found for event {event_id}")
            return False
        
        # If no event_id provided, we can't determine availability
        logger.warning(f"No event_id provided for market {market_id}, cannot check each-way availability")
        return False
        
    except Exception as e:
        logger.error(f"Error checking each-way availability for market {market_id}: {e}")
        return False


def extract_odds_from_market_book(market_book: Dict[str, Any], selection_id: int, market_type: str = None) -> Optional[Dict[str, Any]]:
    """
    Extract odds and liquidity information from a market book for a specific selection.
    
    Args:
        market_book: Market book data from Betfair API
        selection_id: Selection ID to find odds for
        market_type: Type of market (WIN, EACH_WAY, etc.) to check availability
        
    Returns:
        Dictionary with odds and liquidity info or None if not available
    """
    try:
        runners = market_book.get('runners', [])
        market_name = market_book.get('marketName', '').upper()
        
        # Check if the market type is available
        # Note: EACH_WAY bets can be placed on WIN markets, so we don't need to reject WIN markets for EACH_WAY bets
        if market_type:
            if market_type.upper() == 'WIN' and 'EACH_WAY' in market_name and 'WIN' not in market_name:
                # This is an EACH_WAY only market, reject for WIN bets
                logger.info(f"WIN market not available for EACH_WAY only market: {market_name}")
                return None
            # For EACH_WAY bets, we can use WIN markets (they support each-way betting)
            # For WIN bets, we can use any market type
        
        for runner in runners:
            if runner.get('selectionId') == selection_id:
                # Check if runner is available for betting
                runner_status = runner.get('status', 'ACTIVE')
                if runner_status not in ['ACTIVE', 'SUSPENDED']:
                    logger.info(f"Runner {selection_id} not available for betting (status: {runner_status})")
                    return None
                
                # Get best back odds
                ex_data = runner.get('ex', {})
                available_to_back = ex_data.get('availableToBack', [])
                
                best_back_odds = 0
                total_liquidity = 0
                
                if available_to_back:
                    best_back_odds = available_to_back[0].get('price', 0)
                    total_liquidity = sum(back.get('size', 0) for back in available_to_back)
                
                # Check liquidity but don't reject - just add a note
                liquidity_note = None
                if total_liquidity < 10:
                    logger.info(f"Low liquidity for runner {selection_id}: {total_liquidity}")
                    liquidity_note = f"Low liquidity: £{total_liquidity:.2f}"
                
                result = {
                    'betfair_odds': best_back_odds,
                    'betfair_liquidity': total_liquidity,
                    'betfair_status': runner_status,
                    'market_available': True
                }
                
                # Add liquidity note if low
                if liquidity_note:
                    result['betfair_note'] = liquidity_note
                
                # Add market type information
                if market_type:
                    result['betfair_market_type'] = market_type
                    # Check if the market type supports the requested bet type
                    if market_type.upper() == 'WIN' and 'EACH_WAY' in market_name and 'WIN' not in market_name:
                        # This is an EACH_WAY-only market, but we're looking for WIN
                        if liquidity_note:
                            result['betfair_note'] = f"{liquidity_note}; Each way market available"
                        else:
                            result['betfair_note'] = 'Each way market available'
                    # Note: WIN markets support EACH_WAY betting, so no need to show "No each way available" for EACH_WAY tips on WIN markets
                
                # Add each-way availability information if available
                if 'each_way_available' in result:
                    each_way_available = result['each_way_available']
                    if not each_way_available and market_type and market_type.upper() == 'EACH_WAY':
                        # EACH_WAY tip but no each-way market available
                        if liquidity_note:
                            result['betfair_note'] = f"{liquidity_note}; No each way market available"
                        else:
                            result['betfair_note'] = 'No each way market available'
                
                return result
        
        return None
        
    except Exception as e:
        logger.error(f"Error extracting odds from market book: {e}")
        return None
