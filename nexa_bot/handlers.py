"""
Handlers de comandos y lenguaje natural del bot de Telegram.
Cada función maneja un comando o tipo de mensaje del usuario.
"""
import asyncio
from typing import TYPE_CHECKING

from telegram import Update
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    ContextTypes, filters
)
from telegram.constants import ParseMode

from config.settings import settings
from database.connection import obtener_sesion
from database.queries import guardar_config, obtener_config, guardar_mensaje_telegram
from nexa_bot.formatter import (
    mensaje_ayuda, mensaje_configuracion, mensaje_sin_credenciales,
    mensaje_test_iniciando, mensaje_bienvenida
)
from utils.logger import obtener_logger

if TYPE_CHECKING:
    from nexa_bot.bot import NexaBot
    from agents.meta_connector import MetaConnector
    from agents.decision_engine import DecisionEngine
    from agents.action_executor import ActionExecutor
    from agents.report_generator import ReportGenerator

logger = obtener_logger("telegram.handlers")


class NexaHandlers:
    """
    Registra y maneja todos los comandos y mensajes del bot de Telegram.

    Los handlers tienen acceso a todos los componentes del agente
    para poder ejecutar ciclos de análisis bajo demanda.
    """

    def __init__(
        self,
        nexa_bot: "NexaBot",
        meta_connector: "MetaConnector",
        decision_engine: "DecisionEngine",
        action_executor: "ActionExecutor",
        report_generator: "ReportGenerator",
    ):
        self.bot = nexa_bot
        self.meta = meta_connector
        self.engine = decision_engine
        self.executor = action_executor
        self.reporter = report_generator

    def registrar_handlers(self, app: Application) -> None:
        """
        Registra todos los handlers en la aplicación de Telegram.

        Args:
            app: Instancia de Application de python-telegram-bot
        """
        app.add_handler(CommandHandler("start", self.cmd_start))
        app.add_handler(CommandHandler("estado", self.cmd_estado))
        app.add_handler(CommandHandler("reporte", self.cmd_reporte))
        app.add_handler(CommandHandler("pausados", self.cmd_pausados))
        app.add_handler(CommandHandler("config", self.cmd_config))
        app.add_handler(CommandHandler("test", self.cmd_test))
        app.add_handler(CommandHandler("ayuda", self.cmd_ayuda))

        # Handler de lenguaje natural (mensajes de texto que no son comandos)
        app.add_handler(
            MessageHandler(filters.TEXT & ~filters.COMMAND, self.manejar_mensaje)
        )

        logger.info("✅ Handlers de Telegram registrados")

    async def _verificar_autorizacion(self, update: Update) -> bool:
        """
        Verifica que el mensaje viene del propietario autorizado.
        Silenciosamente ignora mensajes de otros chats.
        """
        if not self.bot.es_chat_autorizado(update.effective_chat.id):
            logger.warning(
                f"Mensaje ignorado de chat no autorizado: {update.effective_chat.id}"
            )
            return False
        return True

    async def _guardar_mensaje_entrante(self, update: Update) -> None:
        """Guarda el mensaje recibido en el log de la BD."""
        try:
            with obtener_sesion() as db:
                guardar_mensaje_telegram(
                    db=db,
                    direction="IN",
                    message_text=update.message.text or "",
                    chat_id=str(update.effective_chat.id),
                )
        except Exception as e:
            logger.debug(f"No se pudo guardar mensaje en BD: {e}")

    async def cmd_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """
        Handler del comando /start.
        Muestra bienvenida e inicia el onboarding si no hay credenciales.
        """
        if not await self._verificar_autorizacion(update):
            return

        await self._guardar_mensaje_entrante(update)

        if settings.tiene_credenciales_meta:
            # Ya tiene credenciales — mostrar estado
            await update.message.reply_text(
                "✅ *¡Hola de nuevo!*\n\n"
                "El agente está activo y monitoreando tus campañas. "
                "Usá /estado para ver cómo vienen.",
                parse_mode=ParseMode.MARKDOWN,
            )
        else:
            # Iniciar onboarding
            await update.message.reply_text(
                mensaje_bienvenida(),
                parse_mode=ParseMode.MARKDOWN,
            )
            # Iniciar el flujo de onboarding
            from utils.onboarding import OnboardingFlow
            onboarding = OnboardingFlow(self.bot, update.effective_chat.id)
            await onboarding.iniciar(update, context)

    async def cmd_estado(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """
        Handler del comando /estado.
        Muestra el estado actual de todas las campañas.
        """
        if not await self._verificar_autorizacion(update):
            return

        await self._guardar_mensaje_entrante(update)

        if not settings.tiene_credenciales_meta:
            await update.message.reply_text(
                mensaje_sin_credenciales(), parse_mode=ParseMode.MARKDOWN
            )
            return

        await update.message.reply_text(
            "⏳ _Consultando tus campañas..._",
            parse_mode=ParseMode.MARKDOWN,
        )

        try:
            metricas = self.meta.obtener_metricas_cuenta()
            anuncios = self.meta.obtener_anuncios_activos()
            resumen = self.reporter.generar_resumen_estado(metricas, anuncios)
            await update.message.reply_text(resumen, parse_mode=ParseMode.MARKDOWN)

        except Exception as e:
            logger.error(f"Error en cmd_estado: {e}", exc_info=True)
            await update.message.reply_text(
                "⚠️ No pude obtener el estado de las campañas. "
                "Revisá los logs para más detalles."
            )

    async def cmd_reporte(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """
        Handler del comando /reporte.
        Genera y envía el reporte completo del día.
        """
        if not await self._verificar_autorizacion(update):
            return

        await self._guardar_mensaje_entrante(update)

        if not settings.tiene_credenciales_meta:
            await update.message.reply_text(
                mensaje_sin_credenciales(), parse_mode=ParseMode.MARKDOWN
            )
            return

        await update.message.reply_text(
            "📊 _Generando reporte del día..._",
            parse_mode=ParseMode.MARKDOWN,
        )

        try:
            metricas = self.meta.obtener_metricas_cuenta()
            anuncios = self.meta.obtener_anuncios_activos()
            analisis = self.engine.analizar(metricas, anuncios, [])
            reporte = self.reporter.generar_reporte_diario(metricas, anuncios, analisis)
            await update.message.reply_text(reporte, parse_mode=ParseMode.MARKDOWN)

        except Exception as e:
            logger.error(f"Error en cmd_reporte: {e}", exc_info=True)
            await update.message.reply_text(
                "⚠️ No pude generar el reporte. Revisá los logs para más detalles."
            )

    async def cmd_pausados(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """
        Handler del comando /pausados.
        Lista los anuncios que el agente pausó con fecha y razón.
        """
        if not await self._verificar_autorizacion(update):
            return

        await self._guardar_mensaje_entrante(update)

        try:
            lista = self.reporter.generar_lista_pausados()
            await update.message.reply_text(lista, parse_mode=ParseMode.MARKDOWN)
        except Exception as e:
            logger.error(f"Error en cmd_pausados: {e}", exc_info=True)
            await update.message.reply_text("⚠️ Error al obtener la lista de pausados.")

    async def cmd_config(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """
        Handler del comando /config.
        Muestra la configuración actual del agente.
        """
        if not await self._verificar_autorizacion(update):
            return

        await self._guardar_mensaje_entrante(update)

        try:
            with obtener_sesion() as db:
                max_spend = float(obtener_config(db, "max_daily_spend", str(settings.max_daily_spend_usd)))
                interval = int(obtener_config(db, "check_interval_hours", str(settings.check_interval_hours)))
                report_time = obtener_config(db, "report_time", settings.report_time)

            texto = mensaje_configuracion(max_spend, interval, report_time)
            await update.message.reply_text(texto, parse_mode=ParseMode.MARKDOWN)

        except Exception as e:
            logger.error(f"Error en cmd_config: {e}", exc_info=True)
            await update.message.reply_text("⚠️ Error al obtener la configuración.")

    async def cmd_test(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """
        Handler del comando /test.
        Ejecuta un ciclo completo en modo DRY_RUN y muestra los resultados.
        """
        if not await self._verificar_autorizacion(update):
            return

        await self._guardar_mensaje_entrante(update)
        await update.message.reply_text(
            mensaje_test_iniciando(), parse_mode=ParseMode.MARKDOWN
        )

        try:
            if settings.tiene_credenciales_meta:
                metricas = self.meta.obtener_metricas_cuenta()
                anuncios = self.meta.obtener_anuncios_activos()
            else:
                # Si no hay credenciales, usar datos de demostración
                metricas, anuncios = _generar_datos_demo()

            analisis = self.engine.analizar(metricas, anuncios, [])

            # Mostrar resultado del análisis
            n_acciones = len(analisis.get("acciones", []))
            n_alertas = len(analisis.get("alertas", []))
            resumen = analisis.get("resumen", "Sin resumen disponible.")

            resultado = (
                f"✅ *Test completado*\n\n"
                f"📊 *Anuncios analizados:* {len(anuncios)}\n"
                f"❌ *Pausas que haría:* {n_acciones}\n"
                f"⚠️ *Alertas:* {n_alertas}\n\n"
                f"📝 *Análisis:*\n{resumen}\n\n"
                f"_🔵 Modo simulación — no se modificó nada en tus campañas._"
            )

            if analisis.get("acciones"):
                resultado += "\n\n*Acciones simuladas:*"
                for accion in analisis["acciones"]:
                    resultado += (
                        f"\n  ❌ Pausaría: *{accion.get('ad_name', '?')}*\n"
                        f"     Razón: {accion.get('razon_simple', '?')}"
                    )

            await update.message.reply_text(resultado, parse_mode=ParseMode.MARKDOWN)

        except Exception as e:
            logger.error(f"Error en cmd_test: {e}", exc_info=True)
            await update.message.reply_text(
                f"⚠️ Error durante el test: {str(e)[:200]}"
            )

    async def cmd_ayuda(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handler del comando /ayuda. Lista todos los comandos."""
        if not await self._verificar_autorizacion(update):
            return
        await self._guardar_mensaje_entrante(update)
        await update.message.reply_text(
            mensaje_ayuda(), parse_mode=ParseMode.MARKDOWN
        )

    async def manejar_mensaje(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """
        Handler de mensajes de texto en lenguaje natural.
        Usa Claude para interpretar y responder preguntas del usuario.
        """
        if not await self._verificar_autorizacion(update):
            return

        texto = update.message.text or ""
        await self._guardar_mensaje_entrante(update)

        logger.info(f"Mensaje en lenguaje natural recibido: '{texto[:50]}'")

        # Detectar si está intentando modificar configuración
        texto_lower = texto.lower()

        if any(kw in texto_lower for kw in ["cambiar límite", "cambiar limite", "modificar límite"]):
            await self._cmd_cambiar_limite(update, texto)
            return

        # Para el resto, responder con Claude
        try:
            await update.message.reply_text(
                "⏳ _Consultando..._", parse_mode=ParseMode.MARKDOWN
            )

            if settings.tiene_credenciales_meta:
                metricas = self.meta.obtener_metricas_cuenta()
                anuncios = self.meta.obtener_anuncios_activos()
            else:
                metricas, anuncios = _generar_datos_demo()

            respuesta = await self._responder_con_claude(texto, metricas, anuncios)
            await update.message.reply_text(respuesta, parse_mode=ParseMode.MARKDOWN)

        except Exception as e:
            logger.error(f"Error al responder mensaje: {e}", exc_info=True)
            await update.message.reply_text(
                "🤔 No pude procesar tu pregunta en este momento. "
                "Probá con un comando: /estado, /reporte o /ayuda"
            )

    async def _responder_con_claude(
        self, pregunta: str, metricas: dict, anuncios: list
    ) -> str:
        """
        Usa Claude para responder una pregunta en lenguaje natural sobre las campañas.
        """
        import anthropic
        cliente = anthropic.Anthropic(api_key=settings.anthropic_api_key)

        contexto_campanas = f"""
Métricas de la cuenta hoy:
- Gasto total: ${metricas.get('spend_today', 0):.2f} USD
- Impresiones: {metricas.get('impressions', 0):,}
- Clics: {metricas.get('clicks', 0):,}
- Conversiones: {metricas.get('conversions', 0)}

Anuncios ({len(anuncios)}):
{_resumir_anuncios(anuncios)}
"""
        respuesta = cliente.messages.create(
            model="claude-opus-4-6",
            max_tokens=500,
            system=(
                "Sos el asistente del agente de publicidad de NEXA. "
                "Respondé preguntas sobre las campañas de Meta Ads en español rioplatense, "
                "con lenguaje simple sin jerga técnica y usando emojis. "
                "Sé conciso (máximo 3-4 oraciones). "
                "Si no sabés algo, decilo honestamente."
            ),
            messages=[
                {
                    "role": "user",
                    "content": f"Datos actuales:\n{contexto_campanas}\n\nPregunta: {pregunta}",
                }
            ],
        )
        return respuesta.content[0].text

    async def _cmd_cambiar_limite(self, update: Update, texto: str) -> None:
        """Maneja el cambio de límite de gasto desde lenguaje natural."""
        import re
        numeros = re.findall(r'\d+(?:\.\d+)?', texto)
        if not numeros:
            await update.message.reply_text(
                "¿Cuánto querés que sea el nuevo límite? "
                "Escribí algo como: *cambiar límite a 8*",
                parse_mode=ParseMode.MARKDOWN,
            )
            return

        nuevo_limite = float(numeros[0])
        if nuevo_limite > 10:
            await update.message.reply_text(
                f"⚠️ El límite máximo permitido es $10 USD por día. "
                f"No puedo configurar ${nuevo_limite} USD.",
                parse_mode=ParseMode.MARKDOWN,
            )
            return

        with obtener_sesion() as db:
            guardar_config(db, "max_daily_spend", str(nuevo_limite))

        await update.message.reply_text(
            f"✅ Límite diario actualizado a *${nuevo_limite} USD*.\n\n"
            f"A partir de ahora, si el gasto del día llega a ${nuevo_limite} USD "
            f"pausaré todos los anuncios activos.",
            parse_mode=ParseMode.MARKDOWN,
        )


def _generar_datos_demo() -> tuple[dict, list]:
    """
    Genera datos de demostración para usar cuando no hay credenciales de Meta.
    Útil para testear el bot sin una cuenta real.
    """
    metricas = {
        "spend_today": 4.50,
        "impressions": 12500,
        "clicks": 63,
        "conversions": 2,
    }
    anuncios = [
        {
            "ad_id": "demo_001",
            "ad_name": "Anuncio Demo — Servicios NEXA",
            "campaign_id": "camp_demo_001",
            "campaign_name": "Campaña Demo Servicios",
            "adset_id": "adset_demo_001",
            "adset_name": "Público Demo",
            "status": "ACTIVE",
            "effective_status": "ACTIVE",
            "spend": 3.20,
            "impressions": 8500,
            "clicks": 40,
            "ctr": 0.47,  # Bajo CTR — debería activar alerta
            "cpm": 12.50,
            "cpp": 80.00,
            "conversions": 1,
            "frequency": 1.8,
            "age_hours": 36,
        },
        {
            "ad_id": "demo_002",
            "ad_name": "Anuncio Demo — Promoción Especial",
            "campaign_id": "camp_demo_001",
            "campaign_name": "Campaña Demo Servicios",
            "adset_id": "adset_demo_002",
            "adset_name": "Público Demo 2",
            "status": "ACTIVE",
            "effective_status": "ACTIVE",
            "spend": 1.30,
            "impressions": 4000,
            "clicks": 23,
            "ctr": 0.57,
            "cpm": 9.00,
            "cpp": 65.00,
            "conversions": 1,
            "frequency": 1.2,
            "age_hours": 48,
        },
    ]
    return metricas, anuncios


def _resumir_anuncios(anuncios: list) -> str:
    """Genera un resumen textual de los anuncios para el contexto de Claude."""
    if not anuncios:
        return "Sin anuncios."

    lineas = []
    for a in anuncios[:5]:
        lineas.append(
            f"- {a.get('ad_name', '?')}: "
            f"${a.get('spend', 0):.2f} gastado, "
            f"CTR {a.get('ctr', 0):.2f}%, "
            f"{a.get('conversions', 0)} conversiones, "
            f"estado: {a.get('status', '?')}"
        )
    return "\n".join(lineas)
