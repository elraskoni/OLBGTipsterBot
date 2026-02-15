"""
Database initialization script for TipsterBot.
Creates tables and populates with sample data.
"""

from datetime import datetime, timedelta
from decimal import Decimal
from db import init_database, db_manager, Tipster, BetLog, ProfitSplit, Settings

def create_sample_data():
    """Create sample data for testing."""
    
    with db_manager.get_session() as session:
        # Clear existing data
        session.query(BetLog).delete()
        session.query(Tipster).delete()
        session.query(ProfitSplit).delete()
        session.query(Settings).delete()
        session.commit()
        
        # Create sample tipsters
        tipster1 = Tipster(
            name="RacingPro21",
            url="https://example.com/racingpro21",
            description="Expert in soft ground and sprint races",
            is_active=True,
            total_bets=156,
            total_money_bet=Decimal('3120.00'),
            overall_pnl=Decimal('1240.50'),
            roi=Decimal('39.76'),
            strike_rate=Decimal('78.2'),
            avg_odds=Decimal('4.2'),
            created_at=datetime.utcnow() - timedelta(days=30),
            updated_at=datetime.utcnow() - timedelta(hours=2)
        )
        
        tipster2 = Tipster(
            name="FormStudy",
            url="https://example.com/formstudy",
            description="Specializes in handicaps and all-weather racing",
            is_active=True,
            total_bets=89,
            total_money_bet=Decimal('1780.00'),
            overall_pnl=Decimal('580.30'),
            roi=Decimal('32.60'),
            strike_rate=Decimal('65.4'),
            avg_odds=Decimal('3.8'),
            created_at=datetime.utcnow() - timedelta(days=25),
            updated_at=datetime.utcnow() - timedelta(hours=4)
        )
        
        tipster3 = Tipster(
            name="TrackWalker",
            url="https://example.com/trackwalker",
            description="Focuses on going changes and course specialists",
            is_active=True,
            total_bets=203,
            total_money_bet=Decimal('4060.00'),
            overall_pnl=Decimal('920.80'),
            roi=Decimal('22.68'),
            strike_rate=Decimal('71.9'),
            avg_odds=Decimal('5.1'),
            created_at=datetime.utcnow() - timedelta(days=20),
            updated_at=datetime.utcnow() - timedelta(hours=1)
        )
        
        session.add_all([tipster1, tipster2, tipster3])
        session.commit()
        
        # Create sample bets
        bets = [
            BetLog(
                tipster_id=tipster1.id,
                bet_title="Thunder Bay - Newmarket 14:20",
                total_bet=Decimal('50.00'),
                bet_odds=Decimal('4.5'),
                total_returned=Decimal('225.00'),
                bet_success=True,
                time_bet_placed=datetime.utcnow() - timedelta(hours=2),
                settled_at=datetime.utcnow() - timedelta(hours=1),
                event_name="Newmarket 14:20",
                market_type="Win",
                status="settled",
                created_at=datetime.utcnow() - timedelta(hours=2)
            ),
            BetLog(
                tipster_id=tipster2.id,
                bet_title="Swift Arrow - Kempton 13:00",
                total_bet=Decimal('25.00'),
                bet_odds=Decimal('2.1'),
                total_returned=Decimal('0.00'),
                bet_success=False,
                time_bet_placed=datetime.utcnow() - timedelta(hours=3),
                settled_at=datetime.utcnow() - timedelta(hours=2),
                event_name="Kempton 13:00",
                market_type="Place",
                status="settled",
                created_at=datetime.utcnow() - timedelta(hours=3)
            ),
            BetLog(
                tipster_id=tipster3.id,
                bet_title="Golden Hope - Cheltenham 15:30",
                total_bet=Decimal('75.00'),
                bet_odds=Decimal('6.0'),
                total_returned=Decimal('0.00'),
                bet_success=False,
                time_bet_placed=datetime.utcnow() - timedelta(hours=4),
                event_name="Cheltenham 15:30",
                market_type="Win",
                status="pending",
                created_at=datetime.utcnow() - timedelta(hours=4)
            ),
            BetLog(
                tipster_id=tipster1.id,
                bet_title="Lightning Strike - Ascot 16:00",
                total_bet=Decimal('100.00'),
                bet_odds=Decimal('3.5'),
                total_returned=Decimal('350.00'),
                bet_success=True,
                time_bet_placed=datetime.utcnow() - timedelta(days=1),
                settled_at=datetime.utcnow() - timedelta(hours=20),
                event_name="Ascot 16:00",
                market_type="Win",
                status="settled",
                created_at=datetime.utcnow() - timedelta(days=1)
            ),
            BetLog(
                tipster_id=tipster2.id,
                bet_title="Storm Chaser - Haydock 15:15",
                total_bet=Decimal('40.00'),
                bet_odds=Decimal('2.8'),
                total_returned=Decimal('112.00'),
                bet_success=True,
                time_bet_placed=datetime.utcnow() - timedelta(days=2),
                settled_at=datetime.utcnow() - timedelta(days=1, hours=12),
                event_name="Haydock 15:15",
                market_type="Win",
                status="settled",
                created_at=datetime.utcnow() - timedelta(days=2)
            )
        ]
        
        session.add_all(bets)
        session.commit()
        
        # Create sample profit splits
        profit_splits = [
            ProfitSplit(
                period="2024-01",
                total_profits=Decimal('2847.50'),
                total_owed_marko=Decimal('2367.23'),
                total_owed_joseph=Decimal('337.89'),
                fees=Decimal('142.38'),
                net_profits=Decimal('2705.12'),
                transferred=True,
                transferred_at=datetime(2024, 2, 1),
                created_at=datetime(2024, 2, 1),
                updated_at=datetime(2024, 2, 1)
            ),
            ProfitSplit(
                period="2024-02",
                total_profits=Decimal('1920.75'),
                total_owed_marko=Decimal('1596.62'),
                total_owed_joseph=Decimal('228.09'),
                fees=Decimal('96.04'),
                net_profits=Decimal('1824.71'),
                transferred=False,
                created_at=datetime.utcnow() - timedelta(days=5),
                updated_at=datetime.utcnow() - timedelta(days=5)
            )
        ]
        
        session.add_all(profit_splits)
        session.commit()
        
        # Create sample settings
        settings = [
            Settings(
                key="betfair_username",
                value="your_betfair_username",
                description="Betfair account username",
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            ),
            Settings(
                key="betfair_password",
                value="your_betfair_password",
                description="Betfair account password",
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            ),
            Settings(
                key="betfair_app_key",
                value="your_betfair_app_key",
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
        
        print("Sample data created successfully!")
        print(f"Created {len([tipster1, tipster2, tipster3])} tipsters")
        print(f"Created {len(bets)} bets")
        print(f"Created {len(profit_splits)} profit splits")
        print(f"Created {len(settings)} settings")

def main():
    """Main function to initialize database and create sample data."""
    print("Initializing TipsterBot database...")
    
    # Initialize database (create tables)
    init_database()
    
    # Create sample data
    create_sample_data()
    
    print("Database initialization complete!")

if __name__ == "__main__":
    main()
