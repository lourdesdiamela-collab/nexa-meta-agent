"""
Flujo de onboarding inicial del agente NEXA.
Guía al propietario paso a paso por Telegram para configurar
las credenciales de Meta Ads desde cero.
"""
import asyncio
from typing import Optional, TYPE_CHECKING

from telegram import Update
from telegram.ext import ContextTypes, ConversationHandler, MessageHandler, filters

from config.settings import settings
from database.connection import obtener_sesion
from database.queries import guardar_config
from nexa_bot.formatter import mensaje_onboarding_paso
from utils.logger import obtener_logger

if TYPE_CHECKING:
    from nexa_bot.bot import NexaBot

logger = obtener_logger("onboarding")

# Estados del flujo de conversación
(
    ESTADO_PEDIR_APP_ID,
    ESTADO_PEDIR_APP_SECRET,
    ESTADO_PEDIR_ACCESS_TOKEN,
    ESTADO_PEDIR_ACCOUNT_ID,
    ESTADO_CONFIRMAR,
    ESTADO_COMPLETADO,
) = range(6)

TOTAL_PASOS = 5


class OnboardingFlow:
    """
    Maneja el flujo de configuración inicial del agente por Telegram.
    Guía al propietario paso a paso para ingresar las credenciales de Meta.
    """

    def __init__(self, bot: "NexaBot", chat_id: int):
        self.bot = bot
        self.chat_id = chat_id
        self._datos_temporales: dict = {}

    async def iniciar(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        """Inicia el flujo de onboarding enviando el primer paso."""
        instruccion = (
            "Primero necesito el *App ID* de tu aplicación de Meta.\n\n"
            "📍 *¿Cómo conseguirlo?*\n"
            "1. Andá a https://developers.facebook.com/apps\n"
            "2. Si no tenés una app, creá una nueva (tipo: Business)\n"
            "3. En el panel de tu app, copiá el *App ID* que aparece arriba a la izquierda\n\n"
            "Es un número de 15-16 dígitos. Mandámelo acá:"
        )
        await update.message.reply_text(
            mensaje_onboarding_paso(1, TOTAL_PASOS, "App ID de Meta", instruccion),
            parse_mode="Markdown",
        )
        return ESTADO_PEDIR_APP_ID

    async def recibir_app_id(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> int:
        """Paso 1: Recibe y valida el App ID."""
        app_id = update.message.text.strip()

        if not app_id.isdigit() or len(app_id) < 10:
            await update.message.reply_text(
                "⚠️ Ese no parece un App ID válido. "
                "Debe ser un número de al menos 10 dígitos. "
                "Intentá de nuevo:"
            )
            return ESTADO_PEDIR_APP_ID

        self._datos_temporales["meta_app_id"] = app_id

        instruccion = (
            "Perfecto. Ahora necesito el *App Secret*.\n\n"
            "📍 *¿Dónde está?*\n"
            "En la misma página de tu app en developers.facebook.com:\n"
            "1. Andá a *Configuración → Básica*\n"
            "2. Hacé clic en *Mostrar* al lado de \"Clave secreta de la app\"\n"
            "3. Copiá el código que aparece (32 caracteres)\n\n"
            "Mandámelo acá:"
        )
        await update.message.reply_text(
            mensaje_onboarding_paso(2, TOTAL_PASOS, "App Secret de Meta", instruccion),
            parse_mode="Markdown",
        )
        return ESTADO_PEDIR_APP_SECRET

    async def recibir_app_secret(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> int:
        """Paso 2: Recibe y valida el App Secret."""
        secret = update.message.text.strip()

        if len(secret) < 16:
            await update.message.reply_text(
                "⚠️ El App Secret parece muy corto. Debería tener 32 caracteres. "
                "¿Revisás que lo copiaste completo?"
            )
            return ESTADO_PEDIR_APP_SECRET

        self._datos_temporales["meta_app_secret"] = secret

        instruccion = (
            "Ahora necesito el *Access Token* de larga duración.\n\n"
            "📍 *¿Cómo conseguirlo?*\n"
            "1. Andá a https://developers.facebook.com/tools/explorer\n"
            "2. Seleccioná tu app en el menú de la derecha\n"
            "3. Hacé clic en *Generate Access Token*\n"
            "4. Elegí todos los permisos necesarios:\n"
            "   ✅ ads\\_management\n"
            "   ✅ ads\\_read\n"
            "   ✅ business\\_management\n"
            "5. Copiá el token generado (empieza con EAA...)\n\n"
            "⚠️ *Importante:* Para que dure más tiempo, "
            "convertilo a token de larga duración desde:\n"
            "https://developers.facebook.com/tools/debug/accesstoken\n\n"
            "Mandámelo acá:"
        )
        await update.message.reply_text(
            mensaje_onboarding_paso(3, TOTAL_PASOS, "Access Token de Meta", instruccion),
            parse_mode="Markdown",
        )
        return ESTADO_PEDIR_ACCESS_TOKEN

    async def recibir_access_token(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> int:
        """Paso 3: Recibe y valida el Access Token."""
        token = update.message.text.strip()

        if not token.startswith("EAA") or len(token) < 50:
            await update.message.reply_text(
                "⚠️ Ese token no parece válido. "
                "Debe empezar con 'EAA' y tener más de 50 caracteres. "
                "Revisá que lo copiaste completo."
            )
            return ESTADO_PEDIR_ACCESS_TOKEN

        self._datos_temporales["meta_access_token"] = token

        instruccion = (
            "Último dato: el *ID de tu cuenta publicitaria*.\n\n"
            "📍 *¿Dónde está?*\n"
            "1. Andá a https://business.facebook.com/adsmanager\n"
            "2. En la URL o en la parte superior izquierda vas a ver un número\n"
            "3. El formato es: `act_XXXXXXXXXXXXXXXXX`\n\n"
            "Si el número que ves es `123456789`, mandame: `act_123456789`\n"
            "(con el prefijo `act_` adelante)"
        )
        await update.message.reply_text(
            mensaje_onboarding_paso(4, TOTAL_PASOS, "ID de cuenta publicitaria", instruccion),
            parse_mode="Markdown",
        )
        return ESTADO_PEDIR_ACCOUNT_ID

    async def recibir_account_id(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> int:
        """Paso 4: Recibe y valida el Account ID."""
        account_id = update.message.text.strip()

        if not account_id.startswith("act_"):
            account_id = f"act_{account_id}"

        self._datos_temporales["meta_ad_account_id"] = account_id

        # Mostrar resumen para confirmar
        await update.message.reply_text(
            f"📋 *Revisá que todo esté bien:*\n\n"
            f"✅ App ID: `{self._datos_temporales['meta_app_id']}`\n"
            f"✅ App Secret: `{'*' * 8}...` (guardado de forma segura)\n"
            f"✅ Access Token: `EAA...` (guardado de forma segura)\n"
            f"✅ Cuenta Ads: `{account_id}`\n\n"
            f"¿Todo correcto? Escribí *sí* para guardar y activar el agente, "
            f"o *no* para empezar de nuevo.",
            parse_mode="Markdown",
        )
        return ESTADO_CONFIRMAR

    async def confirmar_configuracion(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> int:
        """Paso 5: Confirma y guarda la configuración."""
        respuesta = update.message.text.strip().lower()

        if respuesta not in ("sí", "si", "s", "yes", "y"):
            await update.message.reply_text(
                "Okay, descartamos todo. Cuando quieras empezar de nuevo, "
                "usá /start."
            )
            self._datos_temporales.clear()
            return ConversationHandler.END

        # Guardar en la base de datos
        try:
            with obtener_sesion() as db:
                for key, value in self._datos_temporales.items():
                    guardar_config(db, key, value)
                guardar_config(db, "onboarding_completed", "true")
                guardar_config(db, "agent_active", "true")

            await update.message.reply_text(
                "🎉 *¡Todo configurado!*\n\n"
                "Guardé tus credenciales de forma segura. "
                "El agente ya está activo y monitoreando tus campañas.\n\n"
                "📊 En unos segundos te muestro el estado actual...",
                parse_mode="Markdown",
            )

            # Pequeña pausa dramática
            await asyncio.sleep(2)

            await update.message.reply_text(
                "✅ *Agente NEXA activado correctamente*\n\n"
                "• Revisaré tus campañas cada 2 horas\n"
                "• Te enviaré el reporte diario a las 8:00 AM\n"
                "• Te aviso si hay que pausar algo\n"
                "• Límite de seguridad: $10 USD/día\n\n"
                "Usá /ayuda para ver todos los comandos disponibles.",
                parse_mode="Markdown",
            )

            self._datos_temporales.clear()
            return ConversationHandler.END

        except Exception as e:
            logger.error(f"Error al guardar configuración de onboarding: {e}", exc_info=True)
            await update.message.reply_text(
                "⚠️ Hubo un error al guardar la configuración. "
                "Intentá de nuevo con /start."
            )
            return ConversationHandler.END
