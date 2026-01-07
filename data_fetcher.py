"""
Data fetching module using yfinance and Alpha Vantage.
Fetches historical prices, dividends, and financial data.
"""

import yfinance as yf
import pandas as pd
import requests
import time
from datetime import datetime, timedelta
from typing import Optional
import os

from config import ALPHA_VANTAGE_API_KEY, ALPHA_VANTAGE_RATE_LIMIT_SECONDS


def fetch_price_history(ticker: str, years: int = 20) -> pd.DataFrame:
    """
    Fetch historical daily prices for a ticker.

    Returns DataFrame with columns: Date, Open, High, Low, Close, Volume, Adj Close
    """
    end_date = datetime.now()
    start_date = end_date - timedelta(days=years * 365)

    stock = yf.Ticker(ticker)
    df = stock.history(start=start_date, end=end_date, auto_adjust=False)

    if df.empty:
        print(f"  Warning: No price data found for {ticker}")
        return pd.DataFrame()

    df = df.reset_index()
    df['Ticker'] = ticker

    # Keep relevant columns
    columns = ['Date', 'Open', 'High', 'Low', 'Close', 'Adj Close', 'Volume', 'Ticker']
    available_cols = [c for c in columns if c in df.columns]

    return df[available_cols]


def fetch_dividend_history(ticker: str, years: int = 20) -> pd.DataFrame:
    """
    Fetch historical dividend payments.

    Returns DataFrame with columns: Date, Dividend
    """
    end_date = datetime.now()
    start_date = end_date - timedelta(days=years * 365)

    stock = yf.Ticker(ticker)
    dividends = stock.dividends

    if dividends.empty:
        print(f"  Warning: No dividend data found for {ticker}")
        return pd.DataFrame()

    # Filter to date range
    dividends = dividends[dividends.index >= start_date.strftime('%Y-%m-%d')]

    df = dividends.reset_index()
    df.columns = ['Date', 'Dividend']
    df['Ticker'] = ticker

    return df


def fetch_alpha_vantage_earnings(ticker: str, api_key: str = None) -> pd.DataFrame:
    """
    Fetch historical quarterly earnings (EPS) from Alpha Vantage.

    Returns DataFrame with columns: Date, reportedEPS, estimatedEPS, surprise, surprisePercentage
    Alpha Vantage provides ~28 years of quarterly EPS data.
    """
    if api_key is None:
        api_key = ALPHA_VANTAGE_API_KEY

    if not api_key:
        print(f"  Warning: No Alpha Vantage API key configured. Skipping EPS fetch.")
        return pd.DataFrame()

    # Alpha Vantage uses standard tickers (no exchange suffix)
    av_ticker = ticker.split('.')[0] if '.' in ticker else ticker

    url = f"https://www.alphavantage.co/query?function=EARNINGS&symbol={av_ticker}&apikey={api_key}"

    try:
        response = requests.get(url, timeout=30)
        data = response.json()

        # Check for errors
        if "Error Message" in data:
            print(f"  Warning: Alpha Vantage error for {ticker}: {data['Error Message']}")
            return pd.DataFrame()

        if "Note" in data:
            print(f"  Warning: Alpha Vantage rate limit reached. Try again later.")
            return pd.DataFrame()

        if "quarterlyEarnings" not in data:
            print(f"  Warning: No quarterly earnings data from Alpha Vantage for {ticker}")
            return pd.DataFrame()

        # Parse quarterly earnings
        quarterly = data["quarterlyEarnings"]
        df = pd.DataFrame(quarterly)

        # Convert date column
        df['Date'] = pd.to_datetime(df['fiscalDateEnding'])

        # Convert numeric columns
        for col in ['reportedEPS', 'estimatedEPS', 'surprise', 'surprisePercentage']:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors='coerce')

        df['Ticker'] = ticker

        # Sort by date descending (most recent first)
        df = df.sort_values('Date', ascending=False)

        return df

    except requests.exceptions.RequestException as e:
        print(f"  Warning: Network error fetching Alpha Vantage data for {ticker}: {e}")
        return pd.DataFrame()
    except Exception as e:
        print(f"  Warning: Error parsing Alpha Vantage data for {ticker}: {e}")
        return pd.DataFrame()


def calculate_ttm_eps(earnings_df: pd.DataFrame, as_of_date: datetime) -> Optional[float]:
    """
    Calculate Trailing Twelve Month EPS as of a specific date.
    Sums the 4 most recent quarterly EPS values before the given date.
    """
    if earnings_df.empty or 'reportedEPS' not in earnings_df.columns:
        return None

    # Filter to earnings before the given date
    mask = earnings_df['Date'] <= pd.to_datetime(as_of_date)
    prior_earnings = earnings_df[mask].sort_values('Date', ascending=False)

    if len(prior_earnings) < 4:
        return None

    # Sum the 4 most recent quarters
    ttm_eps = prior_earnings['reportedEPS'].head(4).sum()

    return ttm_eps if pd.notna(ttm_eps) else None


def calculate_historical_pe_alpha_vantage(
    ticker: str,
    prices_df: pd.DataFrame,
    earnings_df: pd.DataFrame,
    years: int = 20
) -> pd.DataFrame:
    """
    Calculate historical P/E ratios using Alpha Vantage EPS data.

    For each quarter's earnings report date, calculates:
    P/E = Price / Trailing 12-Month EPS
    """
    pe_data = []

    if earnings_df.empty or prices_df.empty:
        return pd.DataFrame()

    # Prepare prices (timezone-naive for comparison)
    prices_copy = prices_df.copy()
    prices_copy['Date'] = pd.to_datetime(prices_copy['Date'])
    if prices_copy['Date'].dt.tz is not None:
        prices_copy['Date'] = prices_copy['Date'].dt.tz_localize(None)

    # Calculate cutoff date
    cutoff_date = datetime.now() - timedelta(days=years * 365)

    # For each quarter, calculate P/E
    for _, row in earnings_df.iterrows():
        earnings_date = row['Date']

        # Skip if before cutoff
        if earnings_date < pd.to_datetime(cutoff_date):
            continue

        # Calculate TTM EPS as of this date
        ttm_eps = calculate_ttm_eps(earnings_df, earnings_date)

        if ttm_eps is None or ttm_eps <= 0:
            continue

        # Get price closest to earnings date
        earnings_date_naive = earnings_date
        if hasattr(earnings_date, 'tzinfo') and earnings_date.tzinfo is not None:
            earnings_date_naive = earnings_date.tz_localize(None)

        # Find closest price on or before earnings date
        mask = prices_copy['Date'] <= earnings_date_naive
        closest_prices = prices_copy[mask]

        if closest_prices.empty:
            continue

        price = closest_prices.iloc[-1]['Close']

        if price <= 0:
            continue

        pe_ratio = price / ttm_eps

        pe_data.append({
            'Date': earnings_date,
            'Price': price,
            'TTM_EPS': ttm_eps,
            'PE_Ratio': pe_ratio,
            'Ticker': ticker,
            'Source': 'AlphaVantage'
        })

    return pd.DataFrame(pe_data)


def fetch_financials(ticker: str) -> dict:
    """
    Fetch quarterly financial data for EPS calculation.

    Returns dict with quarterly earnings data.
    """
    stock = yf.Ticker(ticker)

    result = {
        'quarterly_earnings': None,
        'quarterly_income': None,
        'info': None
    }

    # Try to get quarterly earnings (includes EPS directly)
    try:
        earnings = stock.quarterly_earnings
        if earnings is not None and not earnings.empty:
            result['quarterly_earnings'] = earnings.reset_index()
    except Exception as e:
        print(f"  Warning: Could not fetch quarterly earnings for {ticker}: {e}")

    # Get quarterly income statement for backup calculation
    try:
        income = stock.quarterly_income_stmt
        if income is not None and not income.empty:
            result['quarterly_income'] = income
    except Exception as e:
        print(f"  Warning: Could not fetch income statement for {ticker}: {e}")

    # Get current info (includes trailing PE, EPS, shares outstanding)
    try:
        result['info'] = stock.info
    except Exception as e:
        print(f"  Warning: Could not fetch info for {ticker}: {e}")

    return result


def calculate_historical_pe(ticker: str, prices_df: pd.DataFrame, years: int = 20) -> pd.DataFrame:
    """
    Calculate historical P/E ratios using quarterly earnings data.

    P/E = Price / Trailing 12-Month EPS
    """
    stock = yf.Ticker(ticker)

    pe_data = []

    # Alternative: Use income statement data
    try:
        income_stmt = stock.quarterly_income_stmt

        if income_stmt is not None and not income_stmt.empty:
            # Get Net Income and calculate TTM
            if 'Net Income' in income_stmt.index:
                net_income = income_stmt.loc['Net Income']

                # Get shares outstanding from balance sheet or info
                shares = None
                try:
                    info = stock.info
                    shares = info.get('sharesOutstanding', None)
                except:
                    pass

                if shares and shares > 0:
                    # Prepare prices for comparison (make timezone-naive)
                    if not prices_df.empty:
                        prices_copy = prices_df.copy()
                        prices_copy['Date'] = pd.to_datetime(prices_copy['Date']).dt.tz_localize(None)

                    for i, (date, ni) in enumerate(net_income.items()):
                        if pd.isna(ni):
                            continue

                        # Calculate TTM net income (sum of last 4 quarters)
                        if i + 4 <= len(net_income):
                            ttm_ni = net_income.iloc[i:i+4].sum()
                            ttm_eps = ttm_ni / shares

                            # Get price closest to this date
                            if not prices_df.empty:
                                # Convert earnings date to timezone-naive
                                price_date = pd.to_datetime(date)
                                if price_date.tzinfo is not None:
                                    price_date = price_date.tz_localize(None)

                                closest_price = prices_copy[prices_copy['Date'] <= price_date]

                                if not closest_price.empty:
                                    price = closest_price.iloc[-1]['Close']
                                    if ttm_eps > 0:  # Only calculate for positive earnings
                                        pe = price / ttm_eps
                                        pe_data.append({
                                            'Date': date,
                                            'Price': price,
                                            'TTM_EPS': ttm_eps,
                                            'PE_Ratio': pe,
                                            'Ticker': ticker
                                        })
    except Exception as e:
        print(f"  Warning: Could not calculate P/E for {ticker}: {e}")

    # If we couldn't calculate historical P/E, try to at least get current
    if not pe_data:
        try:
            info = stock.info
            current_pe = info.get('trailingPE', None)
            current_eps = info.get('trailingEps', None)
            current_price = info.get('currentPrice', info.get('regularMarketPrice', None))

            if current_pe and current_price:
                pe_data.append({
                    'Date': datetime.now(),
                    'Price': current_price,
                    'TTM_EPS': current_eps if current_eps else (current_price / current_pe if current_pe else None),
                    'PE_Ratio': current_pe,
                    'Ticker': ticker
                })
        except Exception as e:
            print(f"  Warning: Could not get current P/E for {ticker}: {e}")

    return pd.DataFrame(pe_data)


def fetch_all_data(
    ticker: str,
    company_name: str,
    years: int = 20,
    output_dir: str = "data",
    use_alpha_vantage: bool = True
) -> dict:
    """
    Fetch all data for a single ticker and save to CSV files.

    Args:
        ticker: Stock ticker symbol
        company_name: Display name for the company
        years: Number of years of historical data
        output_dir: Directory to save CSV files
        use_alpha_vantage: If True, use Alpha Vantage for EPS/P/E data
    """
    print(f"\nFetching data for {company_name} ({ticker})...")

    # Create output directory if needed
    os.makedirs(output_dir, exist_ok=True)

    results = {}

    # Fetch prices
    print(f"  Fetching price history...")
    prices_df = fetch_price_history(ticker, years)
    if not prices_df.empty:
        prices_file = os.path.join(output_dir, f"{ticker.replace('.', '_')}_prices.csv")
        prices_df.to_csv(prices_file, index=False)
        results['prices'] = prices_df
        print(f"  Saved {len(prices_df)} price records to {prices_file}")

    # Fetch dividends
    print(f"  Fetching dividend history...")
    dividends_df = fetch_dividend_history(ticker, years)
    if not dividends_df.empty:
        div_file = os.path.join(output_dir, f"{ticker.replace('.', '_')}_dividends.csv")
        dividends_df.to_csv(div_file, index=False)
        results['dividends'] = dividends_df
        print(f"  Saved {len(dividends_df)} dividend records to {div_file}")

    # Fetch EPS and calculate P/E ratios
    pe_df = pd.DataFrame()

    if use_alpha_vantage and ALPHA_VANTAGE_API_KEY:
        print(f"  Fetching EPS from Alpha Vantage...")
        earnings_df = fetch_alpha_vantage_earnings(ticker)

        if not earnings_df.empty:
            # Save earnings data
            earnings_file = os.path.join(output_dir, f"{ticker.replace('.', '_')}_earnings.csv")
            earnings_df.to_csv(earnings_file, index=False)
            results['earnings'] = earnings_df
            print(f"  Saved {len(earnings_df)} earnings records to {earnings_file}")

            # Calculate P/E from Alpha Vantage data
            print(f"  Calculating P/E ratios from Alpha Vantage EPS...")
            pe_df = calculate_historical_pe_alpha_vantage(ticker, prices_df, earnings_df, years)

            # Rate limit for Alpha Vantage (free tier: 5 calls/min)
            time.sleep(ALPHA_VANTAGE_RATE_LIMIT_SECONDS)

    # Fallback to yfinance if no Alpha Vantage data
    if pe_df.empty:
        print(f"  Calculating P/E ratios from yfinance (fallback)...")
        pe_df = calculate_historical_pe(ticker, prices_df, years)

    if not pe_df.empty:
        pe_file = os.path.join(output_dir, f"{ticker.replace('.', '_')}_pe.csv")
        pe_df.to_csv(pe_file, index=False)
        results['pe'] = pe_df
        print(f"  Saved {len(pe_df)} P/E records to {pe_file}")

    return results
