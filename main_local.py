"""
Entry point para correr el agente NEXA en LOCAL (modo polling).
Usa long polling de Telegram — no requiere URL pública ni servidor.
Ideal para desarrollo y testing desde tu computadora.

Uso:
    python main_local.py

Requisitos previos:
    1. Copiar .env.example a .env y completar las credenciales
    2. Ejecutar: python database/init_db.py
    3. Instalar dependencias: pip install -r requirements.txt
"""
import asyncio
import socket
import sys
import time
from pathlib import Path

# Asegurar que el directorio raíz del proyecto está en el path
sys.path.insert(0, str(Path(__file__).parent))

from telegram.error import Conflict
from telegram.ext import Application

from config.settings import settings
from agents.meta_connector import MetaConnector
from agents.decision_engine import DecisionEngine
from agents.action_executor import ActionExecutor
from agents.report_generator import ReportGenerator
from nexa_bot.bot import NexaBot
from nexa_bot.handlers import NexaHandlers
from scheduler.tasks import AgentScheduler
from database.init_db import inicializar_base_de_datos
from utils.logger import obtener_logger

logger = obtener_logger("main_local")


async def main():
    """
    Función principal que inicializa todos los componentes y arranca el bot.
    """
    logger.info("=" * 60)
    logger.info("🚀 NEXA Meta Ads Agent — Iniciando en modo LOCAL")
    logger.info("=" * 60)
    logger.info(f"Modo: {'🔵 DRY RUN (simulación)' if settings.dry_run else '🔴 REAL'}")
    logger.info(f"Entorno: {settings.environment}")

    # 1. Inicializar base de datos
    logger.info("Inicializando base de datos...")
    inicializar_base_de_datos()

    # 2. Inicializar componentes del agente
    logger.info("Inicializando componentes del agente...")

    meta_connector = MetaConnector()
    if settings.tiene_credenciales_meta:
        try:
            meta_connector.inicializar()
        except Exception as e:
            logger.warning(f"No se pudo conectar a Meta: {e}")
            logger.info("El agente arrancará sin conexión a Meta. Usá /start para configurar.")
    else:
        logger.info("Sin credenciales de Meta — usá /start para configurar")

    decision_engine = DecisionEngine()
    report_generator = ReportGenerator()

    # 3. Inicializar bot de Telegram
    logger.info("Inicializando bot de Telegram...")
    nexa_bot = NexaBot()

    # 4. Crear la aplicación de Telegram
    app = Application.builder().token(settings.telegram_bot_token).build()

    # 4b. Error handler: si hay Conflict, forzar salida del proceso
    async def _conflict_error_handler(update, context):
        from telegram.error import Conflict as _Conflict
        if isinstance(context.error, _Conflict):
            logger.error("⚡ Conflict detectado — otra instancia activa. Saliendo...")
            import os
            os._exit(1)  # Fuerza la salida del proceso para que el watchdog reinicie limpio

    app.add_error_handler(_conflict_error_handler)

    # 5. Inicializar ActionExecutor (necesita el bot para notificaciones)
    action_executor = ActionExecutor(
        meta_connector=meta_connector,
        telegram_bot=nexa_bot,
    )

    # 6. Registrar handlers
    handlers = NexaHandlers(
        nexa_bot=nexa_bot,
        meta_connector=meta_connector,
        decision_engine=decision_engine,
        action_executor=action_executor,
        report_generator=report_generator,
    )
    handlers.registrar_handlers(app)

    # 7. Inicializar scheduler de tareas automáticas
    scheduler = AgentScheduler(
        meta_connector=meta_connector,
        decision_engine=decision_engine,
        action_executor=action_executor,
        report_generator=report_generator,
        telegram_bot=nexa_bot,
    )
    scheduler.iniciar()

    # 8. Verificar conexión con Telegram
    async with app:
        bot_ok = await nexa_bot.verificar_conexion()
        if not bot_ok:
            logger.error("❌ No se pudo conectar al bot de Telegram. Verificá el token.")
            return

        # 9. Enviar mensaje de inicio al propietario
        modo_texto = "🔵 *Modo simulación activo*" if settings.dry_run else "🔴 *Modo real activo*"
        await nexa_bot.enviar_mensaje(
            f"✅ *Agente NEXA iniciado*\n\n"
            f"{modo_texto}\n\n"
            f"Estoy listo para monitorear tus campañas. "
            f"Usá /ayuda para ver los comandos disponibles."
        )

        logger.info("=" * 60)
        logger.info("✅ Agente NEXA corriendo. Presioná Ctrl+C para detener.")
        logger.info("=" * 60)

        # 10. Arrancar polling (espera mensajes de Telegram indefinidamente)
        await app.start()
        await app.updater.start_polling(
            allowed_updates=["message", "callback_query"],
            drop_pending_updates=True,  # Ignorar mensajes acumulados mientras estuvo offline
        )

        # Mantener el bot corriendo hasta Ctrl+C
        try:
            await asyncio.Event().wait()
        except (KeyboardInterrupt, SystemExit):
            logger.info("Señal de cierre recibida")
        finally:
            logger.info("Deteniendo agente...")
            scheduler.detener()
            await app.updater.stop()
            await app.stop()
            logger.info("✅ Agente detenido limpiamente")


def _acquire_singleton_lock(port: int = 47891):
    """Intenta bindear un socket local para garantizar una sola instancia."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 0)
    try:
        sock.bind(("127.0.0.1", port))
        return sock  # Mantener referencia para que el puerto quede ocupado
    except OSError:
        sock.close()
        return None


if __name__ == "__main__":
    _singleton = _acquire_singleton_lock()
    if _singleton is None:
        print("[NEXA] Otra instancia ya está corriendo. Saliendo.")
        sys.exit(0)

    MAX_CONFLICT_RETRIES = 10
    conflict_retries = 0
    while True:
        try:
            asyncio.run(main())
            break  # Salida limpia
        except KeyboardInterrupt:
            logger.info("Agente detenido por el usuario")
            break
        except Conflict as e:
            conflict_retries += 1
            wait = min(30, 5 * conflict_retries)
            logger.warning(
                f"Conflicto de Telegram (otra instancia activa). "
                f"Reintento {conflict_retries}/{MAX_CONFLICT_RETRIES} en {wait}s..."
            )
            if conflict_retries >= MAX_CONFLICT_RETRIES:
                logger.error("Demasiados conflictos de Telegram. Abortando.")
                sys.exit(1)
            time.sleep(wait)
        except Exception as e:
            logger.error(f"Error fatal al iniciar el agente: {e}", exc_info=True)
            sys.exit(1)
