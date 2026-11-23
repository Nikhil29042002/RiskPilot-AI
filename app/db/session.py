from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.core.config import get_settings

database_url = get_settings().database_url
options = {}
if database_url.startswith("sqlite") and database_url.endswith(":memory:"):
    options = {"poolclass": StaticPool, "connect_args": {"check_same_thread": False}}
engine = create_engine(database_url, pool_pre_ping=True, hide_parameters=True, **options)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

def get_db():
    with SessionLocal() as session:
        yield session
