from sqlalchemy import create_engine, MetaData
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from src.spotpulse.core.config import settings, NAMING_CONVENTIONS

engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False)

class Base(DeclarativeBase):
    """Base class for all table models"""
    metadata = MetaData(naming_convention=NAMING_CONVENTIONS)

def get_db():
    db = SessionLocal()
    try:
        yield db

    finally:
        db.close()