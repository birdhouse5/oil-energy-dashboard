#!/usr/bin/env python3
"""
Interactive dashboard for viewing stock data.
Run with: streamlit run dashboard.py
"""

import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import os
from datetime import datetime, timedelta

from config import COMPANIES, OUTPUT_DIR

# Color palette for statistical overlays
STAT_COLORS = {
    'mean': 'rgba(100, 100, 100, 0.8)',
    'band': 'rgba(150, 150, 150, 0.2)',
    'min': 'rgba(0, 150, 0, 0.6)',
    'max': 'rgba(200, 0, 0, 0.6)'
}

# Page config
st.set_page_config(
    page_title="Oil & Energy Stock Dashboard",
    page_icon="📊",
    layout="wide"
)


@st.cache_data
def load_data():
    """Load all CSV data files."""
    data = {}

    prices_file = os.path.join(OUTPUT_DIR, 'all_prices.csv')
    dividends_file = os.path.join(OUTPUT_DIR, 'all_dividends.csv')
    pe_file = os.path.join(OUTPUT_DIR, 'all_pe.csv')

    if os.path.exists(prices_file):
        data['prices'] = pd.read_csv(prices_file)
        data['prices']['Date'] = pd.to_datetime(data['prices']['Date'], utc=True).dt.tz_localize(None)
    else:
        data['prices'] = pd.DataFrame()

    if os.path.exists(dividends_file):
        data['dividends'] = pd.read_csv(dividends_file)
        data['dividends']['Date'] = pd.to_datetime(data['dividends']['Date'], utc=True).dt.tz_localize(None)
    else:
        data['dividends'] = pd.DataFrame()

    if os.path.exists(pe_file):
        data['pe'] = pd.read_csv(pe_file)
        data['pe']['Date'] = pd.to_datetime(data['pe']['Date'], utc=True).dt.tz_localize(None)
    else:
        data['pe'] = pd.DataFrame()

    return data


def create_price_chart(df: pd.DataFrame, companies: list, normalize: bool = False, show_stats: bool = True) -> go.Figure:
    """Create price chart for selected companies with optional moving average overlays."""
    filtered = df[df['Company'].isin(companies)].copy()

    if filtered.empty:
        return go.Figure()

    # Sort by date for MA calculation
    filtered = filtered.sort_values(['Company', 'Date'])

    if normalize:
        # Normalize to 100 at start for comparison
        for company in companies:
            mask = filtered['Company'] == company
            company_data = filtered[mask].sort_values('Date')
            if not company_data.empty:
                first_price = company_data['Close'].iloc[0]
                if first_price > 0:
                    filtered.loc[mask, 'Close'] = (filtered.loc[mask, 'Close'] / first_price) * 100

    fig = px.line(
        filtered,
        x='Date',
        y='Close',
        color='Company',
        title='Stock Price History' + (' (Normalized to 100)' if normalize else '') + (' with 50/200-day MA' if show_stats else ''),
        labels={'Close': 'Price (Normalized)' if normalize else 'Price', 'Date': ''}
    )

    # Add moving averages per company
    if show_stats:
        colors = px.colors.qualitative.Plotly
        for i, company in enumerate(companies):
            company_data = filtered[filtered['Company'] == company].copy()
            if company_data.empty or len(company_data) < 50:
                continue

            company_data = company_data.sort_values('Date')
            color = colors[i % len(colors)]

            # 50-day MA
            company_data['MA50'] = company_data['Close'].rolling(window=50).mean()
            fig.add_trace(go.Scatter(
                x=company_data['Date'],
                y=company_data['MA50'],
                mode='lines',
                name=f'{company} 50-day MA',
                line=dict(color=color, width=1, dash='dash'),
                showlegend=False,
                hovertemplate='50-day MA: %{y:.2f}<extra></extra>'
            ))

            # 200-day MA (if enough data)
            if len(company_data) >= 200:
                company_data['MA200'] = company_data['Close'].rolling(window=200).mean()
                fig.add_trace(go.Scatter(
                    x=company_data['Date'],
                    y=company_data['MA200'],
                    mode='lines',
                    name=f'{company} 200-day MA',
                    line=dict(color=color, width=1, dash='dot'),
                    showlegend=False,
                    hovertemplate='200-day MA: %{y:.2f}<extra></extra>'
                ))

    fig.update_layout(
        hovermode='x unified',
        legend=dict(orientation='h', yanchor='bottom', y=1.02, xanchor='right', x=1)
    )

    return fig


def create_dividend_chart(df: pd.DataFrame, companies: list) -> go.Figure:
    """Create dividend line chart for selected companies."""
    filtered = df[df['Company'].isin(companies)].copy()

    if filtered.empty:
        return go.Figure()

    # Sort by date for proper line chart
    filtered = filtered.sort_values('Date')

    fig = px.line(
        filtered,
        x='Date',
        y='Dividend',
        color='Company',
        title='Dividend Payments Over Time',
        labels={'Dividend': 'Dividend per Share', 'Date': ''},
        markers=True
    )

    fig.update_layout(
        hovermode='x unified',
        legend=dict(orientation='h', yanchor='bottom', y=1.02, xanchor='right', x=1)
    )

    return fig


def create_dividend_yield_chart(dividends_df: pd.DataFrame, prices_df: pd.DataFrame, companies: list) -> go.Figure:
    """Create dividend yield chart (annual dividend / price) for selected companies."""

    if dividends_df.empty or prices_df.empty:
        return go.Figure()

    yield_data = []

    for company in companies:
        company_divs = dividends_df[dividends_df['Company'] == company].copy()
        company_prices = prices_df[prices_df['Company'] == company].copy()

        if company_divs.empty or company_prices.empty:
            continue

        # Calculate trailing 12-month dividend for each quarter
        company_divs = company_divs.sort_values('Date')
        company_prices = company_prices.sort_values('Date')

        # Group dividends by year
        company_divs['Year'] = company_divs['Date'].dt.year
        annual_divs = company_divs.groupby('Year')['Dividend'].sum().reset_index()

        for _, row in annual_divs.iterrows():
            year = int(row['Year'])
            annual_div = row['Dividend']

            # Get year-end price (or closest available)
            year_prices = company_prices[company_prices['Date'].dt.year == year]
            if year_prices.empty:
                continue

            year_end_price = year_prices.iloc[-1]['Close']

            if year_end_price > 0:
                div_yield = (annual_div / year_end_price) * 100
                yield_data.append({
                    'Year': year,
                    'Date': pd.Timestamp(year=year, month=12, day=31),
                    'Dividend_Yield': div_yield,
                    'Annual_Dividend': annual_div,
                    'Price': year_end_price,
                    'Company': company
                })

    if not yield_data:
        return go.Figure()

    yield_df = pd.DataFrame(yield_data)

    fig = px.line(
        yield_df,
        x='Date',
        y='Dividend_Yield',
        color='Company',
        title='Dividend Yield % (Annual Dividend / Year-End Price)',
        labels={'Dividend_Yield': 'Dividend Yield %', 'Date': ''},
        markers=True
    )

    # Add moving averages per company (annual data - use 3 and 5 year MA)
    colors = px.colors.qualitative.Plotly
    for i, company in enumerate(companies):
        company_data = yield_df[yield_df['Company'] == company].copy()
        if company_data.empty or len(company_data) < 3:
            continue

        company_data = company_data.sort_values('Date')
        color = colors[i % len(colors)]

        # 3-year MA
        if len(company_data) >= 3:
            company_data['MA3Y'] = company_data['Dividend_Yield'].rolling(window=3).mean()
            fig.add_trace(go.Scatter(
                x=company_data['Date'],
                y=company_data['MA3Y'],
                mode='lines',
                name=f'{company} 3Y MA',
                line=dict(color=color, width=2, dash='dash'),
                showlegend=False,
                hovertemplate='3-Year MA: %{y:.1f}%<extra></extra>'
            ))

        # 5-year MA
        if len(company_data) >= 5:
            company_data['MA5Y'] = company_data['Dividend_Yield'].rolling(window=5).mean()
            fig.add_trace(go.Scatter(
                x=company_data['Date'],
                y=company_data['MA5Y'],
                mode='lines',
                name=f'{company} 5Y MA',
                line=dict(color=color, width=2, dash='dot'),
                showlegend=False,
                hovertemplate='5-Year MA: %{y:.1f}%<extra></extra>'
            ))

    fig.update_layout(
        hovermode='x unified',
        legend=dict(orientation='h', yanchor='bottom', y=1.02, xanchor='right', x=1),
        yaxis_ticksuffix='%'
    )

    return fig


def create_pe_chart(df: pd.DataFrame, companies: list, show_stats: bool = True) -> go.Figure:
    """Create P/E ratio chart for selected companies with moving average overlays."""
    filtered = df[df['Company'].isin(companies)].copy()

    if filtered.empty:
        return go.Figure()

    # Sort by date for MA calculation
    filtered = filtered.sort_values(['Company', 'Date'])

    fig = px.line(
        filtered,
        x='Date',
        y='PE_Ratio',
        color='Company',
        title='P/E Ratio History' + (' with 4/8-quarter MA' if show_stats else ''),
        labels={'PE_Ratio': 'P/E Ratio', 'Date': ''},
        markers=True
    )

    # Add moving averages per company (quarterly data)
    if show_stats:
        colors = px.colors.qualitative.Plotly

        for i, company in enumerate(companies):
            company_data = filtered[filtered['Company'] == company].copy()
            if company_data.empty or len(company_data) < 4:
                continue

            company_data = company_data.sort_values('Date')
            color = colors[i % len(colors)]

            # 4-quarter MA (1 year)
            if len(company_data) >= 4:
                company_data['MA4Q'] = company_data['PE_Ratio'].rolling(window=4).mean()
                fig.add_trace(go.Scatter(
                    x=company_data['Date'],
                    y=company_data['MA4Q'],
                    mode='lines',
                    name=f'{company} 4Q MA',
                    line=dict(color=color, width=2, dash='dash'),
                    showlegend=False,
                    hovertemplate='4-Quarter MA: %{y:.1f}<extra></extra>'
                ))

            # 8-quarter MA (2 years)
            if len(company_data) >= 8:
                company_data['MA8Q'] = company_data['PE_Ratio'].rolling(window=8).mean()
                fig.add_trace(go.Scatter(
                    x=company_data['Date'],
                    y=company_data['MA8Q'],
                    mode='lines',
                    name=f'{company} 8Q MA',
                    line=dict(color=color, width=2, dash='dot'),
                    showlegend=False,
                    hovertemplate='8-Quarter MA: %{y:.1f}<extra></extra>'
                ))

    fig.update_layout(
        hovermode='x unified',
        legend=dict(orientation='h', yanchor='bottom', y=1.02, xanchor='right', x=1)
    )

    return fig


def create_annual_dividend_chart(df: pd.DataFrame, companies: list) -> go.Figure:
    """Create annual dividend yield chart."""
    filtered = df[df['Company'].isin(companies)].copy()

    if filtered.empty:
        return go.Figure()

    # Aggregate by year
    filtered['Year'] = filtered['Date'].dt.year
    annual = filtered.groupby(['Year', 'Company'])['Dividend'].sum().reset_index()

    fig = px.bar(
        annual,
        x='Year',
        y='Dividend',
        color='Company',
        title='Annual Dividend Payments',
        labels={'Dividend': 'Total Annual Dividend', 'Year': ''},
        barmode='group'
    )

    fig.update_layout(
        legend=dict(orientation='h', yanchor='bottom', y=1.02, xanchor='right', x=1)
    )

    return fig


def calculate_metrics(prices_df: pd.DataFrame, dividends_df: pd.DataFrame, pe_df: pd.DataFrame, company: str) -> dict:
    """Calculate summary metrics for a company."""
    metrics = {}

    # Price metrics
    company_prices = prices_df[prices_df['Company'] == company].sort_values('Date')
    if not company_prices.empty:
        metrics['current_price'] = company_prices['Close'].iloc[-1]
        metrics['price_52w_high'] = company_prices[company_prices['Date'] >= datetime.now() - timedelta(days=365)]['Close'].max()
        metrics['price_52w_low'] = company_prices[company_prices['Date'] >= datetime.now() - timedelta(days=365)]['Close'].min()

        # Calculate returns
        if len(company_prices) > 252:  # ~1 year of trading days
            metrics['return_1y'] = (company_prices['Close'].iloc[-1] / company_prices['Close'].iloc[-252] - 1) * 100
        if len(company_prices) > 252 * 5:  # ~5 years
            metrics['return_5y'] = (company_prices['Close'].iloc[-1] / company_prices['Close'].iloc[-252*5] - 1) * 100

    # Dividend metrics
    company_dividends = dividends_df[dividends_df['Company'] == company]
    if not company_dividends.empty:
        recent_divs = company_dividends[company_dividends['Date'] >= datetime.now() - timedelta(days=365)]
        metrics['annual_dividend'] = recent_divs['Dividend'].sum()
        if 'current_price' in metrics and metrics['current_price'] > 0:
            metrics['dividend_yield'] = (metrics['annual_dividend'] / metrics['current_price']) * 100

    # P/E metrics
    company_pe = pe_df[pe_df['Company'] == company].sort_values('Date')
    if not company_pe.empty:
        metrics['current_pe'] = company_pe['PE_Ratio'].iloc[-1]
        metrics['avg_pe'] = company_pe['PE_Ratio'].mean()

    return metrics


def main():
    st.title("📊 Oil & Energy Stock Dashboard")
    st.markdown("Historical analysis of major oil and energy companies")

    # Load data
    data = load_data()

    # Check if data exists
    if data['prices'].empty and data['dividends'].empty and data['pe'].empty:
        st.error("No data found! Please run `python fetch_data.py` first to download the data.")
        st.code("python fetch_data.py", language="bash")
        return

    # Sidebar controls
    st.sidebar.header("📈 Controls")

    # Company selection
    available_companies = list(COMPANIES.keys())
    if not data['prices'].empty:
        available_companies = data['prices']['Company'].unique().tolist()

    selected_companies = st.sidebar.multiselect(
        "Select Companies",
        options=available_companies,
        default=available_companies[:4] if len(available_companies) > 4 else available_companies
    )

    if not selected_companies:
        st.warning("Please select at least one company")
        return

    # Metric selection
    st.sidebar.subheader("Metrics to Display")
    show_price = st.sidebar.checkbox("Price", value=True)
    show_dividends = st.sidebar.checkbox("Dividends", value=True)
    show_pe = st.sidebar.checkbox("P/E Ratio", value=True)

    # Chart options
    st.sidebar.subheader("Chart Options")
    show_stats = st.sidebar.checkbox("Show Moving Averages", value=True)
    if show_price:
        normalize_prices = st.sidebar.checkbox("Normalize Prices (Base 100)", value=False)

    # Date range filter
    st.sidebar.subheader("Date Range")
    if not data['prices'].empty:
        min_date = data['prices']['Date'].min().date()
        max_date = data['prices']['Date'].max().date()

        date_range = st.sidebar.date_input(
            "Select Range",
            value=(min_date, max_date),
            min_value=min_date,
            max_value=max_date
        )

        if len(date_range) == 2:
            start_date, end_date = date_range
            # Filter all dataframes
            for key in data:
                if not data[key].empty and 'Date' in data[key].columns:
                    data[key] = data[key][
                        (data[key]['Date'].dt.date >= start_date) &
                        (data[key]['Date'].dt.date <= end_date)
                    ]

    # Main content area
    # Summary metrics
    st.header("📋 Summary Metrics")

    # Metric explanations
    METRIC_HELP = {
        'price': "Most recent closing price from the selected date range.",
        'dividend_yield': "Annual dividend ÷ Current price × 100. Shows the income return if you bought at current price. Higher = more income per dollar invested.",
        'pe_ratio': "Price ÷ Earnings Per Share (TTM). Measures how much you pay for $1 of earnings. Lower P/E may indicate undervaluation; higher P/E suggests growth expectations.",
        'return_1y': "Price change over the last 252 trading days (~1 year). Calculated as: (Current Price - Price 1yr ago) ÷ Price 1yr ago × 100."
    }

    cols = st.columns(len(selected_companies))
    for i, company in enumerate(selected_companies):
        with cols[i]:
            st.subheader(company)
            metrics = calculate_metrics(data['prices'], data['dividends'], data['pe'], company)

            if 'current_price' in metrics:
                st.metric(
                    "Current Price",
                    f"${metrics['current_price']:.2f}",
                    help=METRIC_HELP['price']
                )

            if 'dividend_yield' in metrics:
                st.metric(
                    "Dividend Yield",
                    f"{metrics['dividend_yield']:.2f}%",
                    help=METRIC_HELP['dividend_yield']
                )

            if 'current_pe' in metrics:
                st.metric(
                    "P/E Ratio",
                    f"{metrics['current_pe']:.1f}",
                    help=METRIC_HELP['pe_ratio']
                )

            if 'return_1y' in metrics:
                st.metric(
                    "1Y Return",
                    f"{metrics['return_1y']:.1f}%",
                    help=METRIC_HELP['return_1y']
                )

    st.divider()

    # Charts
    if show_price and not data['prices'].empty:
        st.header("📈 Price History")
        fig = create_price_chart(data['prices'], selected_companies, normalize_prices if show_price else False, show_stats)
        st.plotly_chart(fig, use_container_width=True)
        if show_stats:
            st.caption("**50-day MA** (dashed): Short-term trend. **200-day MA** (dotted): Long-term trend. Price above both MAs = bullish; below = bearish.")

    if show_dividends and not data['dividends'].empty:
        st.header("💰 Dividend History")

        tab1, tab2, tab3 = st.tabs(["Dividend Payments", "Annual Summary", "Dividend Yield %"])

        with tab1:
            fig = create_dividend_chart(data['dividends'], selected_companies)
            st.plotly_chart(fig, use_container_width=True)

        with tab2:
            fig = create_annual_dividend_chart(data['dividends'], selected_companies)
            st.plotly_chart(fig, use_container_width=True)

        with tab3:
            fig = create_dividend_yield_chart(data['dividends'], data['prices'], selected_companies)
            st.plotly_chart(fig, use_container_width=True)
            st.caption("**Dividend Yield** = Annual Dividends ÷ Year-End Price. **3-year MA** (dashed) and **5-year MA** (dotted) smooth out yearly fluctuations. Yield above MA = potentially good entry for income.")

    if show_pe and not data['pe'].empty:
        st.header("📊 P/E Ratio History")
        fig = create_pe_chart(data['pe'], selected_companies, show_stats)
        st.plotly_chart(fig, use_container_width=True)

        # Note about P/E data
        st.caption("**P/E Ratio** = Price ÷ TTM Earnings. **4-quarter MA** (dashed): 1-year trend. **8-quarter MA** (dotted): 2-year trend. P/E below MA may indicate undervaluation relative to recent history.")

    # Raw data tables
    st.divider()
    st.header("📋 Raw Data")

    with st.expander("View Raw Data Tables"):
        data_tab1, data_tab2, data_tab3 = st.tabs(["Prices", "Dividends", "P/E Ratios"])

        with data_tab1:
            if not data['prices'].empty:
                filtered_prices = data['prices'][data['prices']['Company'].isin(selected_companies)]
                st.dataframe(filtered_prices.sort_values(['Company', 'Date'], ascending=[True, False]).head(1000))
                st.download_button(
                    "Download Prices CSV",
                    filtered_prices.to_csv(index=False),
                    "prices.csv",
                    "text/csv"
                )

        with data_tab2:
            if not data['dividends'].empty:
                filtered_divs = data['dividends'][data['dividends']['Company'].isin(selected_companies)]
                st.dataframe(filtered_divs.sort_values(['Company', 'Date'], ascending=[True, False]))
                st.download_button(
                    "Download Dividends CSV",
                    filtered_divs.to_csv(index=False),
                    "dividends.csv",
                    "text/csv"
                )

        with data_tab3:
            if not data['pe'].empty:
                filtered_pe = data['pe'][data['pe']['Company'].isin(selected_companies)]
                st.dataframe(filtered_pe.sort_values(['Company', 'Date'], ascending=[True, False]))
                st.download_button(
                    "Download P/E CSV",
                    filtered_pe.to_csv(index=False),
                    "pe_ratios.csv",
                    "text/csv"
                )

    # Footer
    st.divider()
    st.caption(f"Data source: Yahoo Finance via yfinance | Last updated: Check data/fetch_summary.csv")


if __name__ == "__main__":
    main()
