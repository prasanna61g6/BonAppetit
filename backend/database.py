
import os
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker, declarative_base

load_dotenv()  # Loads values from our .env file.

DATABASE_URL_ENV = os.getenv("DATABASE_URL")
if DATABASE_URL_ENV:
    DATABASE_URL = DATABASE_URL_ENV
else:
    DATABASE_URL = URL.create(     # os.getenv() - Retrieves a particular environment variable.
        drivername="postgresql+psycopg",
        username=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        host=os.getenv("DB_HOST"),
        port=int(os.getenv("DB_PORT", "5432")),  # Converts the port from text into an integer.
        database=os.getenv("DB_NAME")
    )

connect_args = {"check_same_thread": False} if str(DATABASE_URL).startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args) # establishes communication with postgresql

SessionLocal = sessionmaker(  # creates database sessions for our backend
    autocommit=False,
    autoflush=False,
    bind=engine
)

Base = declarative_base()  # helps SQLAlchemy define database tables


def ensure_schema_extensions(target_engine=None):
    """Create missing tables and idempotently add new columns to existing PostgreSQL tables."""
    eng = target_engine or engine
    Base.metadata.create_all(bind=eng)

    if eng.dialect.name != "postgresql":
        return

    alter_statements = [
        "ALTER TABLE events ADD COLUMN IF NOT EXISTS menu_package_id INTEGER REFERENCES menu_packages(id)",
        "ALTER TABLE events ADD COLUMN IF NOT EXISTS food_preference VARCHAR(50)",
        "ALTER TABLE events ADD COLUMN IF NOT EXISTS dietary_restrictions VARCHAR(300)",
        "ALTER TABLE events ADD COLUMN IF NOT EXISTS menu_confirmed BOOLEAN DEFAULT FALSE",
        "ALTER TABLE events ADD COLUMN IF NOT EXISTS quantities_confirmed BOOLEAN DEFAULT FALSE",
        "ALTER TABLE quotations ADD COLUMN IF NOT EXISTS discount_amount NUMERIC(12, 2) DEFAULT 0",
        "ALTER TABLE quotations ADD COLUMN IF NOT EXISTS per_person_cost NUMERIC(12, 2)",
        "ALTER TABLE quotations ADD COLUMN IF NOT EXISTS guest_count INTEGER",
        "ALTER TABLE quotations ADD COLUMN IF NOT EXISTS breakdown_json TEXT",
    ]
    with eng.begin() as conn:
        for stmt in alter_statements:
            conn.execute(text(stmt))
