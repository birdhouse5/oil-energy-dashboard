#!/usr/bin/env python3
"""
Main script to fetch all stock data for the configured companies.
Run this to populate the data/ directory with CSV files.
"""

import os
import sys
import pandas as pd
from datetime import datetime

from config import COMPANIES, DATA_YEARS, OUTPUT_DIR, ALPHA_VANTAGE_API_KEY
from data_fetcher import fetch_all_data


def main():
    print("=" * 60)
    print("Stock Data Fetcher - Oil & Energy Companies")
    print("=" * 60)
    print(f"Fetching {DATA_YEARS} years of data for {len(COMPANIES)} companies")
    print(f"Output directory: {OUTPUT_DIR}/")

    # Check Alpha Vantage API key
    if ALPHA_VANTAGE_API_KEY:
        print(f"Alpha Vantage API: ENABLED (28 years of P/E data)")
    else:
        print(f"Alpha Vantage API: DISABLED (limited P/E data)")
        print(f"  To enable, set ALPHA_VANTAGE_API_KEY environment variable")
        print(f"  Get free key at: https://www.alphavantage.co/support/#api-key")

    print("=" * 60)

    # Create output directory
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    # Track results
    all_prices = []
    all_dividends = []
    all_earnings = []
    all_pe = []
    summary = []

    for company_name, company_info in COMPANIES.items():
        ticker = company_info['ticker']

        try:
            results = fetch_all_data(
                ticker=ticker,
                company_name=company_name,
                years=DATA_YEARS,
                output_dir=OUTPUT_DIR,
                use_alpha_vantage=bool(ALPHA_VANTAGE_API_KEY)
            )

            # Collect for combined files
            if 'prices' in results:
                df = results['prices'].copy()
                df['Company'] = company_name
                all_prices.append(df)

            if 'dividends' in results:
                df = results['dividends'].copy()
                df['Company'] = company_name
                all_dividends.append(df)

            if 'earnings' in results:
                df = results['earnings'].copy()
                df['Company'] = company_name
                all_earnings.append(df)

            if 'pe' in results:
                df = results['pe'].copy()
                df['Company'] = company_name
                all_pe.append(df)

            # Summary stats
            summary.append({
                'Company': company_name,
                'Ticker': ticker,
                'Price_Records': len(results.get('prices', [])),
                'Dividend_Records': len(results.get('dividends', [])),
                'EPS_Records': len(results.get('earnings', [])),
                'PE_Records': len(results.get('pe', [])),
                'Status': 'OK'
            })

        except Exception as e:
            print(f"  ERROR fetching {company_name}: {e}")
            summary.append({
                'Company': company_name,
                'Ticker': ticker,
                'Price_Records': 0,
                'Dividend_Records': 0,
                'EPS_Records': 0,
                'PE_Records': 0,
                'Status': f'ERROR: {e}'
            })

    # Save combined files
    print("\n" + "=" * 60)
    print("Creating combined data files...")

    if all_prices:
        combined_prices = pd.concat(all_prices, ignore_index=True)
        combined_prices.to_csv(os.path.join(OUTPUT_DIR, 'all_prices.csv'), index=False)
        print(f"  Saved combined prices: {len(combined_prices)} records")

    if all_dividends:
        combined_dividends = pd.concat(all_dividends, ignore_index=True)
        combined_dividends.to_csv(os.path.join(OUTPUT_DIR, 'all_dividends.csv'), index=False)
        print(f"  Saved combined dividends: {len(combined_dividends)} records")

    if all_earnings:
        combined_earnings = pd.concat(all_earnings, ignore_index=True)
        combined_earnings.to_csv(os.path.join(OUTPUT_DIR, 'all_earnings.csv'), index=False)
        print(f"  Saved combined earnings: {len(combined_earnings)} records")

    if all_pe:
        combined_pe = pd.concat(all_pe, ignore_index=True)
        combined_pe.to_csv(os.path.join(OUTPUT_DIR, 'all_pe.csv'), index=False)
        print(f"  Saved combined P/E ratios: {len(combined_pe)} records")

    # Save summary
    summary_df = pd.DataFrame(summary)
    summary_df.to_csv(os.path.join(OUTPUT_DIR, 'fetch_summary.csv'), index=False)

    # Print summary
    print("\n" + "=" * 60)
    print("FETCH SUMMARY")
    print("=" * 60)
    print(summary_df.to_string(index=False))
    print("\n" + "=" * 60)
    print(f"Data saved to {OUTPUT_DIR}/ directory")
    print(f"Run 'streamlit run dashboard.py' to view the dashboard")
    print("=" * 60)


if __name__ == "__main__":
    main()
