"""
Script to clear all data from the database and set up empty state.
"""

from db import db_manager, BetLog, Tipster, ProfitSplit, Settings
from datetime import datetime

def clear_database():
    """Clear all data from the database."""
    with db_manager.get_session() as session:
        # Clear all existing data
        session.query(BetLog).delete()
        session.query(Tipster).delete()
        session.query(ProfitSplit).delete()
        session.query(Settings).delete()
        session.commit()
        print("All data cleared from database")

def setup_empty_state():
    """Set up database with empty but realistic state."""
    with db_manager.get_session() as session:
        # Create some basic settings for the application
        settings = [
            Settings(
                key="betfair_username",
                value="",
                description="Betfair account username",
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            ),
            Settings(
                key="betfair_password",
                value="",
                description="Betfair account password",
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            ),
            Settings(
                key="betfair_app_key",
                value="",
                description="Betfair application key",
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            ),
            Settings(
                key="total_amount_bet_per_bet",
                value="50.00",
                description="Default amount to bet per bet",
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            ),
            Settings(
                key="bet_amount_type",
                value="fixed",
                description="Whether bet amount is fixed or percentage",
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            ),
            Settings(
                key="marko_percentage",
                value="87.5",
                description="Marko's percentage of profits",
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            ),
            Settings(
                key="joseph_percentage",
                value="12.5",
                description="Joseph's percentage of profits",
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            )
        ]
        
        session.add_all(settings)
        session.commit()
        print("Empty state setup complete")
        print("- No tipsters")
        print("- No bets")
        print("- No profit splits")
        print("- Basic settings configured")

if __name__ == "__main__":
    print("Clearing database and setting up empty state...")
    clear_database()
    setup_empty_state()
    print("Database reset complete!")
