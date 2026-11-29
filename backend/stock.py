import os
import requests
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

API_KEY = os.getenv("FINNHUB_API_KEY")
BASE_URL = "https://finnhub.io/api/v1"

YF_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
}


def _headers():
    return {"X-Finnhub-Token": API_KEY}


def _is_non_us_ticker(ticker: str) -> bool:
    return "." in ticker


def _yf_quote(ticker: str) -> dict:
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker.upper()}"
    res = requests.get(url, params={"interval": "1d", "range": "2d"}, headers=YF_HEADERS, timeout=10)
    res.raise_for_status()
    result = res.json().get("chart", {}).get("result", [])
    if not result:
        return {}

    meta = result[0].get("meta", {})
    c = meta.get("regularMarketPrice") or 0
    pc = meta.get("chartPreviousClose") or meta.get("previousClose") or c
    h = meta.get("regularMarketDayHigh") or c
    l = meta.get("regularMarketDayLow") or c
    d = round(c - pc, 2) if c and pc else 0
    dp = round((d / pc) * 100, 2) if pc else 0

    return {
        "c": c,
        "d": d,
        "dp": dp,
        "h": h,
        "l": l,
        "o": meta.get("regularMarketOpen") or pc,
        "pc": pc,
        "currency": meta.get("currency", "INR" if ticker.upper().endswith((".NS", ".BO")) else "USD")
    }


def _yf_profile(ticker: str) -> dict:
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker.upper()}"
    res = requests.get(url, params={"interval": "1d", "range": "1d"}, headers=YF_HEADERS, timeout=10)
    res.raise_for_status()
    result = res.json().get("chart", {}).get("result", [])
    if not result:
        return {}

    meta = result[0].get("meta", {})
    exchange = meta.get("exchangeName", "")
    is_indian = ticker.upper().endswith((".NS", ".BO"))

    return {
        "name": meta.get("longName") or meta.get("shortName") or ticker.upper(),
        "country": "IN" if is_indian else meta.get("country", "US"),
        "currency": meta.get("currency", "INR" if is_indian else "USD"),
        "exchange": exchange,
        "weburl": "",
        "finnhubIndustry": meta.get("instrumentType", "Equity"),
        "logo": "",
        "marketCapitalization": None,
        "ipo": ""
    }


# ---------------- STOCK QUOTE ----------------

def get_stock_quote(ticker: str):
    ticker = ticker.upper().strip()

    if not _is_non_us_ticker(ticker) and API_KEY:
        try:
            response = requests.get(
                f"{BASE_URL}/quote",
                params={"symbol": ticker},
                headers=_headers(),
                timeout=10
            )
            response.raise_for_status()
            data = response.json()
            if data and data.get("c"):
                return data
        except Exception as e:
            print("Finnhub quote fallback to Yahoo:", repr(e))

    return _yf_quote(ticker)


# ---------------- COMPANY SYMBOL SEARCH ----------------

def search_finnhub_symbol(query: str):
    results = []
    seen = set()

    # 1. Search Yahoo Finance (covers US + Indian NSE/BSE stocks like Tata, Reliance, Meta)
    try:
        yf_res = requests.get(
            "https://query1.finance.yahoo.com/v1/finance/search",
            params={"q": query, "quotesCount": 15, "newsCount": 0},
            headers=YF_HEADERS,
            timeout=10
        )
        yf_res.raise_for_status()
        for item in yf_res.json().get("quotes", []):
            if item.get("quoteType") != "EQUITY":
                continue
            sym = item.get("symbol", "").upper()
            if not sym or sym in seen:
                continue
            # Allow US tickers (no dot) and Indian NSE/BSE tickers (.NS / .BO)
            if "." in sym and not sym.endswith((".NS", ".BO")):
                continue
            seen.add(sym)
            results.append({
                "symbol": sym,
                "description": item.get("longname") or item.get("shortname") or sym,
                "sector": item.get("sector", ""),
                "exchange": item.get("exchDisp", "")
            })
    except Exception as e:
        print("Yahoo symbol search error:", repr(e))

    # 2. Merge Finnhub US search results
    if API_KEY:
        try:
            response = requests.get(
                f"{BASE_URL}/search",
                params={"q": query},
                headers=_headers(),
                timeout=10
            )
            response.raise_for_status()
            for item in response.json().get("result", []):
                sym = item.get("symbol", "").upper()
                if not sym or "." in sym or sym in seen:
                    continue
                seen.add(sym)
                results.append({
                    "symbol": sym,
                    "description": item.get("description", sym),
                    "sector": "",
                    "exchange": ""
                })
        except Exception as e:
            print("Finnhub search error:", repr(e))

    return {"result": results}


# ---------------- COMPANY PROFILE ----------------

def get_company_profile(ticker: str):
    ticker = ticker.upper().strip()

    if not _is_non_us_ticker(ticker) and API_KEY:
        try:
            response = requests.get(
                f"{BASE_URL}/stock/profile2",
                params={"symbol": ticker},
                headers=_headers(),
                timeout=10
            )
            response.raise_for_status()
            data = response.json()
            if data and data.get("name"):
                return data
        except Exception as e:
            print("Finnhub profile fallback to Yahoo:", repr(e))

    return _yf_profile(ticker)