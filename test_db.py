import os
from sqlalchemy import create_engine, text

DATABASE_URL = os.getenv("DATABASE_URL")
print("DATABASE_URL =", DATABASE_URL)

try:
    engine = create_engine(DATABASE_URL, future=True)
    with engine.connect() as conn:
        result = conn.execute(text("SELECT version();"))
        print("PostgreSQL version:", result.fetchone())
    print("DB OK")
except Exception as e:
    print("DB ERROR:", e)
