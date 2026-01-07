"""
Configuration for stock data fetching.
"""

# Company tickers with their current and historical symbols
# Format: { "display_name": { "current": "TICKER", "historical": ["OLD_TICKER", ...] } }
COMPANIES = {
    "Shell": {
        "ticker": "SHEL",
        "historical_tickers": ["RDS-A"],  # Changed in 2022
        "exchange": "NYSE"
    },
    "Exxon Mobil": {
        "ticker": "XOM",
        "historical_tickers": [],
        "exchange": "NYSE"
    },
    "Repsol": {
        "ticker": "REP.MC",  # Madrid Stock Exchange
        "historical_tickers": [],
        "exchange": "BME"
    },
    "Chevron": {
        "ticker": "CVX",
        "historical_tickers": [],
        "exchange": "NYSE"
    },
    "TotalEnergies": {
        "ticker": "TTE",
        "historical_tickers": ["TOT"],  # Changed in 2021
        "exchange": "NYSE"
    },
    "BP": {
        "ticker": "BP",
        "historical_tickers": [],
        "exchange": "NYSE"
    },
    "ConocoPhillips": {
        "ticker": "COP",
        "historical_tickers": [],
        "exchange": "NYSE"
    },
    "Var Energi": {
        "ticker": "VAR.OL",  # Oslo Stock Exchange
        "historical_tickers": [],
        "exchange": "OSL",
        "note": "IPO in 2022 - limited historical data"
    }
}

# Data fetching settings
DATA_YEARS = 20
OUTPUT_DIR = "data"

# Alpha Vantage API settings
# Get your free API key at: https://www.alphavantage.co/support/#api-key
# Set via environment variable, Streamlit secrets, or directly here
import os

def get_api_key():
    """Get API key from environment, Streamlit secrets, or default."""
    # Try environment variable first
    key = os.environ.get("ALPHA_VANTAGE_API_KEY", "")
    if key:
        return key

    # Try Streamlit secrets (for cloud deployment)
    try:
        import streamlit as st
        if hasattr(st, 'secrets') and 'ALPHA_VANTAGE_API_KEY' in st.secrets:
            return st.secrets['ALPHA_VANTAGE_API_KEY']
    except:
        pass

    return ""

ALPHA_VANTAGE_API_KEY = get_api_key()

# Rate limiting: Free tier = 25 requests/day, 5 requests/minute
ALPHA_VANTAGE_RATE_LIMIT_SECONDS = 12  # Wait between requests to stay under 5/min
