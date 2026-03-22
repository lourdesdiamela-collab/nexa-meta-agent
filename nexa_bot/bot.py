"""
Configuración e inicialización del bot de Telegram del agente NEXA.
El bot es el único canal de comunicación con el propietario.
"""
import asyncio
from typing import Optional

from telegram import Bot
from telegram.error import TelegramError
from telegram.constants import ParseMode

from config.settings import settings
from database.connection import obtener_sesion
from database.queries import guardar_mensaje_telegram
from utils.logger import obtener_logger

logger = obtener_logger("telegram.bot")


class NexaBot:
    """
    Wrapper del bot de Telegram para el agente NEXA.

    Maneja el envío de mensajes proactivos (notificaciones del agente)
    y provee métodos para usar tanto en contextos síncronos como asíncronos.
    """

    def __init__(
        self,
        token: Optional[str] = None,
        chat_id: Optional[str] = None,
    ):
        """
        Args:
            token: Token del bot de Telegram (default: desde settings)
            chat_id: ID del chat del propietario (default: desde settings)
        """
        self.token = token or settings.telegram_bot_token
        self.chat_id = str(chat_id or settings.telegram_chat_id)
        self._bot = Bot(token=self.token)
        logger.info(f"NexaBot inicializado para chat_id: {self.chat_id}")

    async def enviar_mensaje(
        self,
        texto: str,
        chat_id: Optional[str] = None,
        parse_mode: str = ParseMode.MARKDOWN,
        silencioso: bool = False,
    ) -> bool:
        """
        Envía un mensaje de texto por Telegram.

        Reintenta automáticamente hasta 3 veces con backoff exponencial
        si el envío falla.

        Args:
            texto: Contenido del mensaje (soporta Markdown)
            chat_id: Chat destino (default: chat_id del propietario)
            parse_mode: Modo de parseo del texto (default: Markdown)
            silencioso: Si True, no loguea el éxito (para mensajes frecuentes)

        Returns:
            True si se envió correctamente, False si falló después de reintentos
        """
        destino = str(chat_id or self.chat_id)
        MAX_INTENTOS = 3
        espera = 2  # segundos iniciales de espera

        for intento in range(1, MAX_INTENTOS + 1):
            try:
                await self._bot.send_message(
                    chat_id=destino,
                    text=texto,
                    parse_mode=parse_mode,
                    disable_notification=False,
                )

                # Guardar en log de BD
                try:
                    with obtener_sesion() as db:
                        guardar_mensaje_telegram(
                            db=db,
                            direction="OUT",
                            message_text=texto[:500],  # Truncar para no llenar la BD
                            chat_id=destino,
                        )
                except Exception as e:
                    logger.debug(f"No se pudo guardar mensaje en BD: {e}")

                if not silencioso:
                    logger.debug(f"✅ Mensaje enviado a {destino}")
                return True

            except TelegramError as e:
                if intento < MAX_INTENTOS:
                    logger.warning(
                        f"Error al enviar mensaje (intento {intento}/{MAX_INTENTOS}): {e}. "
                        f"Reintentando en {espera}s..."
                    )
                    await asyncio.sleep(espera)
                    espera *= 2  # Backoff exponencial
                else:
                    logger.error(
                        f"❌ No se pudo enviar mensaje después de {MAX_INTENTOS} intentos: {e}"
                    )
                    return False

        return False

    def enviar_mensaje_sync(self, texto: str, chat_id: Optional[str] = None) -> bool:
        """
        Versión síncrona de enviar_mensaje para usar desde código no-async.
        Crea un event loop temporal si no hay uno activo.

        Args:
            texto: Contenido del mensaje
            chat_id: Chat destino (default: chat_id del propietario)

        Returns:
            True si se envió correctamente
        """
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                # Si hay un loop corriendo (ej: dentro de un handler de Telegram),
                # usar asyncio.ensure_future no funciona bien. Crear uno nuevo.
                import concurrent.futures
                with concurrent.futures.ThreadPoolExecutor() as pool:
                    future = pool.submit(
                        asyncio.run,
                        self.enviar_mensaje(texto, chat_id)
                    )
                    return future.result(timeout=30)
            else:
                return loop.run_until_complete(self.enviar_mensaje(texto, chat_id))
        except Exception as e:
            logger.error(f"Error en enviar_mensaje_sync: {e}", exc_info=True)
            return False

    async def verificar_conexion(self) -> bool:
        """
        Verifica que el bot puede conectarse a Telegram.

        Returns:
            True si la conexión es exitosa
        """
        try:
            info = await self._bot.get_me()
            logger.info(f"✅ Bot de Telegram conectado: @{info.username}")
            return True
        except TelegramError as e:
            logger.error(f"❌ Error al conectar bot de Telegram: {e}")
            return False

    def es_chat_autorizado(self, chat_id: int | str) -> bool:
        """
        Verifica que el chat que envía mensajes es el propietario autorizado.
        El bot ignora mensajes de cualquier otro chat.

        Args:
            chat_id: ID del chat que envió el mensaje

        Returns:
            True si el chat está autorizado
        """
        return str(chat_id) == str(self.chat_id)
