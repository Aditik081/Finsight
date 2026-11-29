import os
from dotenv import load_dotenv
from groq import Groq

load_dotenv(
    dotenv_path=os.path.join(os.path.dirname(__file__), ".env"),
    override=True
)

GROQ_API_KEY = os.getenv("GROQ_API_KEY")

client = Groq(api_key=GROQ_API_KEY)


def generate_news_insights(articles):
    if not GROQ_API_KEY:
        raise ValueError("GROQ_API_KEY missing from .env")

    if not articles:
        return "No news articles available for analysis."

    # Extract ticker from the first article if present
    ticker = articles[0].get("ticker", "this company")

    # Prepare news data
    news_text = ""
    for article in articles[:15]:
        news_text += (
            f"\nHeadline: {article.get('headline', '')}\n"
            f"Summary: {article.get('summary', '')}\n"
            f"Sentiment: {article.get('sentiment', 'Unknown')}\n"
        )

    prompt = f"""
You are a senior institutional equity research analyst. Analyze the recent news coverage for {ticker} and provide a crisp, scannable executive brief.

Format your response strictly with these 3 sections and short bullet points (max 15 words per bullet, no markdown asterisks **):

MARKET SENTIMENT & DRIVER
- [Overall tone—Bullish, Bearish, or Mixed—and the single biggest catalyst]

KEY TAKEAWAYS
- [Fact-based takeaway 1]
- [Fact-based takeaway 2]
- [Fact-based takeaway 3]

RISKS & WATCHLIST
- [Key downside risk or upcoming event to watch]

Recent News Coverage:
{news_text}
"""

    response = client.chat.completions.create(
        model="openai/gpt-oss-120b",
        messages=[
            {
                "role": "user",
                "content": prompt
            }
        ],
        temperature=0.2,
        max_completion_tokens=1500
    )

    return response.choices[0].message.content