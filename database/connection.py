"""
Manejo de la conexión a la base de datos.
Soporta SQLite (local) y PostgreSQL (producción en Railway).
La base de datos correcta se selecciona automáticamente según DATABASE_URL.
"""
from contextlib import contextmanager
from typing import Generator
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import StaticPool

from config.settings import settings
from utils.logger import obtener_logger

logger = obtener_logger("database.connection")


def _crear_engine():
    """
    Crea el engine de SQLAlchemy apropiado según el entorno.

    - SQLite (local): usa StaticPool para evitar problemas con threading
    - PostgreSQL (Railway): configuración estándar con pool de conexiones
    """
    url = settings.database_url

    if url.startswith("sqlite"):
        logger.info(f"Conectando a SQLite: {url}")
        engine = create_engine(
            url,
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
            echo=False,  # Cambiar a True para ver las queries SQL en debug
        )

        # Activar WAL mode para mejor performance en SQLite
        @event.listens_for(engine, "connect")
        def activar_wal(dbapi_con, con_record):
            cursor = dbapi_con.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    else:
        # PostgreSQL para Railway
        logger.info("Conectando a PostgreSQL (Railway)")
        engine = create_engine(
            url,
            pool_size=5,
            max_overflow=10,
            pool_pre_ping=True,  # Verificar conexión antes de usarla
            echo=False,
        )

    return engine


# Engine global — se crea una sola vez al importar el módulo
engine = _crear_engine()

# Factory de sesiones
SessionLocal = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,  # Evita lazy loading después de commit
)


@contextmanager
def obtener_sesion() -> Generator[Session, None, None]:
    """
    Context manager para usar una sesión de base de datos.
    Hace commit automático si no hubo errores, rollback si hubo alguno.

    Uso:
        with obtener_sesion() as db:
            db.add(objeto)
            # commit automático al salir del bloque

    Yields:
        Session: Sesión activa de SQLAlchemy
    """
    sesion = SessionLocal()
    try:
        yield sesion
        sesion.commit()
    except Exception as e:
        sesion.rollback()
        logger.error(f"Error en sesión de BD, haciendo rollback: {e}", exc_info=True)
        raise
    finally:
        sesion.close()
