"""
Conector con la API de Meta Ads.
Extrae métricas de campañas, conjuntos de anuncios y anuncios.
Maneja errores de API, rate limiting y tokens expirados.
"""
import time
from datetime import datetime, timezone
from typing import Optional
from tenacity import (
    retry, stop_after_attempt, wait_exponential,
    retry_if_exception_type, before_sleep_log
)
import logging

from config.settings import settings
from utils.logger import obtener_logger

logger = obtener_logger("meta_connector")

# Importación condicional del SDK de Meta para poder testear sin credenciales reales
try:
    from facebook_business.api import FacebookAdsApi
    from facebook_business.adobjects.adaccount import AdAccount
    from facebook_business.adobjects.campaign import Campaign
    from facebook_business.adobjects.adset import AdSet
    from facebook_business.adobjects.ad import Ad
    from facebook_business.adobjects.adsinsights import AdsInsights
    from facebook_business.exceptions import FacebookRequestError
    FACEBOOK_SDK_DISPONIBLE = True
except ImportError:
    logger.warning("facebook-business SDK no instalado — operando en modo simulación")
    FACEBOOK_SDK_DISPONIBLE = False
    FacebookRequestError = Exception  # Alias para que el código no falle


# Campos de métricas que el agente necesita de cada anuncio
CAMPOS_INSIGHTS = [
    "spend",
    "impressions",
    "clicks",
    "ctr",
    "cpm",
    "cpp",
    "actions",
    "cost_per_action_type",
    "frequency",
]

CAMPOS_ANUNCIO = [
    "id",
    "name",
    "status",
    "effective_status",
    "created_time",
    "campaign_id",
    "adset_id",
]


class MetaConectorError(Exception):
    """Error base del conector de Meta."""
    pass


class TokenExpiradoError(MetaConectorError):
    """El token de acceso de Meta expiró o fue revocado."""
    pass


class RateLimitError(MetaConectorError):
    """Se alcanzó el límite de llamadas a la API de Meta."""
    pass


class MetaConnector:
    """
    Conector principal con la API de Meta Ads.

    Responsabilidades:
    - Inicializar la conexión con el SDK de facebook-business
    - Extraer campañas, ad sets, anuncios y sus métricas
    - Ejecutar acciones (pausar anuncios)
    - Manejar errores de rate limiting con reintentos automáticos
    - Detectar y reportar tokens expirados
    """

    def __init__(
        self,
        app_id: Optional[str] = None,
        app_secret: Optional[str] = None,
        access_token: Optional[str] = None,
        ad_account_id: Optional[str] = None,
    ):
        """
        Inicializa el conector con las credenciales de Meta.

        Args:
            app_id: ID de la aplicación de Meta (default: desde settings)
            app_secret: Secret de la aplicación (default: desde settings)
            access_token: Token de acceso de larga duración (default: desde settings)
            ad_account_id: ID de la cuenta publicitaria en formato act_XXXX (default: desde settings)
        """
        self.app_id = app_id or settings.meta_app_id
        self.app_secret = app_secret or settings.meta_app_secret
        self.access_token = access_token or settings.meta_access_token
        self.ad_account_id = ad_account_id or settings.meta_ad_account_id
        self._inicializado = False

    def inicializar(self) -> bool:
        """
        Conecta con la API de Meta y verifica que las credenciales son válidas.

        Returns:
            True si la conexión fue exitosa, False si faltan credenciales

        Raises:
            TokenExpiradoError: Si el token de acceso expiró
            MetaConectorError: Si hay otro problema con la conexión
        """
        if not settings.tiene_credenciales_meta:
            logger.warning(
                "Credenciales de Meta no configuradas. "
                "El agente operará sin conectarse a Meta hasta que completes el onboarding."
            )
            return False

        if not FACEBOOK_SDK_DISPONIBLE:
            logger.error("facebook-business SDK no instalado. Ejecutá: pip install facebook-business")
            return False

        try:
            FacebookAdsApi.init(
                app_id=self.app_id,
                app_secret=self.app_secret,
                access_token=self.access_token,
            )
            # Verificar que la cuenta es accesible
            cuenta = AdAccount(self.ad_account_id)
            info = cuenta.api_get(fields=["id", "name", "account_status"])
            logger.info(f"✅ Conectado a Meta Ads: cuenta '{info.get('name', self.ad_account_id)}'")
            self._inicializado = True
            return True

        except FacebookRequestError as e:
            if e.api_error_code() in [190, 102, 467]:  # Códigos de token inválido/expirado
                raise TokenExpiradoError(
                    f"Tu token de Meta expiró. Código de error: {e.api_error_code()}. "
                    f"Necesitás renovarlo desde el Graph API Explorer."
                )
            raise MetaConectorError(f"Error al conectar con Meta: {e.api_error_message()}")

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=60),
        retry=retry_if_exception_type(RateLimitError),
        before_sleep=before_sleep_log(logger, logging.WARNING),
    )
    def obtener_metricas_cuenta(self) -> dict:
        """
        Obtiene el gasto total de la cuenta publicitaria en el día de hoy.

        Returns:
            Diccionario con métricas a nivel cuenta:
            {spend_today, impressions, clicks, conversions}

        Raises:
            RateLimitError: Si se alcanzó el límite de la API (se reintenta automáticamente)
            TokenExpiradoError: Si el token expiró
        """
        if not self._inicializado:
            return {"spend_today": 0.0, "impressions": 0, "clicks": 0, "conversions": 0}

        try:
            cuenta = AdAccount(self.ad_account_id)
            insights = cuenta.get_insights(
                params={"date_preset": "today", "level": "account"},
                fields=["spend", "impressions", "clicks", "actions"],
            )

            if not insights:
                return {"spend_today": 0.0, "impressions": 0, "clicks": 0, "conversions": 0}

            data = insights[0]
            conversiones = self._extraer_conversiones(data.get("actions", []))

            return {
                "spend_today": float(data.get("spend", 0) or 0),
                "impressions": int(data.get("impressions", 0) or 0),
                "clicks": int(data.get("clicks", 0) or 0),
                "conversions": conversiones,
            }

        except FacebookRequestError as e:
            return self._manejar_error_meta(e)

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=60),
        retry=retry_if_exception_type(RateLimitError),
        before_sleep=before_sleep_log(logger, logging.WARNING),
    )
    def obtener_anuncios_activos(self) -> list[dict]:
        """
        Obtiene todos los anuncios activos de la cuenta con sus métricas del día.

        Returns:
            Lista de diccionarios con datos de cada anuncio:
            [{id, name, status, campaign_id, campaign_name,
              spend, impressions, clicks, ctr, cpm, conversions,
              frequency, age_hours}, ...]

        Raises:
            RateLimitError: Si se alcanzó el límite de la API
            TokenExpiradoError: Si el token expiró
        """
        if not self._inicializado:
            logger.warning("MetaConnector no inicializado — devolviendo lista vacía")
            return []

        try:
            cuenta = AdAccount(self.ad_account_id)
            anuncios_raw = cuenta.get_ads(
                fields=CAMPOS_ANUNCIO,
                params={"effective_status": ["ACTIVE", "PAUSED"]},
            )

            anuncios = []
            for anuncio in anuncios_raw:
                datos = self._enriquecer_con_insights(anuncio)
                if datos:
                    anuncios.append(datos)

            logger.info(f"Anuncios obtenidos de Meta: {len(anuncios)}")
            return anuncios

        except FacebookRequestError as e:
            return self._manejar_error_meta(e)

    def _enriquecer_con_insights(self, anuncio: "Ad") -> Optional[dict]:
        """
        Obtiene las métricas del día para un anuncio específico.

        Args:
            anuncio: Objeto Ad del SDK de Meta

        Returns:
            Diccionario con todos los datos del anuncio + sus métricas,
            o None si no se pudo obtener la información
        """
        try:
            ad_id = anuncio["id"]
            created_time_str = anuncio.get("created_time", "")

            # Calcular antigüedad del anuncio
            age_hours = self._calcular_antiguedad_horas(created_time_str)

            # Obtener métricas del día
            insights = anuncio.get_insights(
                params={"date_preset": "today"},
                fields=CAMPOS_INSIGHTS,
            )

            if insights:
                data = insights[0]
            else:
                # Sin datos aún (anuncio nuevo o sin actividad hoy)
                data = {}

            conversiones = self._extraer_conversiones(data.get("actions", []))

            # Obtener nombre de campaña y ad set
            campaign_name = ""
            adset_name = ""
            try:
                if anuncio.get("campaign_id"):
                    camp = Campaign(anuncio["campaign_id"])
                    camp_data = camp.api_get(fields=["name"])
                    campaign_name = camp_data.get("name", "")
                if anuncio.get("adset_id"):
                    adset = AdSet(anuncio["adset_id"])
                    adset_data = adset.api_get(fields=["name"])
                    adset_name = adset_data.get("name", "")
            except Exception:
                pass  # Si falla la obtención de nombres, no es crítico

            return {
                "ad_id": ad_id,
                "ad_name": anuncio.get("name", f"Anuncio {ad_id}"),
                "status": anuncio.get("status", "UNKNOWN"),
                "effective_status": anuncio.get("effective_status", "UNKNOWN"),
                "campaign_id": anuncio.get("campaign_id", ""),
                "campaign_name": campaign_name,
                "adset_id": anuncio.get("adset_id", ""),
                "adset_name": adset_name,
                "spend": float(data.get("spend", 0) or 0),
                "impressions": int(data.get("impressions", 0) or 0),
                "clicks": int(data.get("clicks", 0) or 0),
                "ctr": float(data.get("ctr", 0) or 0),
                "cpm": float(data.get("cpm", 0) or 0),
                "cpp": float(data.get("cpp", 0) or 0),
                "conversions": conversiones,
                "frequency": float(data.get("frequency", 0) or 0),
                "age_hours": age_hours,
            }

        except Exception as e:
            logger.error(f"Error al enriquecer anuncio {anuncio.get('id', '?')}: {e}", exc_info=True)
            return None

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=30),
        retry=retry_if_exception_type(RateLimitError),
        before_sleep=before_sleep_log(logger, logging.WARNING),
    )
    def pausar_anuncio(self, ad_id: str) -> bool:
        """
        Pausa un anuncio en Meta Ads.

        Args:
            ad_id: ID del anuncio a pausar

        Returns:
            True si se pausó correctamente, False si hubo error

        Raises:
            RateLimitError: Si se alcanzó el límite de la API
        """
        if not self._inicializado:
            logger.error(f"No se puede pausar {ad_id}: MetaConnector no inicializado")
            return False

        try:
            anuncio = Ad(ad_id)
            anuncio.api_update(params={"status": "PAUSED"})
            logger.info(f"✅ Anuncio {ad_id} pausado en Meta")
            return True

        except FacebookRequestError as e:
            logger.error(f"Error al pausar anuncio {ad_id}: {e.api_error_message()}")
            return False

    def verificar_token(self) -> bool:
        """
        Verifica que el token de acceso sigue siendo válido.

        Returns:
            True si el token es válido, False si expiró
        """
        if not self._inicializado:
            return False

        try:
            cuenta = AdAccount(self.ad_account_id)
            cuenta.api_get(fields=["id"])
            return True
        except FacebookRequestError as e:
            if e.api_error_code() in [190, 102, 467]:
                logger.warning("Token de Meta expirado o inválido")
                return False
            return True

    def _extraer_conversiones(self, actions: list) -> int:
        """
        Suma las conversiones relevantes del campo 'actions' de Meta.
        Cuenta: leads, purchases y conversaciones iniciadas en mensajería.
        """
        tipos_conversion = {"lead", "purchase", "messaging_conversation_started_7d"}
        total = 0
        for action in actions:
            if action.get("action_type") in tipos_conversion:
                total += int(action.get("value", 0) or 0)
        return total

    def _calcular_antiguedad_horas(self, created_time_str: str) -> float:
        """
        Calcula cuántas horas tiene un anuncio desde su creación.

        Args:
            created_time_str: Fecha de creación en formato ISO 8601 de Meta

        Returns:
            Antigüedad en horas (0 si no se puede calcular)
        """
        if not created_time_str:
            return 0.0

        try:
            # Meta devuelve fechas en UTC con timezone info
            created_time = datetime.fromisoformat(
                created_time_str.replace("Z", "+00:00")
            )
            ahora = datetime.now(timezone.utc)
            delta = ahora - created_time
            return delta.total_seconds() / 3600
        except (ValueError, TypeError):
            return 0.0

    def _manejar_error_meta(self, error: "FacebookRequestError"):
        """
        Clasifica y re-lanza errores de Meta API.

        Args:
            error: Error de la librería facebook-business

        Raises:
            TokenExpiradoError: Para errores de autenticación
            RateLimitError: Para errores de rate limiting
            MetaConectorError: Para otros errores
        """
        codigo = error.api_error_code()
        mensaje = error.api_error_message()

        if codigo in [190, 102, 467]:
            raise TokenExpiradoError(
                f"Token de Meta expirado (código {codigo}). "
                f"Renovalo desde el Graph API Explorer."
            )
        elif codigo in [4, 17, 32]:  # Rate limiting
            retry_after = getattr(error, 'http_headers', {}).get('Retry-After', 60)
            logger.warning(f"Rate limit de Meta. Esperando {retry_after}s antes de reintentar...")
            time.sleep(int(retry_after))
            raise RateLimitError(f"Rate limit alcanzado: {mensaje}")
        else:
            raise MetaConectorError(f"Error de Meta API (código {codigo}): {mensaje}")
