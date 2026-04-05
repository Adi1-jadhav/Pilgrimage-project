"""
Run this once to create indexes for Temple and Events collections.
Usage: python create_indexes.py
"""

from pymongo import MongoClient, ASCENDING, TEXT
import os
from dotenv import load_dotenv

load_dotenv()

client = MongoClient(os.getenv("MONGO_URI", "mongodb://localhost:27017/"))
db     = client[os.getenv("DB_NAME", "temple_db")]

# ── Temple indexes ─────────────────────────────────────────────────────────────
db.temples.create_index([("temple_id", ASCENDING)], unique=True)
db.temples.create_index([("temple_name", TEXT), ("location", TEXT)])
print("✅  Temple indexes created")

# ── Temple Events indexes ──────────────────────────────────────────────────────
db.temple_events.create_index([("event_id", ASCENDING)], unique=True)
db.temple_events.create_index([("temple_id", ASCENDING)])
db.temple_events.create_index([("start_date", ASCENDING)])
db.temple_events.create_index([("expected_crowd_level", ASCENDING)])
print("✅  TempleEvent indexes created")

print("\nAll indexes created successfully!")
