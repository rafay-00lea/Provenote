from collections.abc import Generator
from sqlmodel import Session, create_engine
from app.core.config import settings

# Engine setup
# pool_pre_ping=True tests connections before using them
connect_args = {}
if settings.DATABASE_URL.startswith("sqlite"):
    connect_args["check_same_thread"] = False

engine = create_engine(
    settings.DATABASE_URL,
    echo=False,
    connect_args=connect_args,
    pool_pre_ping=True if not settings.DATABASE_URL.startswith("sqlite") else False,
)

def get_session() -> Generator[Session, None, None]:
    with Session(engine) as session:
        yield session
