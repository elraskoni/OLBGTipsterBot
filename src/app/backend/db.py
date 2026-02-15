"""
Database management module for TipsterBot.
Handles MySQL database connections and operations.
"""

import os
from typing import Optional, Dict, Any, List
from contextlib import contextmanager
from sqlalchemy import create_engine, text, MetaData, Table, Column, Integer, String, DateTime, Float, Boolean, Text, ForeignKey, DECIMAL, TIMESTAMP, func
from sqlalchemy.orm import sessionmaker, declarative_base
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import QueuePool
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Database configuration
# Using MySQL Docker database
DB_CONFIG = {
    'host': '127.0.0.1',
    'port': 3306,
    'database': 'TipsterBotDB',
    'username': 'root',
    'password': 'OLBGTipster2025'
}

# Create base class for models
Base = declarative_base()

class DBManager:
    """
    Database manager class for handling MySQL connections and operations.
    """
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """
        Initialize DBManager with database configuration.
        
        Args:
            config: Optional database configuration dictionary.
                   If not provided, uses default config from DB_CONFIG.
        """
        self.config = config or DB_CONFIG
        self.engine = None
        self.SessionLocal = None
        self._initialize_connection()
    
    def _initialize_connection(self):
        """Initialize database connection and session factory."""
        try:
            # Create connection string for MySQL
            connection_string = f"mysql+pymysql://{self.config['username']}:{self.config['password']}@{self.config['host']}:{self.config['port']}/{self.config['database']}"
            
            # Create engine with connection pooling
            self.engine = create_engine(
                connection_string,
                echo=False,  # Set to True for SQL query logging
                poolclass=QueuePool,
                pool_size=10,
                max_overflow=20
            )
            
            # Create session factory
            self.SessionLocal = sessionmaker(
                autocommit=False,
                autoflush=False,
                bind=self.engine
            )
            
            logger.info(f"Database connection initialized for {self.config['database']}")
            
        except Exception as e:
            logger.error(f"Failed to initialize database connection: {e}")
            raise
    
    def test_connection(self) -> bool:
        """
        Test database connection.
        
        Returns:
            bool: True if connection is successful, False otherwise.
        """
        try:
            with self.engine.connect() as connection:
                result = connection.execute(text("SELECT 1"))
                result.fetchone()
                logger.info("Database connection test successful")
                return True
        except Exception as e:
            logger.error(f"Database connection test failed: {e}")
            return False
    
    @contextmanager
    def get_session(self):
        """
        Context manager for database sessions.
        
        Yields:
            Session: SQLAlchemy session object.
        """
        session = self.SessionLocal()
        try:
            yield session
            session.commit()
        except Exception as e:
            session.rollback()
            logger.error(f"Database session error: {e}")
            raise
        finally:
            session.close()
    
    def create_tables(self):
        """
        Create all tables defined in the models.
        """
        try:
            Base.metadata.create_all(bind=self.engine)
            logger.info("Database tables created successfully")
        except Exception as e:
            logger.error(f"Failed to create tables: {e}")
            raise
    
    def drop_tables(self):
        """
        Drop all tables. Use with caution!
        """
        try:
            Base.metadata.drop_all(bind=self.engine)
            logger.info("Database tables dropped successfully")
        except Exception as e:
            logger.error(f"Failed to drop tables: {e}")
            raise
    
    def execute_raw_query(self, query: str, params: Optional[Dict] = None) -> List[Dict]:
        """
        Execute raw SQL query.
        
        Args:
            query: SQL query string
            params: Optional parameters for the query
            
        Returns:
            List of dictionaries containing query results
        """
        try:
            with self.engine.connect() as connection:
                result = connection.execute(text(query), params or {})
                columns = result.keys()
                rows = result.fetchall()
                return [dict(zip(columns, row)) for row in rows]
        except Exception as e:
            logger.error(f"Failed to execute raw query: {e}")
            raise
    
    def get_engine(self):
        """
        Get the SQLAlchemy engine.
        
        Returns:
            Engine: SQLAlchemy engine object
        """
        return self.engine
    
    def get_session_factory(self):
        """
        Get the session factory.
        
        Returns:
            SessionMaker: SQLAlchemy session factory
        """
        return self.SessionLocal
    
    def close_connections(self):
        """
        Close all database connections.
        """
        try:
            if self.engine:
                self.engine.dispose()
                logger.info("Database connections closed")
        except Exception as e:
            logger.error(f"Error closing database connections: {e}")


# Database model classes
class Tipster(Base):
    """Tipster model for storing tipster information and statistics."""
    __tablename__ = 'tipsters'
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False, unique=True)
    url = Column(String(500), nullable=True)  # URL to the tipster
    description = Column(Text)
    is_active = Column(Boolean, default=True)
    status = Column(String(20), default='active')  # active, simulate, inactive
    
    # Statistical information
    total_bets = Column(Integer, default=0)
    total_money_bet = Column(DECIMAL(10, 2), default=0.0)
    overall_pnl = Column(DECIMAL(10, 2), default=0.0)
    roi = Column(DECIMAL(5, 2), default=0.0)  # ROI percentage
    strike_rate = Column(DECIMAL(5, 2), default=0.0)  # Strike rate percentage
    avg_odds = Column(DECIMAL(5, 2), default=0.0)  # Average odds
    
    created_at = Column(TIMESTAMP, default=func.now())
    updated_at = Column(TIMESTAMP, default=func.now(), onupdate=func.now())


class BetLog(Base):
    """Bet log model for storing individual bet information."""
    __tablename__ = 'bet_log'
    
    id = Column(Integer, primary_key=True, index=True)
    tipster_id = Column(Integer, ForeignKey('tipsters.id'), nullable=False)
    bet_title = Column(String(500), nullable=False)  # Title/description of the bet
    total_bet = Column(DECIMAL(10, 2), nullable=False)  # Amount bet
    bet_odds = Column(DECIMAL(5, 2), nullable=False)  # Odds taken
    total_returned = Column(DECIMAL(10, 2), default=0.0)  # Amount returned
    bet_success = Column(Boolean, default=False)  # Whether bet was successful
    time_bet_placed = Column(TIMESTAMP, nullable=False)  # When bet was placed
    settled_at = Column(TIMESTAMP)  # When bet was settled
    created_at = Column(TIMESTAMP, default=func.now())
    
    # Additional fields for better tracking
    event_name = Column(String(500))  # Race/event name
    event_time = Column(TIMESTAMP)  # When the event is happening
    market_type = Column(String(100))  # Win, Place, Each-Way, etc.
    status = Column(String(50), default='pending')  # pending, settled, void
    # tip or bet entry type for filtering UI
    entry_type = Column(String(20), default='bet')  # 'tip' or 'bet'


class ProfitSplit(Base):
    """Profit split model for tracking profit distribution."""
    __tablename__ = 'profit_splits'
    
    id = Column(Integer, primary_key=True, index=True)
    period = Column(String(7), nullable=False)  # Format: YYYY-MM
    total_profits = Column(DECIMAL(10, 2), default=0.0)
    total_owed_marko = Column(DECIMAL(10, 2), default=0.0)  # 87.5%
    total_owed_joseph = Column(DECIMAL(10, 2), default=0.0)  # 12.5%
    fees = Column(DECIMAL(10, 2), default=0.0)  # Platform fees
    net_profits = Column(DECIMAL(10, 2), default=0.0)  # After fees
    transferred = Column(Boolean, default=False)
    transferred_at = Column(TIMESTAMP)
    created_at = Column(TIMESTAMP, default=func.now())
    updated_at = Column(TIMESTAMP, default=func.now(), onupdate=func.now())


class BetFinderEntry(Base):
    """Bet finder entry model for storing tips being monitored for suitable odds."""
    __tablename__ = 'bet_finder_entries'
    
    id = Column(Integer, primary_key=True, index=True)
    tipster_id = Column(Integer, ForeignKey('tipsters.id'), nullable=False)
    tip_id = Column(Integer, nullable=False)  # Reference to the original tip
    bet_title = Column(String(500), nullable=False)  # Title/description of the bet
    tipster_odds = Column(DECIMAL(5, 2), nullable=False)  # Original tipster odds
    target_odds = Column(DECIMAL(5, 2), nullable=False)  # Target odds (tip odds + margin)
    current_odds = Column(DECIMAL(5, 2), default=0.0)  # Current Betfair odds
    total_bet = Column(DECIMAL(10, 2), default=0.0)  # Amount to bet (0 for monitoring)
    event_name = Column(String(500))  # Race/event name
    event_time = Column(TIMESTAMP)  # When the race is happening (timezone corrected)
    market_type = Column(String(100))  # Win, Place, Each-Way, etc.
    market_type_info = Column(String(200))  # Info about market type compatibility
    market_id = Column(String(100))  # Betfair market ID
    runner_id = Column(String(100))  # Betfair runner ID
    liquidity = Column(DECIMAL(10, 2), default=0.0)  # Available liquidity
    status = Column(String(50), default='monitoring')  # monitoring, suitable, placed, expired
    created_at = Column(TIMESTAMP, default=func.now())
    updated_at = Column(TIMESTAMP, default=func.now(), onupdate=func.now())


class Settings(Base):
    """Settings model for storing application configuration."""
    __tablename__ = 'settings'
    
    id = Column(Integer, primary_key=True, index=True)
    key = Column(String(255), nullable=False, unique=True)
    value = Column(Text, nullable=False)
    description = Column(Text)
    created_at = Column(TIMESTAMP, default=func.now())
    updated_at = Column(TIMESTAMP, default=func.now(), onupdate=func.now())
    
    # Common settings that will be stored:
    # - betfair_api_key
    # - betfair_username
    # - betfair_password
    # - total_amount_bet_per_bet
    # - bet_amount_type (percentage or fixed)
    # - marko_percentage
    # - joseph_percentage


# Global database manager instance
db_manager = DBManager()

# Convenience functions
def get_db():
    """Dependency for FastAPI to get database session."""
    with db_manager.get_session() as session:
        yield session

def init_database():
    """Initialize database with tables."""
    if db_manager.test_connection():
        db_manager.create_tables()
        logger.info("Database initialized successfully")
    else:
        logger.error("Failed to initialize database - connection test failed")

def close_database():
    """Close database connections."""
    db_manager.close_connections()
