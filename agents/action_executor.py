"""
Ejecutor de acciones del agente NEXA.
Toma las decisiones del DecisionEngine y las ejecuta en Meta Ads.
Siempre registra cada acción en la BD y notifica por Telegram.
En modo DRY_RUN simula todo sin tocar nada en Meta.
"""
from typing import Optional, TYPE_CHECKING

from config.settings import settings
from database.connection import obtener_sesion
from database.queries import guardar_accion, marcar_notificado_telegram
from utils.logger import obtener_logger

if TYPE_CHECKING:
    from agents.meta_connector import MetaConnector
    from nexa_bot.bot import NexaBot

logger = obtener_logger("action_executor")


class ActionExecutor:
    """
    Ejecuta las decisiones del motor de análisis.

    Para cada acción:
    1. Verifica que no viola ningún límite absoluto
    2. Registra la acción en la base de datos
    3. Ejecuta en Meta (o simula si DRY_RUN=true)
    4. Notifica por Telegram
    """

    def __init__(
        self,
        meta_connector: "MetaConnector",
        telegram_bot: Optional["NexaBot"] = None,
        dry_run: Optional[bool] = None,
    ):
        """
        Args:
            meta_connector: Conector inicializado con la API de Meta
            telegram_bot: Bot de Telegram para notificaciones (puede ser None en tests)
            dry_run: Si True, simula sin ejecutar en Meta. Default: lee de settings.
        """
        self.meta = meta_connector
        self.bot = telegram_bot
        self.dry_run = dry_run if dry_run is not None else settings.dry_run

        modo = "🔵 DRY RUN (simulación)" if self.dry_run else "🔴 REAL (ejecutando en Meta)"
        logger.info(f"ActionExecutor inicializado en modo {modo}")

    def ejecutar_decisiones(self, resultado_analisis: dict) -> dict:
        """
        Procesa y ejecuta todas las decisiones del motor de análisis.

        Args:
            resultado_analisis: Diccionario con acciones y alertas del DecisionEngine

        Returns:
            Resumen de lo que se ejecutó:
            {pausas_ejecutadas, alertas_enviadas, errores, dry_run}
        """
        acciones = resultado_analisis.get("acciones", [])
        alertas = resultado_analisis.get("alertas", [])

        pausas_exitosas = 0
        pausas_fallidas = 0
        alertas_enviadas = 0

        logger.info(
            f"Ejecutando {len(acciones)} acciones y {len(alertas)} alertas"
            + (" [DRY RUN]" if self.dry_run else " [REAL]")
        )

        # Ejecutar pausas
        for accion in acciones:
            if accion.get("tipo") == "PAUSE":
                exito = self._ejecutar_pausa(accion)
                if exito:
                    pausas_exitosas += 1
                else:
                    pausas_fallidas += 1

        # Enviar alertas
        for alerta in alertas:
            self._enviar_alerta(alerta)
            alertas_enviadas += 1

        # Registrar alerta de gasto si aplica
        resumen_ejecucion = {
            "pausas_ejecutadas": pausas_exitosas,
            "pausas_fallidas": pausas_fallidas,
            "alertas_enviadas": alertas_enviadas,
            "dry_run": self.dry_run,
        }

        return resumen_ejecucion

    def _ejecutar_pausa(self, accion: dict) -> bool:
        """
        Pausa un anuncio en Meta (o simula la pausa en modo DRY_RUN).

        Proceso:
        1. Verificar que la acción no viola límites absolutos
        2. Registrar en base de datos
        3. Ejecutar en Meta (o simular)
        4. Notificar por Telegram

        Args:
            accion: Diccionario con {tipo, ad_id, ad_name, razon_simple, razon_tecnica}

        Returns:
            True si se ejecutó correctamente (o simuló en dry_run), False si hubo error
        """
        ad_id = accion.get("ad_id", "")
        ad_name = accion.get("ad_name", "Anuncio desconocido")
        razon_simple = accion.get("razon_simple", "Sin razón especificada")
        razon_tecnica = accion.get("razon_tecnica", "")

        # Verificar que la acción es válida
        if not ad_id:
            logger.error("No se puede pausar: ad_id vacío en la acción")
            return False

        if not self._verificar_limite_no_violado(accion):
            logger.error(f"Acción rechazada por violar límites absolutos: {accion}")
            return False

        # Registrar en base de datos
        accion_id = None
        try:
            with obtener_sesion() as db:
                accion_bd = guardar_accion(
                    db=db,
                    action_type="PAUSE",
                    reason=razon_simple,
                    target_id=ad_id,
                    target_name=ad_name,
                    target_type="ad",
                    metrics={"razon_tecnica": razon_tecnica},
                    dry_run=self.dry_run,
                )
                accion_id = accion_bd.id
        except Exception as e:
            logger.error(f"Error al guardar acción en BD: {e}", exc_info=True)
            # Continuar de todas formas — el fallo de BD no debe detener la pausa

        # Ejecutar o simular en Meta
        if self.dry_run:
            logger.info(f"[DRY RUN] Simularía pausar anuncio '{ad_name}' (ID: {ad_id})")
            logger.info(f"[DRY RUN] Razón: {razon_simple}")
            exito = True
        else:
            logger.info(f"Pausando anuncio '{ad_name}' (ID: {ad_id})")
            exito = self.meta.pausar_anuncio(ad_id)

            if exito:
                logger.info(f"✅ Anuncio '{ad_name}' pausado correctamente en Meta")
            else:
                logger.error(f"❌ No se pudo pausar '{ad_name}' en Meta")

        # Notificar por Telegram
        if self.bot:
            try:
                mensaje_telegram = self._formatear_mensaje_pausa(
                    ad_name, razon_simple, razon_tecnica, self.dry_run
                )
                self.bot.enviar_mensaje_sync(mensaje_telegram)

                # Marcar como notificado en BD
                if accion_id:
                    with obtener_sesion() as db:
                        marcar_notificado_telegram(db, accion_id)

            except Exception as e:
                logger.error(f"Error al notificar pausa por Telegram: {e}", exc_info=True)
                # La pausa se ejecutó aunque no se pudo notificar
        else:
            logger.debug("Sin bot de Telegram configurado — no se envió notificación")

        return exito

    def _enviar_alerta(self, alerta: dict) -> None:
        """
        Envía una alerta informativa por Telegram y la registra en BD.

        Args:
            alerta: Diccionario con {tipo, mensaje, afecta_a}
        """
        tipo = alerta.get("tipo", "INFO")
        mensaje = alerta.get("mensaje", "")
        afecta_a = alerta.get("afecta_a", "")

        # Registrar en base de datos
        try:
            with obtener_sesion() as db:
                guardar_accion(
                    db=db,
                    action_type="ALERT",
                    reason=mensaje,
                    target_name=afecta_a,
                    target_type="account" if afecta_a == "cuenta general" else "ad",
                    dry_run=self.dry_run,
                )
        except Exception as e:
            logger.error(f"Error al guardar alerta en BD: {e}", exc_info=True)

        # Enviar por Telegram
        if self.bot and mensaje:
            try:
                self.bot.enviar_mensaje_sync(mensaje)
            except Exception as e:
                logger.error(f"Error al enviar alerta por Telegram: {e}", exc_info=True)
        else:
            logger.info(f"[ALERTA {tipo}]: {mensaje}")

    def _verificar_limite_no_violado(self, accion: dict) -> bool:
        """
        Verifica que la acción no viola ningún límite absoluto.
        Solo permite PAUSE — nunca ACTIVATE, CREATE ni MODIFY.

        Args:
            accion: Diccionario con la acción a ejecutar

        Returns:
            True si la acción es permitida, False si viola algún límite
        """
        tipo = accion.get("tipo", "").upper()

        # Solo PAUSE está permitido
        if tipo not in ("PAUSE", "ALERT"):
            logger.critical(
                f"🚨 ACCIÓN BLOQUEADA: Se intentó ejecutar '{tipo}' "
                f"que no está permitida. Solo PAUSE y ALERT son válidas."
            )
            return False

        return True

    def _formatear_mensaje_pausa(
        self,
        ad_name: str,
        razon_simple: str,
        razon_tecnica: str,
        dry_run: bool,
    ) -> str:
        """
        Formatea el mensaje de Telegram para notificar una pausa.

        Args:
            ad_name: Nombre del anuncio pausado
            razon_simple: Explicación en lenguaje simple
            razon_tecnica: Detalle técnico con los números
            dry_run: Si fue simulación o real

        Returns:
            Mensaje formateado con markdown de Telegram
        """
        prefijo = "🔵 *[SIMULACIÓN]* " if dry_run else ""

        return (
            f"{prefijo}❌ *Pausé un anuncio*\n\n"
            f"📢 *Anuncio:* {ad_name}\n\n"
            f"💡 *¿Por qué?* {razon_simple}\n\n"
            f"📊 *Detalle técnico:* `{razon_tecnica}`"
        )
