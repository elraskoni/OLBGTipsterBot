"""
FastAPI server for TipsterBot backend.
Provides REST API endpoints for database operations.
"""

from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from sqlalchemy import func, desc, text, case
from typing import List, Optional
from datetime import datetime, date
from decimal import Decimal
import logging
import json

try:
    from .db import get_db, Tipster, BetLog, BetFinderEntry, ProfitSplit, Settings
    from .betting_service import get_betting_service
except ImportError:
    # When running directly, use absolute imports
    from db import get_db, Tipster, BetLog, BetFinderEntry, ProfitSplit, Settings
    from betting_service import get_betting_service

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Custom JSON encoder for Decimal types
class DecimalEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, Decimal):
            return float(obj)
        return super(DecimalEncoder, self).default(obj)

# Create FastAPI app
app = FastAPI(
    title="TipsterBot API",
    description="API for managing tipster betting data",
    version="1.0.0"
)

# Add CORS middleware
# For development, allow all origins to avoid CORS issues
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allow all origins in development
    allow_credentials=False,  # Must be False when allow_origins is ["*"]
    allow_methods=["*"],
    allow_headers=["*"],
)

# Pydantic models for request/response
from pydantic import BaseModel
from decimal import Decimal

class TipsterBase(BaseModel):
    name: str
    url: Optional[str] = None
    description: Optional[str] = None
    is_active: bool = True
    status: str = 'active'  # active, simulate, inactive

class TipsterCreate(TipsterBase):
    pass

class TipsterResponse(TipsterBase):
    id: int
    total_bets: int
    total_money_bet: float
    overall_pnl: float
    roi: float
    strike_rate: float
    avg_odds: float
    created_at: Optional[datetime]
    updated_at: Optional[datetime]

    class Config:
        from_attributes = True

class BetLogBase(BaseModel):
    tipster_id: int
    bet_title: str
    total_bet: float
    bet_odds: float
    total_returned: float = 0.0
    bet_success: bool = False
    time_bet_placed: datetime
    event_name: Optional[str] = None
    event_time: Optional[datetime] = None
    market_type: Optional[str] = None
    status: str = "pending"
    entry_type: Optional[str] = "bet"

class BetLogCreate(BetLogBase):
    pass

class BetLogResponse(BetLogBase):
    id: int
    settled_at: Optional[datetime]
    created_at: Optional[datetime]

    class Config:
        from_attributes = True

class ProfitSplitBase(BaseModel):
    period: str
    total_profits: float
    total_owed_marko: float
    total_owed_joseph: float
    fees: float = 0.0
    net_profits: float = 0.0
    transferred: bool = False

class ProfitSplitCreate(ProfitSplitBase):
    pass

class ProfitSplitResponse(ProfitSplitBase):
    id: int
    transferred_at: Optional[datetime]
    created_at: Optional[datetime]
    updated_at: Optional[datetime]

    class Config:
        from_attributes = True

class SettingsBase(BaseModel):
    key: str
    value: str
    description: Optional[str] = None

class SettingsCreate(SettingsBase):
    pass

class SettingsResponse(SettingsBase):
    id: int
    created_at: Optional[datetime]
    updated_at: Optional[datetime]

    class Config:
        from_attributes = True

class DashboardStats(BaseModel):
    net_pnl: float
    roi: float
    strike_rate: float
    open_exposure: float
    total_bets: int
    total_money_bet: float
    account_balance: float

class TodayStats(BaseModel):
    bets_placed: int
    win_rate: float
    wins: float
    wins_count: int
    losses: float
    losses_count: int
    unsettled: float
    unsettled_count: int
    net_pnl: float

class HeaderStats(BaseModel):
    total_pnl: float
    strike_rate: float
    active_bets: int

class PnLDataPoint(BaseModel):
    date: str
    pnl: float

class PnLChartData(BaseModel):
    data: List[PnLDataPoint]
    total_pnl: float
    period_start: str
    period_end: str

class BetFinderEntry(BaseModel):
    id: int
    tipster_name: str
    bet_title: str
    total_bet: float
    bet_odds: float
    event_name: Optional[str]
    event_time: Optional[str]  # Race time
    market_type: Optional[str]
    time_bet_placed: Optional[str]
    created_at: Optional[str]

# Root endpoint
@app.get("/")
async def root():
    return {"message": "TipsterBot API is running"}

# Health check
@app.get("/health")
async def health_check():
    return {"status": "healthy"}

# Tipster endpoints
@app.get("/tipsters", response_model=List[TipsterResponse])
async def get_tipsters(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    """Get all tipsters with pagination."""
    tipsters = db.query(Tipster).offset(skip).limit(limit).all()
    return tipsters

@app.get("/tipsters/{tipster_id}", response_model=TipsterResponse)
async def get_tipster(tipster_id: int, db: Session = Depends(get_db)):
    """Get a specific tipster by ID."""
    tipster = db.query(Tipster).filter(Tipster.id == tipster_id).first()
    if not tipster:
        raise HTTPException(status_code=404, detail="Tipster not found")
    return tipster

@app.post("/tipsters", response_model=TipsterResponse)
async def create_tipster(tipster: TipsterCreate, db: Session = Depends(get_db)):
    """Create a new tipster."""
    db_tipster = Tipster(
        name=tipster.name,
        url=tipster.url,
        description=tipster.description,
        is_active=tipster.is_active,
        status=tipster.status,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    db.add(db_tipster)
    db.commit()
    db.refresh(db_tipster)
    return db_tipster

@app.put("/tipsters/{tipster_id}", response_model=TipsterResponse)
async def update_tipster(tipster_id: int, tipster: TipsterCreate, db: Session = Depends(get_db)):
    """Update a tipster."""
    db_tipster = db.query(Tipster).filter(Tipster.id == tipster_id).first()
    if not db_tipster:
        raise HTTPException(status_code=404, detail="Tipster not found")
    
    for field, value in tipster.dict(exclude_unset=True).items():
        setattr(db_tipster, field, value)
    
    db_tipster.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(db_tipster)
    return db_tipster

@app.delete("/tipsters/{tipster_id}")
async def delete_tipster(tipster_id: int, db: Session = Depends(get_db)):
    """Delete a tipster."""
    db_tipster = db.query(Tipster).filter(Tipster.id == tipster_id).first()
    if not db_tipster:
        raise HTTPException(status_code=404, detail="Tipster not found")
    
    db.delete(db_tipster)
    db.commit()
    return {"message": "Tipster deleted successfully"}

# Bet Log endpoints
@app.get("/bet-log")
async def get_bet_log(skip: int = 0, limit: int = 100, type: Optional[str] = None, db: Session = Depends(get_db)):
    """Get all bets with pagination."""
    query = db.query(BetLog)
    if type in ("tip", "bet"):
        query = query.filter(BetLog.entry_type == type)
    # Order by event_time ascending (nearest to happening first), then by time_bet_placed descending as fallback
    # MySQL doesn't support NULLS LAST, so we use a CASE statement to put NULLs at the end
    try:
        bets = query.order_by(
            text("CASE WHEN event_time IS NULL THEN 1 ELSE 0 END"),
            BetLog.event_time.asc(),
            desc(BetLog.time_bet_placed)
        ).offset(skip).limit(limit).all()
    except Exception as e:
        logger.error(f"Error with event_time ordering, falling back to time_bet_placed: {e}")
        # Fallback to original ordering if event_time column doesn't exist or has issues
        bets = query.order_by(desc(BetLog.time_bet_placed)).offset(skip).limit(limit).all()
    
    # Convert Decimal fields to float for JSON serialization
    result = []
    for bet in bets:
        bet_dict = {
            "id": bet.id,
            "tipster_id": bet.tipster_id,
            "bet_title": bet.bet_title,
            "total_bet": float(bet.total_bet),
            "bet_odds": float(bet.bet_odds),
            "total_returned": float(bet.total_returned),
            "bet_success": bet.bet_success,
            "time_bet_placed": bet.time_bet_placed.isoformat() if bet.time_bet_placed else None,
            "settled_at": bet.settled_at.isoformat() if bet.settled_at else None,
            "event_name": bet.event_name,
            "event_time": bet.event_time.isoformat() if hasattr(bet, 'event_time') and bet.event_time else None,
            "market_type": bet.market_type,
            "status": bet.status,
            "created_at": bet.created_at.isoformat() if bet.created_at else None,
            "entry_type": bet.entry_type
        }
        result.append(bet_dict)
    
    return result

@app.get("/bet-log/{bet_id}", response_model=BetLogResponse)
async def get_bet(bet_id: int, db: Session = Depends(get_db)):
    """Get a specific bet by ID."""
    bet = db.query(BetLog).filter(BetLog.id == bet_id).first()
    if not bet:
        raise HTTPException(status_code=404, detail="Bet not found")
    return bet

@app.post("/bet-log", response_model=BetLogResponse)
async def create_bet(bet: BetLogCreate, db: Session = Depends(get_db)):
    """Create a new bet entry."""
    db_bet = BetLog(
        tipster_id=bet.tipster_id,
        bet_title=bet.bet_title,
        total_bet=bet.total_bet,
        bet_odds=bet.bet_odds,
        total_returned=bet.total_returned,
        bet_success=bet.bet_success,
        time_bet_placed=bet.time_bet_placed,
        event_name=bet.event_name,
        event_time=bet.event_time,
        market_type=bet.market_type,
        status=bet.status,
        entry_type=bet.entry_type or "bet",
        created_at=datetime.utcnow()
    )
    db.add(db_bet)
    db.commit()
    db.refresh(db_bet)
    
    # Update tipster statistics
    update_tipster_stats(db, bet.tipster_id)
    
    return db_bet

@app.put("/bet-log/{bet_id}", response_model=BetLogResponse)
async def update_bet(bet_id: int, bet: BetLogCreate, db: Session = Depends(get_db)):
    """Update a bet entry."""
    db_bet = db.query(BetLog).filter(BetLog.id == bet_id).first()
    if not db_bet:
        raise HTTPException(status_code=404, detail="Bet not found")
    
    old_tipster_id = db_bet.tipster_id
    
    for field, value in bet.dict(exclude_unset=True).items():
        setattr(db_bet, field, value)
    
    db.commit()
    db.refresh(db_bet)
    
    # Update tipster statistics for both old and new tipster
    update_tipster_stats(db, old_tipster_id)
    if bet.tipster_id != old_tipster_id:
        update_tipster_stats(db, bet.tipster_id)
    
    return db_bet

@app.delete("/bet-log/{bet_id}")
async def delete_bet(bet_id: int, db: Session = Depends(get_db)):
    """Delete a bet entry."""
    db_bet = db.query(BetLog).filter(BetLog.id == bet_id).first()
    if not db_bet:
        raise HTTPException(status_code=404, detail="Bet not found")
    
    tipster_id = db_bet.tipster_id
    db.delete(db_bet)
    db.commit()
    
    # Update tipster statistics
    update_tipster_stats(db, tipster_id)
    
    return {"message": "Bet deleted successfully"}

# Profit Split endpoints
@app.get("/profit-splits")
async def get_profit_splits(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    """Get all profit splits with pagination."""
    splits = db.query(ProfitSplit).order_by(desc(ProfitSplit.period)).offset(skip).limit(limit).all()
    
    # Convert Decimal fields to float for JSON serialization
    result = []
    for split in splits:
        split_dict = {
            "id": split.id,
            "period": split.period,
            "total_profits": float(split.total_profits),
            "total_owed_marko": float(split.total_owed_marko),
            "total_owed_joseph": float(split.total_owed_joseph),
            "fees": float(split.fees),
            "net_profits": float(split.net_profits),
            "transferred": split.transferred,
            "transferred_at": split.transferred_at.isoformat() if split.transferred_at else None,
            "created_at": split.created_at.isoformat() if split.created_at else None,
            "updated_at": split.updated_at.isoformat() if split.updated_at else None
        }
        result.append(split_dict)
    
    return result

@app.get("/profit-splits/{split_id}", response_model=ProfitSplitResponse)
async def get_profit_split(split_id: int, db: Session = Depends(get_db)):
    """Get a specific profit split by ID."""
    split = db.query(ProfitSplit).filter(ProfitSplit.id == split_id).first()
    if not split:
        raise HTTPException(status_code=404, detail="Profit split not found")
    return split

@app.post("/profit-splits", response_model=ProfitSplitResponse)
async def create_profit_split(split: ProfitSplitCreate, db: Session = Depends(get_db)):
    """Create a new profit split entry."""
    db_split = ProfitSplit(
        period=split.period,
        total_profits=split.total_profits,
        total_owed_marko=split.total_owed_marko,
        total_owed_joseph=split.total_owed_joseph,
        fees=split.fees,
        net_profits=split.net_profits,
        transferred=split.transferred,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    db.add(db_split)
    db.commit()
    db.refresh(db_split)
    return db_split

@app.put("/profit-splits/{split_id}", response_model=ProfitSplitResponse)
async def update_profit_split(split_id: int, split: ProfitSplitCreate, db: Session = Depends(get_db)):
    """Update a profit split entry."""
    db_split = db.query(ProfitSplit).filter(ProfitSplit.id == split_id).first()
    if not db_split:
        raise HTTPException(status_code=404, detail="Profit split not found")
    
    for field, value in split.dict(exclude_unset=True).items():
        setattr(db_split, field, value)
    
    db_split.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(db_split)
    return db_split

# Settings endpoints
@app.get("/settings", response_model=List[SettingsResponse])
async def get_settings(db: Session = Depends(get_db)):
    """Get all settings."""
    settings = db.query(Settings).all()
    return settings

@app.get("/settings/{key}", response_model=SettingsResponse)
async def get_setting(key: str, db: Session = Depends(get_db)):
    """Get a specific setting by key."""
    setting = db.query(Settings).filter(Settings.key == key).first()
    if not setting:
        raise HTTPException(status_code=404, detail="Setting not found")
    return setting

@app.post("/settings", response_model=SettingsResponse)
async def create_setting(setting: SettingsCreate, db: Session = Depends(get_db)):
    """Create or update a setting."""
    db_setting = db.query(Settings).filter(Settings.key == setting.key).first()
    
    if db_setting:
        # Update existing setting
        db_setting.value = setting.value
        db_setting.description = setting.description
        db_setting.updated_at = datetime.utcnow()
    else:
        # Create new setting
        db_setting = Settings(
            key=setting.key,
            value=setting.value,
            description=setting.description,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        db.add(db_setting)
    
    db.commit()
    db.refresh(db_setting)
    return db_setting

@app.post("/settings/bulk", response_model=List[SettingsResponse])
async def save_settings_bulk(settings: List[SettingsCreate], db: Session = Depends(get_db)):
    """Save multiple settings at once."""
    saved_settings = []
    
    for setting in settings:
        db_setting = db.query(Settings).filter(Settings.key == setting.key).first()
        
        if db_setting:
            # Update existing setting
            db_setting.value = setting.value
            db_setting.description = setting.description
            db_setting.updated_at = datetime.utcnow()
        else:
            # Create new setting
            db_setting = Settings(
                key=setting.key,
                value=setting.value,
                description=setting.description,
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            )
            db.add(db_setting)
        
        saved_settings.append(db_setting)
    
    db.commit()
    
    # Refresh all settings to get updated data
    for setting in saved_settings:
        db.refresh(setting)
    
    return saved_settings

# Dashboard endpoints
@app.get("/dashboard/stats", response_model=DashboardStats)
async def get_dashboard_stats(db: Session = Depends(get_db)):
    """Get dashboard statistics."""
    # Calculate total statistics across all tipsters
    stats = db.query(
        func.sum(Tipster.total_bets).label('total_bets'),
        func.sum(Tipster.total_money_bet).label('total_money_bet'),
        func.sum(Tipster.overall_pnl).label('net_pnl'),
        func.avg(Tipster.roi).label('avg_roi'),
        func.avg(Tipster.strike_rate).label('avg_strike_rate')
    ).filter(Tipster.is_active == True).first()
    
    # Calculate open exposure (pending bets)
    open_exposure = db.query(func.sum(BetLog.total_bet)).filter(
        BetLog.status.in_(['pending', 'open'])
    ).scalar() or 0

    # Fetch account balance from Betfair
    try:
        betting_service = get_betting_service()
        client = betting_service.betfair_client
        funds = client.get_account_funds() if client else None
        available = float(funds.get('availableToBetBalance', 0)) if funds else 0.0
    except Exception:
        available = 0.0
    
    return DashboardStats(
        net_pnl=float(stats.net_pnl or 0),
        roi=float(stats.avg_roi or 0),
        strike_rate=float(stats.avg_strike_rate or 0),
        open_exposure=float(open_exposure),
        total_bets=int(stats.total_bets or 0),
        total_money_bet=float(stats.total_money_bet or 0),
        account_balance=available
    )

@app.get("/account/funds")
async def get_account_funds_endpoint():
    """Get Betfair account funds for UI balance display."""
    try:
        betting_service = get_betting_service()
        client = betting_service.betfair_client
        funds = client.get_account_funds() if client else None
        return funds or {}
    except Exception as e:
        logger.error(f"Error fetching account funds: {e}")
        raise HTTPException(status_code=500, detail="Failed to fetch account funds")

@app.get("/dashboard/today-stats", response_model=TodayStats)
async def get_today_stats(db: Session = Depends(get_db)):
    """Get today's betting statistics."""
    today = date.today()
    
    # Get today's bets
    today_bets = db.query(BetLog).filter(
        func.date(BetLog.time_bet_placed) == today
    ).all()
    
    bets_placed = len(today_bets)
    
    # Calculate wins and losses
    wins = [bet for bet in today_bets if bet.bet_success and bet.status == 'settled']
    losses = [bet for bet in today_bets if not bet.bet_success and bet.status == 'settled']
    unsettled = [bet for bet in today_bets if bet.status == 'pending']
    
    wins_amount = sum(float(bet.total_returned - bet.total_bet) for bet in wins)
    losses_amount = sum(float(bet.total_bet) for bet in losses)
    unsettled_amount = sum(float(bet.total_bet) for bet in unsettled)
    
    # Calculate win rate
    settled_bets = len(wins) + len(losses)
    win_rate = (len(wins) / settled_bets * 100) if settled_bets > 0 else 0
    
    net_pnl = wins_amount - losses_amount
    
    return TodayStats(
        bets_placed=bets_placed,
        win_rate=win_rate,
        wins=wins_amount,
        wins_count=len(wins),
        losses=losses_amount,
        losses_count=len(losses),
        unsettled=unsettled_amount,
        unsettled_count=len(unsettled),
        net_pnl=net_pnl
    )

@app.get("/dashboard/header-stats", response_model=HeaderStats)
async def get_header_stats(db: Session = Depends(get_db)):
    """Get header statistics for the top bar."""
    # Calculate total PnL from all settled bets
    total_pnl = db.query(func.sum(BetLog.total_returned - BetLog.total_bet)).filter(
        BetLog.status == 'settled'
    ).scalar() or 0
    
    # Calculate overall strike rate from settled bets
    settled_bets = db.query(BetLog).filter(BetLog.status == 'settled').all()
    if settled_bets:
        wins = sum(1 for bet in settled_bets if bet.bet_success)
        strike_rate = (wins / len(settled_bets)) * 100
    else:
        strike_rate = 0
    
    # Count active (pending) bets
    active_bets = db.query(func.count(BetLog.id)).filter(
        BetLog.status == 'pending'
    ).scalar() or 0
    
    return HeaderStats(
        total_pnl=float(total_pnl),
        strike_rate=strike_rate,
        active_bets=int(active_bets)
    )

@app.get("/dashboard/pnl-chart", response_model=PnLChartData)
async def get_pnl_chart_data(days: int = 30, db: Session = Depends(get_db)):
    """Get PnL chart data for the specified number of days."""
    from datetime import timedelta
    
    # Calculate date range
    end_date = date.today()
    start_date = end_date - timedelta(days=days-1)
    
    # Get all settled bets within the date range
    settled_bets = db.query(BetLog).filter(
        BetLog.status == 'settled',
        func.date(BetLog.settled_at) >= start_date,
        func.date(BetLog.settled_at) <= end_date
    ).order_by(BetLog.settled_at).all()
    
    # Group bets by date and calculate daily PnL
    daily_pnl = {}
    for bet in settled_bets:
        bet_date = bet.settled_at.date().isoformat()
        pnl = float(bet.total_returned - bet.total_bet)
        daily_pnl[bet_date] = daily_pnl.get(bet_date, 0) + pnl
    
    # Create data points for all days in range, filling missing days with 0
    data_points = []
    cumulative_pnl = 0
    
    for i in range(days):
        current_date = start_date + timedelta(days=i)
        date_str = current_date.isoformat()
        daily_pnl_value = daily_pnl.get(date_str, 0)
        cumulative_pnl += daily_pnl_value
        
        data_points.append(PnLDataPoint(
            date=date_str,
            pnl=round(cumulative_pnl, 2)
        ))
    
    return PnLChartData(
        data=data_points,
        total_pnl=round(cumulative_pnl, 2),
        period_start=start_date.isoformat(),
        period_end=end_date.isoformat()
    )

@app.get("/dashboard/next-race")
async def get_next_race(db: Session = Depends(get_db)):
    """Get the next upcoming race from pending bets."""
    from datetime import datetime, timedelta
    
    # Get the next pending bet (which represents the next race)
    next_bet = db.query(BetLog).filter(
        BetLog.status == 'pending'
    ).order_by(BetLog.time_bet_placed.asc()).first()
    
    if not next_bet:
        return {
            "event_name": "No upcoming races",
            "event_time": None,
            "time_until": None,
            "location": None,
            "market_type": None
        }
    
    # Calculate time until race
    now = datetime.now()
    race_time = next_bet.time_bet_placed
    time_diff = race_time - now
    
    # Format time until race
    if time_diff.total_seconds() < 0:
        time_until = "Race in progress"
    elif time_diff.total_seconds() < 3600:  # Less than 1 hour
        minutes = int(time_diff.total_seconds() / 60)
        time_until = f"{minutes}m"
    else:
        hours = int(time_diff.total_seconds() / 3600)
        minutes = int((time_diff.total_seconds() % 3600) / 60)
        time_until = f"{hours}h {minutes}m"
    
    # Format race time
    race_time_str = race_time.strftime("%H:%M")
    
    return {
        "event_name": next_bet.event_name or "Unknown Event",
        "event_time": race_time_str,
        "time_until": time_until,
        "location": next_bet.event_name or "Unknown Location",
        "market_type": next_bet.market_type or "Win"
    }

# Helper function to update tipster statistics
def update_tipster_stats(db: Session, tipster_id: int):
    """Update tipster statistics based on bet log."""
    tipster = db.query(Tipster).filter(Tipster.id == tipster_id).first()
    if not tipster:
        return
    
    # Get bet statistics for this tipster
    bet_stats = db.query(
        func.count(BetLog.id).label('total_bets'),
        func.sum(BetLog.total_bet).label('total_money_bet'),
        func.sum(BetLog.total_returned - BetLog.total_bet).label('total_pnl'),
        func.avg(BetLog.bet_odds).label('avg_odds'),
        func.avg(
            case(
                (BetLog.bet_success == True, 100),
                else_=0
            )
        ).label('strike_rate')
    ).filter(
        BetLog.tipster_id == tipster_id,
        BetLog.status == 'settled'
    ).first()
    
    # Update tipster with calculated statistics
    tipster.total_bets = int(bet_stats.total_bets or 0)
    tipster.total_money_bet = float(bet_stats.total_money_bet or 0)
    tipster.overall_pnl = float(bet_stats.total_pnl or 0)
    tipster.avg_odds = float(bet_stats.avg_odds or 0)
    tipster.strike_rate = float(bet_stats.strike_rate or 0)
    
    # Calculate ROI
    if tipster.total_money_bet > 0:
        tipster.roi = (tipster.overall_pnl / tipster.total_money_bet) * 100
    else:
        tipster.roi = 0
    
    tipster.updated_at = datetime.utcnow()
    db.commit()

# Bet Finder endpoints
@app.get("/bet-finder/entries")
async def get_bet_finder_entries():
    """Get all current bet finder entries."""
    betting_service = get_betting_service()
    entries = await betting_service.get_bet_finder_entries()
    return entries

@app.delete("/bet-finder/entries/{entry_id}")
async def remove_bet_finder_entry(entry_id: int):
    """Remove a bet finder entry."""
    betting_service = get_betting_service()
    success = await betting_service.remove_bet_finder_entry(entry_id)
    
    if success:
        return {"message": "Bet finder entry removed successfully"}
    else:
        raise HTTPException(status_code=404, detail="Bet finder entry not found")

@app.post("/bet-finder/start")
async def start_betting_service():
    """Start the betting service."""
    try:
        from .betting_service import start_betting_service
    except ImportError:
        from betting_service import start_betting_service
    await start_betting_service()
    return {"message": "Betting service started"}

@app.post("/bet-finder/stop")
async def stop_betting_service():
    """Stop the betting service."""
    try:
        from .betting_service import stop_betting_service
    except ImportError:
        from betting_service import stop_betting_service
    await stop_betting_service()
    return {"message": "Betting service stopped"}

@app.get("/bet-finder/status")
async def get_betting_service_status():
    """Get betting service status."""
    betting_service = get_betting_service()
    return {
        "is_running": betting_service.is_running,
        "check_interval": betting_service.check_interval
    }

@app.get("/tips/odds-and-liquidity")
async def get_tips_with_odds_and_liquidity():
    """Get all pending tips with Betfair odds and liquidity information."""
    try:
        betting_service = get_betting_service()
        tips_with_odds = await betting_service.get_tips_with_odds_and_liquidity()
        return {"tips": tips_with_odds}
    except Exception as e:
        logger.error(f"Error getting tips with odds and liquidity: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.on_event("startup")
async def startup_event():
    """Start the betting service when the server starts."""
    try:
        try:
            from .betting_service import start_betting_service
        except ImportError:
            from betting_service import start_betting_service
        await start_betting_service()
        logger.info("Betting service started on server startup")
    except Exception as e:
        logger.error(f"Failed to start betting service on startup: {e}")

@app.on_event("shutdown")
async def shutdown_event():
    """Stop the betting service when the server shuts down."""
    try:
        try:
            from .betting_service import stop_betting_service
        except ImportError:
            from betting_service import stop_betting_service
        await stop_betting_service()
        logger.info("Betting service stopped on server shutdown")
    except Exception as e:
        logger.error(f"Failed to stop betting service on shutdown: {e}")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
