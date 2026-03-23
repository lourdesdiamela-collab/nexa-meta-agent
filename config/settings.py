"""
Configuración global del sistema NEXA Meta Ads Agent.
Lee y valida todas las variables de entorno al iniciar.
"""
import os
from pathlib import Path
from typing import Optional
from pydantic_settings import BaseSettings
from pydantic import field_validator, model_validator
from dotenv import load_dotenv

# Cargar .env desde la raíz del proyecto
# override=True: el .env siempre gana sobre variables de entorno del sistema vacías
load_dotenv(Path(__file__).parent.parent / ".env", override=True)


class Settings(BaseSettings):
    """
    Configuración centralizada del agente.
    Todas las variables se leen desde el archivo .env.
    Si falta alguna variable crítica, el sistema falla al arrancar
    con un mensaje claro indicando qué falta.
    """

    # --- Anthropic ---
    anthropic_api_key: str

    # --- Telegram ---
    telegram_bot_token: str
    telegram_chat_id: str

    # --- Meta Ads ---
    meta_app_id: Optional[str] = None
    meta_app_secret: Optional[str] = None
    meta_access_token: Optional[str] = None
    meta_ad_account_id: Optional[str] = None

    # --- Base de datos ---
    database_url: str = "sqlite:///nexa_agent.db"

    # --- Configuración del agente ---
    max_daily_spend_usd: float = 10.0
    check_interval_hours: int = 2
    report_time: str = "08:00"
    timezone: str = "America/Argentina/Buenos_Aires"

    # --- Modo de operación ---
    dry_run: bool = True
    environment: str = "local"

    # --- Seguridad ---
    encryption_key: Optional[str] = None

    # --- Umbrales de alertas (reglas de negocio — no tocar) ---
    PAUSE_THRESHOLD_HIGH_SPEND_LOW_CTR_USD: float = 3.0   # pausar si gasto > X y CTR < 0.5%
    PAUSE_THRESHOLD_MIN_CTR: float = 0.5                   # CTR mínimo aceptable (%)
    PAUSE_THRESHOLD_NO_CONVERSION_USD: float = 5.0         # pausar si gasto > X sin conversiones
    PAUSE_THRESHOLD_MAX_CPM: float = 15.0                  # CPM máximo aceptable (USD)
    PAUSE_THRESHOLD_MAX_FREQUENCY: float = 3.0             # Frecuencia máxima
    ALERT_PREVENTIVE_SPEND_USD: float = 8.0                # Alerta preventiva antes de llegar al límite
    ALERT_PREVENTIVE_ABSOLUTE_LIMIT_USD: float = 9.0       # Pausa todos antes de llegar a $10
    MIN_AD_AGE_HOURS: int = 24                             # Período de gracia — no pausar anuncios jóvenes

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False
        extra = "ignore"

    @field_validator("max_daily_spend_usd")
    @classmethod
    def validar_limite_gasto(cls, v: float) -> float:
        """El límite de gasto nunca puede ser mayor a $10 USD en esta versión."""
        if v > 10.0:
            raise ValueError(
                f"⚠️ MAX_DAILY_SPEND_USD no puede superar $10 USD. "
                f"Valor recibido: ${v}. Revisá tu archivo .env."
            )
        return v

    @field_validator("meta_ad_account_id")
    @classmethod
    def validar_formato_cuenta(cls, v: Optional[str]) -> Optional[str]:
        """La cuenta de Meta debe tener el formato act_XXXXXXXXX."""
        if v and not v.startswith("act_"):
            raise ValueError(
                f"⚠️ META_AD_ACCOUNT_ID debe tener el formato 'act_XXXXXXXXX'. "
                f"Valor recibido: '{v}'. Agregá 'act_' al principio."
            )
        return v

    @property
    def tiene_credenciales_meta(self) -> bool:
        """Devuelve True si están configuradas todas las credenciales de Meta."""
        return all([
            self.meta_app_id,
            self.meta_app_secret,
            self.meta_access_token,
            self.meta_ad_account_id,
        ])

    @property
    def es_produccion(self) -> bool:
        """Devuelve True si el entorno es producción (Railway)."""
        return self.environment.lower() == "production"

    @property
    def usar_postgresql(self) -> bool:
        """Devuelve True si la URL de base de datos es PostgreSQL."""
        return self.database_url.startswith("postgresql")


# Instancia global — importar desde cualquier módulo con:
# from config.settings import settings
settings = Settings()
