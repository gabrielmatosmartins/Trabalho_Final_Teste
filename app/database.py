"""Conexão com o banco (SQLite via SQLAlchemy), sessão por requisição e carga inicial."""
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import DATABASE_URL

IS_SQLITE = DATABASE_URL.startswith("sqlite")

engine = create_engine(
    DATABASE_URL,
    # O FastAPI executa rotas síncronas em um pool de threads.
    connect_args={"check_same_thread": False} if IS_SQLITE else {},
    # Mensagens de erro/log não incluem os valores das consultas (nome e contato do cliente).
    hide_parameters=True,
)

if IS_SQLITE:
    @event.listens_for(engine, "connect")
    def _enable_foreign_keys(dbapi_connection, _record):
        # O SQLite só valida chaves estrangeiras com este PRAGMA ligado.
        dbapi_connection.execute("PRAGMA foreign_keys=ON")


SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    """Uma sessão por requisição. Ao sair (inclusive por exceção), a sessão é
    fechada e qualquer transação não confirmada sofre rollback."""
    with SessionLocal() as db:
        yield db


SEED_SERVICES = [
    {"name": "Corte de cabelo", "description": "Corte masculino ou feminino com finalização.", "price_cents": 5000, "duration_minutes": 30},
    {"name": "Barba", "description": "Aparo e modelagem de barba com toalha quente.", "price_cents": 3500, "duration_minutes": 30},
    {"name": "Manicure", "description": "Cutilagem e esmaltação das mãos.", "price_cents": 4000, "duration_minutes": 45},
    {"name": "Massagem relaxante", "description": "Sessão de massagem corporal relaxante.", "price_cents": 12000, "duration_minutes": 60},
    {"name": "Coloração", "description": "Coloração completa dos cabelos.", "price_cents": 15000, "duration_minutes": 90},
]


def init_db(drop: bool = False) -> None:
    """Cria as tabelas e cadastra os serviços iniciais se o catálogo estiver vazio."""
    from app.models import Service  # registra os modelos no metadata

    if drop:
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if not db.scalar(select(func.count()).select_from(Service)):
            db.add_all(Service(**data) for data in SEED_SERVICES)
            db.commit()
