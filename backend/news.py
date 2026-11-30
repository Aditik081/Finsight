import os
import re
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from datetime import datetime, timedelta, timezone
import requests
from dotenv import load_dotenv
from pymongo import UpdateOne
from database import articles_collection, companies_collection

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

FINNHUB_API_KEY = os.getenv("FINNHUB_API_KEY")

POSITIVE_WORDS = {
    "profit", "profits", "growth", "surge", "surges", "surged",
    "gain", "gains", "gained", "success", "strong", "record",
    "upgrade", "upgrades", "upgraded", "beat", "beats", "positive",
    "rise", "rises", "rose", "increase", "increases", "increased",
    "bullish", "expansion"
}

NEGATIVE_WORDS = {
    "loss", "losses", "decline", "declines", "declined",
    "drop", "drops", "dropped", "fall", "falls", "fell",
    "crash", "crashes", "crashed", "fraud", "lawsuit", "lawsuits",
    "warning", "warns", "weak", "downgrade", "downgrades", "downgraded",
    "miss", "misses", "missed", "negative", "risk", "risks",
    "debt", "layoff", "layoffs", "bearish",
    "decrease", "decreases", "decreased",
    "plunge", "plunges", "plunged"
}


def analyze_sentiment(text: str):
    words = set(re.findall(r"[a-z]+", (text or "").lower()))
    positive_score = len(words & POSITIVE_WORDS)
    negative_score = len(words & NEGATIVE_WORDS)

    if positive_score > negative_score:
        return "Positive"
    elif negative_score > positive_score:
        return "Negative"
    return "Neutral"


def _bulk_save_articles(items: list[dict]):
    if not items:
        return
    ops = [
        UpdateOne(
            {"ticker": item["ticker"], "url": item["url"]},
            {"$set": item},
            upsert=True
        )
        for item in items
    ]
    articles_collection.bulk_write(ops, ordered=False)


def _fetch_yahoo_rss_news(ticker: str):
    url = "https://feeds.finance.yahoo.com/rss/2.0/headline"
    headers = {"User-Agent": "Mozilla/5.0"}
    response = requests.get(
        url,
        params={"s": ticker, "region": "IN" if ticker.endswith((".NS", ".BO")) else "US", "lang": "en-US"},
        headers=headers,
        timeout=10
    )
    response.raise_for_status()

    root = ET.fromstring(response.content)
    saved_news = []

    for item in root.findall(".//item")[:25]:
        headline = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        summary = (item.findtext("description") or "").strip()
        pub_date = item.findtext("pubDate")

        if not headline or not link:
            continue

        try:
            ts = int(parsedate_to_datetime(pub_date).timestamp()) if pub_date else int(datetime.now(timezone.utc).timestamp())
        except Exception:
            ts = int(datetime.now(timezone.utc).timestamp())

        saved_news.append({
            "ticker": ticker,
            "headline": headline,
            "source": "Yahoo Finance",
            "url": link,
            "published_at": ts,
            "summary": summary,
            "sentiment": analyze_sentiment(headline + " " + summary)
        })

    _bulk_save_articles(saved_news)
    return saved_news


# ---------------- COMPANY NEWS ----------------

def fetch_company_news(ticker: str):
    ticker = ticker.upper().strip()

    if "." in ticker or not FINNHUB_API_KEY:
        try:
            return _fetch_yahoo_rss_news(ticker)
        except Exception as error:
            print(f"Yahoo RSS news fetch failed: {error}")
            return list(
                articles_collection.find({"ticker": ticker}, {"_id": 0})
                .sort("published_at", -1)
                .limit(25)
            )

    today = datetime.now(timezone.utc).date()
    start_date = today - timedelta(days=7)

    url = "https://finnhub.io/api/v1/company-news"
    params = {
        "symbol": ticker,
        "from": start_date.isoformat(),
        "to": today.isoformat()
    }

    try:
        response = requests.get(
            url, params=params, timeout=10,
            headers={"X-Finnhub-Token": FINNHUB_API_KEY}
        )
        response.raise_for_status()
        articles = response.json()

        saved_news = []
        for article in articles[:25]:
            if not article.get("headline") or not article.get("url"):
                continue

            headline = article["headline"]
            summary = article.get("summary", "")

            saved_news.append({
                "ticker": ticker,
                "headline": headline,
                "source": article.get("source", "Finnhub"),
                "url": article["url"],
                "published_at": article.get("datetime"),
                "summary": summary,
                "sentiment": analyze_sentiment(headline + " " + summary)
            })

        if not saved_news:
            return _fetch_yahoo_rss_news(ticker)

        _bulk_save_articles(saved_news)
        return saved_news

    except (requests.RequestException, ValueError) as error:
        print(f"Finnhub news fetch failed, trying Yahoo RSS: {error}")
        try:
            return _fetch_yahoo_rss_news(ticker)
        except Exception:
            return list(
                articles_collection.find({"ticker": ticker}, {"_id": 0})
                .sort("published_at", -1)
                .limit(25)
            )


# ---------------- MARKET NEWS ----------------

def fetch_market_news():
    if not FINNHUB_API_KEY:
        raise ValueError("FINNHUB_API_KEY missing from .env")

    response = requests.get(
        "https://finnhub.io/api/v1/news",
        params={"category": "general"},
        headers={"X-Finnhub-Token": FINNHUB_API_KEY},
        timeout=10
    )
    response.raise_for_status()

    saved_news = []
    for article in response.json()[:30]:
        if not article.get("headline") or not article.get("url"):
            continue

        headline = article["headline"]
        summary = article.get("summary") or ""

        saved_news.append({
            "ticker": None,
            "headline": headline,
            "source": article.get("source", "Finnhub"),
            "url": article["url"],
            "published_at": article.get("datetime"),
            "summary": summary,
            "sentiment": analyze_sentiment(headline + " " + summary)
        })

    _bulk_save_articles(saved_news)


def update_existing_sentiments():
    articles = list(articles_collection.find({}))
    ops = []

    for article in articles:
        text = (
            article.get("headline", "") + " " +
            article.get("summary", "")
        )
        sentiment = analyze_sentiment(text)
        ops.append(
            UpdateOne(
                {"_id": article["_id"]},
                {"$set": {"sentiment": sentiment}}
            )
        )

    if ops:
        articles_collection.bulk_write(ops, ordered=False)

    print(f"Updated articles: {len(ops)}")