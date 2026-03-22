"""
Tareas programadas del agente NEXA.
Define y registra los jobs automáticos que corren en background:
- Ciclo de revisión cada 2 horas
- Reporte diario a las 8:00 AM (hora Argentina)
- Verificación de token de Meta cada 7 días
- Alerta preventiva de gasto en cada ciclo
"""
import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo
from typing import TYPE_CHECKING

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from config.settings import settings
from database.connection import obtener_sesion
from database.queries import obtener_acciones_hoy
from utils.logger import obtener_logger

if TYPE_CHECKING:
    from agents.meta_connector import MetaConnector
    from agents.decision_engine import DecisionEngine
    from agents.action_executor import ActionExecutor
    from agents.report_generator import ReportGenerator
    from nexa_bot.bot import NexaBot

logger = obtener_logger("scheduler.tasks")


class AgentScheduler:
    """
    Administra todas las tareas programadas del agente.

    Inicializa el scheduler de APScheduler y registra los jobs
    automáticos que mantienen el agente funcionando 24/7.
    """

    def __init__(
        self,
        meta_connector: "MetaConnector",
        decision_engine: "DecisionEngine",
        action_executor: "ActionExecutor",
        report_generator: "ReportGenerator",
        telegram_bot: "NexaBot",
    ):
        self.meta = meta_connector
        self.engine = decision_engine
        self.executor = action_executor
        self.reporter = report_generator
        self.bot = telegram_bot

        self.tz = ZoneInfo(settings.timezone)

        # Scheduler asíncrono — compatible con python-telegram-bot v20+
        self.scheduler = AsyncIOScheduler(timezone=self.tz)

    def iniciar(self) -> None:
        """
        Registra todos los jobs y arranca el scheduler.
        Llamar una sola vez al iniciar el agente.
        """
        self._registrar_ciclo_revision()
        self._registrar_reporte_diario()
        self._registrar_verificacion_token()

        self.scheduler.start()
        logger.info(
            f"✅ Scheduler iniciado con {len(self.scheduler.get_jobs())} jobs programados"
        )

        # Mostrar los jobs registrados
        for job in self.scheduler.get_jobs():
            logger.info(f"   📅 Job: {job.name} | Próxima ejecución: {job.next_run_time}")

    def detener(self) -> None:
        """Detiene el scheduler limpiamente."""
        if self.scheduler.running:
            self.scheduler.shutdown(wait=False)
            logger.info("Scheduler detenido")

    def _registrar_ciclo_revision(self) -> None:
        """
        Registra el ciclo de revisión automático.
        Corre cada N horas (configurable en settings, default: 2).
        """
        self.scheduler.add_job(
            func=self._ejecutar_ciclo_revision,
            trigger=IntervalTrigger(
                hours=settings.check_interval_hours,
                timezone=self.tz,
            ),
            id="ciclo_revision",
            name="Ciclo de revisión de campañas",
            replace_existing=True,
            misfire_grace_time=600,  # Si se perdió la ejecución, tiene 10 min de gracia
        )
        logger.info(
            f"Job registrado: ciclo de revisión cada {settings.check_interval_hours}h"
        )

    def _registrar_reporte_diario(self) -> None:
        """
        Registra el reporte diario automático.
        Se envía todos los días a la hora configurada en settings (default: 08:00).
        """
        try:
            hora, minuto = settings.report_time.split(":")
        except ValueError:
            hora, minuto = "8", "0"

        self.scheduler.add_job(
            func=self._ejecutar_reporte_diario,
            trigger=CronTrigger(
                hour=int(hora),
                minute=int(minuto),
                timezone=self.tz,
            ),
            id="reporte_diario",
            name="Reporte diario NEXA",
            replace_existing=True,
        )
        logger.info(f"Job registrado: reporte diario a las {settings.report_time} hs")

    def _registrar_verificacion_token(self) -> None:
        """
        Registra la verificación periódica del token de Meta.
        Corre cada 7 días para detectar tokens expirados proactivamente.
        """
        self.scheduler.add_job(
            func=self._verificar_token_meta,
            trigger=IntervalTrigger(days=7, timezone=self.tz),
            id="verificacion_token",
            name="Verificación de token de Meta",
            replace_existing=True,
        )
        logger.info("Job registrado: verificación de token cada 7 días")

    async def _ejecutar_ciclo_revision(self) -> None:
        """
        Ejecuta un ciclo completo de revisión de campañas:
        1. Extrae métricas de Meta
        2. Analiza con el DecisionEngine
        3. Ejecuta acciones si es necesario
        4. Notifica por Telegram si hubo cambios
        """
        logger.info("=" * 50)
        logger.info(f"🔄 CICLO DE REVISIÓN — {datetime.now(self.tz).strftime('%d/%m/%Y %H:%M')}")
        logger.info("=" * 50)

        if not settings.tiene_credenciales_meta:
            logger.warning("Sin credenciales de Meta — ciclo omitido")
            return

        try:
            # 1. Extraer métricas
            metricas_cuenta = self.meta.obtener_metricas_cuenta()
            anuncios = self.meta.obtener_anuncios_activos()

            gasto = metricas_cuenta.get("spend_today", 0)
            logger.info(f"Gasto del día: ${gasto:.2f} / ${settings.max_daily_spend_usd} USD")

            # 2. Alerta preventiva de gasto (antes del análisis completo)
            if gasto >= settings.ALERT_PREVENTIVE_SPEND_USD:
                await self.bot.enviar_mensaje(
                    f"⚠️ *Alerta de gasto*\n\n"
                    f"El gasto del día llegó a *${gasto:.2f} USD* "
                    f"y se acerca al límite de ${settings.max_daily_spend_usd} USD."
                )

            # 3. Obtener acciones previas del día para contexto
            with obtener_sesion() as db:
                acciones_previas = [
                    {"tipo": a.action_type, "target_name": a.target_name, "razon": a.reason}
                    for a in obtener_acciones_hoy(db)
                ]

            # 4. Analizar con el DecisionEngine
            analisis = self.engine.analizar(metricas_cuenta, anuncios, acciones_previas)

            # 5. Ejecutar acciones
            resumen_ejecucion = self.executor.ejecutar_decisiones(analisis)

            # 6. Notificar por Telegram si hubo acciones relevantes
            hubo_acciones = (
                resumen_ejecucion["pausas_ejecutadas"] > 0
                or resumen_ejecucion["alertas_enviadas"] > 0
            )

            if not hubo_acciones:
                logger.info("✅ Ciclo completado sin acciones — todo en orden")
            else:
                logger.info(
                    f"✅ Ciclo completado | "
                    f"Pausas: {resumen_ejecucion['pausas_ejecutadas']} | "
                    f"Alertas: {resumen_ejecucion['alertas_enviadas']}"
                )

        except Exception as e:
            logger.error(f"❌ Error en ciclo de revisión: {e}", exc_info=True)
            # Notificar al propietario solo si el error es persistente
            # (en esta versión, siempre notificamos para ser transparentes)
            try:
                await self.bot.enviar_mensaje(
                    f"⚠️ *Error en el ciclo de revisión*\n\n"
                    f"Hubo un problema técnico: `{str(e)[:200]}`\n\n"
                    f"El agente va a intentar de nuevo en el próximo ciclo."
                )
            except Exception:
                pass  # Si falla el Telegram también, no crashear

    async def _ejecutar_reporte_diario(self) -> None:
        """
        Genera y envía el reporte diario a la hora configurada.
        Si no hay credenciales de Meta, envía un mensaje de estado básico.
        """
        logger.info("📊 Generando reporte diario...")

        try:
            if settings.tiene_credenciales_meta:
                metricas = self.meta.obtener_metricas_cuenta()
                anuncios = self.meta.obtener_anuncios_activos()
                with obtener_sesion() as db:
                    acciones_previas = [
                        {"tipo": a.action_type, "target_name": a.target_name, "razon": a.reason}
                        for a in obtener_acciones_hoy(db)
                    ]
                analisis = self.engine.analizar(metricas, anuncios, acciones_previas)
            else:
                from nexa_bot.handlers import _generar_datos_demo
                metricas, anuncios = _generar_datos_demo()
                analisis = {"acciones": [], "alertas": [], "resumen": "Sin credenciales", "recomendacion": ""}

            reporte = self.reporter.generar_reporte_diario(metricas, anuncios, analisis)
            await self.bot.enviar_mensaje(reporte)
            logger.info("✅ Reporte diario enviado")

        except Exception as e:
            logger.error(f"Error al generar reporte diario: {e}", exc_info=True)

    async def _verificar_token_meta(self) -> None:
        """
        Verifica que el token de Meta sigue siendo válido.
        Si expiró, notifica al propietario con instrucciones para renovarlo.
        """
        logger.info("🔑 Verificando validez del token de Meta...")

        if not settings.tiene_credenciales_meta:
            return

        try:
            token_valido = self.meta.verificar_token()

            if not token_valido:
                from nexa_bot.formatter import mensaje_token_expirado
                await self.bot.enviar_mensaje(mensaje_token_expirado())
                logger.warning("⚠️ Token de Meta expirado — propietario notificado")
            else:
                logger.info("✅ Token de Meta válido")

        except Exception as e:
            logger.error(f"Error al verificar token: {e}", exc_info=True)
