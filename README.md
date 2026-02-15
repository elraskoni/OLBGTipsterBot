# TipsterBot


python start_app.py


A comprehensive betting tipster management system built with React and FastAPI. Track tipster performance, manage bets, and handle profit splits with real-time data from Betfair API.

## Features

- **Dashboard**: Real-time statistics and performance metrics
- **Tipster Management**: Track multiple tipsters with detailed statistics
- **Bet Logging**: Complete history of all placed bets with P&L tracking
- **Profit Splits**: Automated profit distribution (87.5% / 12.5%)
- **Betfair Integration**: Real-time odds and betting operations
- **Settings Management**: Configurable betting parameters and API credentials

## Tech Stack

### Backend
- **FastAPI**: Modern, fast web framework for building APIs
- **SQLAlchemy**: SQL toolkit and ORM
- **MySQL**: Database for data persistence
- **Pydantic**: Data validation using Python type annotations

### Frontend
- **React**: UI library with TypeScript
- **Vite**: Fast build tool and development server
- **Tailwind CSS**: Utility-first CSS framework
- **shadcn/ui**: Beautiful, accessible UI components
- **Lucide React**: Beautiful & consistent icon toolkit

## Database Configuration

```
HOST: 127.0.0.1:3306
DB: TipsterBotDB
USER: root
PW: OLBGTipster2025
```

## Quick Start

### Option 1: Start Both Servers Together
```bash
python start_app.py
```

### Option 2: Start Servers Separately

**Terminal 1 - Backend:**
```bash
python start_backend.py
```

**Terminal 2 - Frontend:**
```bash
python start_frontend.py
```

### Option 3: Manual Setup

**Backend:**
```bash
cd src/app/backend
pip install -r requirements.txt
python init_db.py  # Initialize database with sample data
uvicorn server:app --reload --host 0.0.0.0 --port 8000
```

**Frontend:**
```bash
cd src/app/frontend
npm install
npm run dev
```

## Database Schema

### Tipsters Table
- Store tipster information and statistical data
- URL, total bets, money bet, P&L, ROI, strike rate
- Automatic statistics calculation from bet log

### Bet Log Table
- Individual bet records linked to tipsters
- Bet details, odds, amounts, success status
- Event information and market types

### Profit Splits Table
- Monthly profit distribution tracking
- Marko (87.5%) and Joseph (12.5%) shares
- Transfer status and fee tracking

### Settings Table
- Application configuration
- Betfair API credentials
- Betting parameters and percentages

## API Endpoints

### Tipsters
- `GET /tipsters` - Get all tipsters
- `GET /tipsters/{id}` - Get specific tipster
- `POST /tipsters` - Create new tipster
- `PUT /tipsters/{id}` - Update tipster
- `DELETE /tipsters/{id}` - Delete tipster

### Bet Log
- `GET /bet-log` - Get all bets
- `GET /bet-log/{id}` - Get specific bet
- `POST /bet-log` - Create new bet
- `PUT /bet-log/{id}` - Update bet
- `DELETE /bet-log/{id}` - Delete bet

### Profit Splits
- `GET /profit-splits` - Get all profit splits
- `GET /profit-splits/{id}` - Get specific profit split
- `POST /profit-splits` - Create new profit split
- `PUT /profit-splits/{id}` - Update profit split

### Settings
- `GET /settings` - Get all settings
- `GET /settings/{key}` - Get specific setting
- `POST /settings` - Create/update setting

### Dashboard
- `GET /dashboard/stats` - Get dashboard statistics

## Betfair API Integration

The application includes a comprehensive Betfair API integration module with support for:

- Authentication and session management
- Account funds retrieval
- Market catalogue and race cards
- Real-time odds and market books
- Bet placement and order management
- Race results and settlement

## Project Structure

```
TipsterBot/
├── src/
│   └── app/
│       ├── backend/
│       │   ├── db.py              # Database models and connection
│       │   ├── server.py          # FastAPI application
│       │   ├── betfair.py         # Betfair API integration
│       │   ├── init_db.py         # Database initialization
│       │   └── requirements.txt   # Python dependencies
│       └── frontend/
│           ├── src/
│           │   ├── components/    # React components
│           │   ├── pages/         # Page components
│           │   ├── lib/           # Utilities and API service
│           │   └── hooks/         # Custom React hooks
│           └── package.json       # Node.js dependencies
├── start_app.py                   # Application startup script
└── README.md                      # This file
```

## License

This project is licensed under the MIT License.