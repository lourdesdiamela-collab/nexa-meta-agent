"""
Entry point para producción en Railway.
Usa webhook de Telegram con FastAPI — requiere URL pública.

Railway asigna automáticamente la URL cuando hacés deploy.
El webhook es más eficiente que polling para producción.

Uso en Railway:
    Definido en Procfile: web: python main.py
"""
import asyncio
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from fastapi import FastAPI, Request, Response
from telegram import Update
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

logger = obtener_logger("main_production")

# Variables globales para los componentes (accesibles desde los endpoints)
_app_telegram: Application = None
_scheduler: AgentScheduler = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Ciclo de vida de la aplicación FastAPI.
    Inicializa todo al arrancar y limpia al detener.
    """
    global _app_telegram, _scheduler

    logger.info("🚀 NEXA Meta Ads Agent — Iniciando en PRODUCCIÓN (Railway)")

    # Inicializar base de datos
    inicializar_base_de_datos()

    # Inicializar componentes
    meta_connector = MetaConnector()
    if settings.tiene_credenciales_meta:
        try:
            meta_connector.inicializar()
        except Exception as e:
            logger.warning(f"Conexión a Meta fallida al arrancar: {e}")

    decision_engine = DecisionEngine()
    report_generator = ReportGenerator()
    nexa_bot = NexaBot()
    action_executor = ActionExecutor(meta_connector, nexa_bot)

    # Configurar aplicación de Telegram con webhook
    _app_telegram = Application.builder().token(settings.telegram_bot_token).build()

    handlers = NexaHandlers(
        nexa_bot=nexa_bot,
        meta_connector=meta_connector,
        decision_engine=decision_engine,
        action_executor=action_executor,
        report_generator=report_generator,
    )
    handlers.registrar_handlers(_app_telegram)

    # Iniciar scheduler
    _scheduler = AgentScheduler(
        meta_connector=meta_connector,
        decision_engine=decision_engine,
        action_executor=action_executor,
        report_generator=report_generator,
        telegram_bot=nexa_bot,
    )
    _scheduler.iniciar()

    # Configurar webhook
    webhook_url = os.getenv("WEBHOOK_URL", "")
    if webhook_url:
        await _app_telegram.bot.set_webhook(
            url=f"{webhook_url}/webhook",
            allowed_updates=["message", "callback_query"],
        )
        logger.info(f"✅ Webhook configurado en: {webhook_url}/webhook")
    else:
        logger.warning("⚠️ WEBHOOK_URL no configurada — el webhook no funcionará")

    await _app_telegram.initialize()
    await _app_telegram.start()

    await nexa_bot.enviar_mensaje("✅ *Agente NEXA iniciado en producción* (Railway)")
    logger.info("✅ Sistema listo")

    yield  # La aplicación está corriendo

    # Cleanup al detener
    logger.info("Deteniendo agente...")
    _scheduler.detener()
    await _app_telegram.stop()
    await _app_telegram.shutdown()
    logger.info("✅ Agente detenido")


# Aplicación FastAPI
app = FastAPI(
    title="NEXA Meta Ads Agent",
    description="Agente autónomo de publicidad para NEXA",
    lifespan=lifespan,
)


@app.post("/webhook")
async def webhook_telegram(request: Request):
    """
    Endpoint que recibe los updates de Telegram via webhook.
    Railway provee la URL pública para configurar en Telegram.
    """
    if _app_telegram is None:
        return Response(status_code=503, content="Agente no inicializado")

    try:
        datos = await request.json()
        update = Update.de_json(datos, _app_telegram.bot)
        await _app_telegram.process_update(update)
        return Response(status_code=200)
    except Exception as e:
        logger.error(f"Error procesando webhook: {e}", exc_info=True)
        return Response(status_code=200)  # Devolver 200 para que Telegram no reintente


@app.get("/health")
async def health_check():
    """
    Endpoint de health check para Railway.
    Railway usa esto para saber si el servicio está funcionando.
    """
    return {
        "status": "ok",
        "agente": "NEXA Meta Ads Agent",
        "dry_run": settings.dry_run,
        "tiene_credenciales_meta": settings.tiene_credenciales_meta,
    }


@app.get("/")
async def root():
    """Página de inicio básica."""
    return {
        "mensaje": "Agente NEXA de Meta Ads operativo",
        "docs": "/docs",
        "health": "/health",
    }


if __name__ == "__main__":
    import uvicorn
    puerto = int(os.getenv("PORT", 8000))
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=puerto,
        reload=False,
    )
