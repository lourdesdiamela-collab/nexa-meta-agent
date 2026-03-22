"""
Script de inicialización de la base de datos.
Crea todas las tablas y carga los valores de configuración default.
Ejecutar una sola vez antes de arrancar el agente: python database/init_db.py
"""
import sys
from pathlib import Path

# Agregar el directorio raíz al path para importar módulos del proyecto
sys.path.insert(0, str(Path(__file__).parent.parent))

from database.connection import engine
from database.models import Base, Config
from database.connection import obtener_sesion
from utils.logger import obtener_logger

logger = obtener_logger("database.init")


def inicializar_base_de_datos() -> None:
    """
    Crea todas las tablas definidas en los modelos y carga los valores default.
    Si las tablas ya existen, no las toca (operación idempotente).
    """
    logger.info("Inicializando base de datos...")

    # Crear todas las tablas
    Base.metadata.create_all(bind=engine)
    logger.info("✅ Tablas creadas correctamente")

    # Cargar valores de configuración default si no existen
    with obtener_sesion() as db:
        for key, value in Config.DEFAULTS.items():
            existe = db.query(Config).filter(Config.key == key).first()
            if not existe:
                db.add(Config(key=key, value=value))
                logger.info(f"   Config default cargada: {key} = {value}")
            else:
                logger.debug(f"   Config ya existe: {key} = {existe.value}")

    logger.info("✅ Base de datos inicializada y lista para usar")


if __name__ == "__main__":
    inicializar_base_de_datos()
    print("\n✅ Base de datos inicializada correctamente.")
    print("   Podés arrancar el agente con: python main_local.py\n")
