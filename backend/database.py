import os

from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

client = MongoClient(os.getenv("MONGO_URI", "mongodb://localhost:27017"))  # Connect to MongoDB server

db = client["FinSight"]  # Access the 'finsight' database

companies_collection = db["companies"]  # Access the 'companies' collection

articles_collection = db["articles"]
# Replace the old URL-only unique index, so that one article can belong to many tickers.
if "url_1" in articles_collection.index_information():
    articles_collection.drop_index("url_1")

articles_collection.create_index([("ticker", 1), ("url", 1)], unique=True)  # duplicate news nahi aayegi
