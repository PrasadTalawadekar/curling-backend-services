import os
import urllib.parse
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from dotenv import load_dotenv

load_dotenv()

INSTANCE_CONNECTION_NAME = os.getenv("INSTANCE_CONNECTION_NAME", "curling-mobile-game:asia-south1:curling-db-standard")
DB_TYPE = os.getenv("DB_TYPE", "mysql").lower()
DB_USER = os.getenv("DB_USER", "siddhi")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "curling_db")
DB_HOST = os.getenv("DB_HOST", "8.234.65.93")
DB_PORT = os.getenv("DB_PORT", "3306" if "mysql" in DB_TYPE else "5432")
DATABASE_URL = os.getenv("DATABASE_URL")

user_enc = urllib.parse.quote_plus(DB_USER)
pwd_enc = urllib.parse.quote_plus(DB_PASSWORD)
auth_str = f"{user_enc}:{pwd_enc}" if DB_PASSWORD else user_enc

if not DATABASE_URL or "<YOUR_" in DATABASE_URL:
    if INSTANCE_CONNECTION_NAME and os.path.exists(f"/cloudsql/{INSTANCE_CONNECTION_NAME}"):
        if "postgres" in DB_TYPE:
            DATABASE_URL = f"postgresql+psycopg2://{auth_str}@/{DB_NAME}?host=/cloudsql/{INSTANCE_CONNECTION_NAME}"
        else:
            DATABASE_URL = f"mysql+pymysql://{auth_str}@/{DB_NAME}?unix_socket=/cloudsql/{INSTANCE_CONNECTION_NAME}"
    elif DB_HOST:
        if "postgres" in DB_TYPE:
            DATABASE_URL = f"postgresql+psycopg2://{auth_str}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
        else:
            DATABASE_URL = f"mysql+pymysql://{auth_str}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
    else:
        DATABASE_URL = "sqlite:///./game_service.db"

connect_args = {"check_same_thread": False} if "sqlite" in DATABASE_URL else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Blue-Green Game Data (gd_*) routing:
# ud_* and analysis_* ALWAYS use SessionLocal (curling_db).
# gd_* routes to GreenSessionLocal (curling_db_green) when X-App-Version matches GD_GREEN_VERSIONS.
GD_GREEN_DB_NAME = os.getenv("GD_GREEN_DB_NAME", "curling_db_green")
GD_GREEN_VERSIONS = {v.strip() for v in os.getenv("GD_GREEN_VERSIONS", "1.1.0,1.1.1,1.2.0").split(",") if v.strip()}

if "sqlite" not in DATABASE_URL and GD_GREEN_DB_NAME:
    green_url = engine.url.set(database=GD_GREEN_DB_NAME)
    green_engine = create_engine(green_url, connect_args=connect_args, pool_pre_ping=True)
    GreenSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=green_engine)
else:
    green_engine = engine
    GreenSessionLocal = SessionLocal

Base = declarative_base()

def is_green_request(request) -> bool:
    if request is None:
        return False
    ver = (request.headers.get("x-app-version") or request.query_params.get("app_version") or "").strip()
    return ver in GD_GREEN_VERSIONS

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
