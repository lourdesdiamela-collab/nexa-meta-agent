"""
Modelos de base de datos del agente NEXA.
Define las tablas para historial de campañas, acciones del agente,
configuración y log de mensajes de Telegram.
"""
from datetime import datetime
from typing import Optional
import json
from sqlalchemy import (
    Boolean, Column, DateTime, Float, Integer,
    String, Text, JSON, func
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Clase base para todos los modelos."""
    pass


class CampaignSnapshot(Base):
    """
    Historial de estado de campañas en cada ciclo de revisión.
    Se guarda un registro por anuncio por cada vez que el agente revisa las métricas.
    """
    __tablename__ = "campaigns_snapshot"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Identificadores de Meta
    campaign_id: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    campaign_name: Mapped[str] = mapped_column(String(255), nullable=False)
    adset_id: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    adset_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    ad_id: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, index=True)
    ad_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Estado
    status: Mapped[str] = mapped_column(String(30), nullable=False)  # ACTIVE, PAUSED, etc.
    effective_status: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)

    # Métricas del día
    spend_today: Mapped[float] = mapped_column(Float, default=0.0)
    impressions: Mapped[int] = mapped_column(Integer, default=0)
    clicks: Mapped[int] = mapped_column(Integer, default=0)
    ctr: Mapped[float] = mapped_column(Float, default=0.0)       # Click-through rate (%)
    cpm: Mapped[float] = mapped_column(Float, default=0.0)       # Costo por 1000 impresiones (USD)
    cpp: Mapped[float] = mapped_column(Float, default=0.0)       # Costo por resultado (USD)
    conversions: Mapped[int] = mapped_column(Integer, default=0)
    frequency: Mapped[float] = mapped_column(Float, default=0.0) # Veces que cada persona vio el anuncio

    # Timestamp del chequeo
    checked_at: Mapped[datetime] = mapped_column(
        DateTime, default=func.now(), nullable=False, index=True
    )

    def __repr__(self) -> str:
        return (
            f"<CampaignSnapshot ad='{self.ad_name}' "
            f"spend=${self.spend_today:.2f} ctr={self.ctr:.2f}% "
            f"checked={self.checked_at}>"
        )

    def to_dict(self) -> dict:
        """Convierte el snapshot a diccionario para serialización."""
        return {
            "campaign_id": self.campaign_id,
            "campaign_name": self.campaign_name,
            "ad_id": self.ad_id,
            "ad_name": self.ad_name,
            "status": self.status,
            "spend_today": self.spend_today,
            "impressions": self.impressions,
            "clicks": self.clicks,
            "ctr": self.ctr,
            "cpm": self.cpm,
            "conversions": self.conversions,
            "frequency": self.frequency,
            "checked_at": self.checked_at.isoformat() if self.checked_at else None,
        }


class AgentAction(Base):
    """
    Registro de cada acción tomada por el agente.
    Toda acción (pausa, alerta, reporte) queda registrada aquí con su razón.
    """
    __tablename__ = "agent_actions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Tipo de acción
    action_type: Mapped[str] = mapped_column(
        String(20), nullable=False, index=True
    )  # PAUSE | ALERT | REPORT

    # Objetivo de la acción
    target_id: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    target_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    target_type: Mapped[Optional[str]] = mapped_column(
        String(20), nullable=True
    )  # campaign | adset | ad

    # Justificación en lenguaje simple
    reason: Mapped[str] = mapped_column(Text, nullable=False)

    # Métricas en el momento de la acción (JSON)
    metrics_at_time: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON string

    # Timestamps y flags
    executed_at: Mapped[datetime] = mapped_column(
        DateTime, default=func.now(), nullable=False, index=True
    )
    notified_telegram: Mapped[bool] = mapped_column(Boolean, default=False)
    dry_run: Mapped[bool] = mapped_column(Boolean, default=False)

    def get_metrics(self) -> dict:
        """Deserializa las métricas guardadas como JSON."""
        if self.metrics_at_time:
            try:
                return json.loads(self.metrics_at_time)
            except (json.JSONDecodeError, TypeError):
                return {}
        return {}

    def set_metrics(self, metrics: dict) -> None:
        """Serializa y guarda las métricas como JSON."""
        self.metrics_at_time = json.dumps(metrics, ensure_ascii=False)

    def __repr__(self) -> str:
        modo = "[DRY RUN]" if self.dry_run else "[REAL]"
        return (
            f"<AgentAction {modo} type={self.action_type} "
            f"target='{self.target_name}' at={self.executed_at}>"
        )


class Config(Base):
    """
    Configuración modificable por el usuario desde Telegram.
    Almacena pares clave-valor con los parámetros del agente.
    """
    __tablename__ = "config"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str] = mapped_column(String(500), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=func.now(), onupdate=func.now(), nullable=False
    )

    # Valores default del sistema
    DEFAULTS = {
        "max_daily_spend": "10",
        "check_interval_hours": "2",
        "report_time": "08:00",
        "timezone": "America/Argentina/Buenos_Aires",
        "agent_active": "true",
        "onboarding_completed": "false",
    }

    def __repr__(self) -> str:
        return f"<Config {self.key}={self.value}>"


class TelegramMessage(Base):
    """
    Log de todos los mensajes enviados y recibidos por Telegram.
    Útil para auditar las conversaciones y el historial de notificaciones.
    """
    __tablename__ = "telegram_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    direction: Mapped[str] = mapped_column(String(3), nullable=False)  # IN | OUT
    message_text: Mapped[str] = mapped_column(Text, nullable=False)
    chat_id: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    sent_at: Mapped[datetime] = mapped_column(
        DateTime, default=func.now(), nullable=False, index=True
    )

    def __repr__(self) -> str:
        texto_corto = self.message_text[:50] + "..." if len(self.message_text) > 50 else self.message_text
        return f"<TelegramMessage {self.direction} '{texto_corto}' at={self.sent_at}>"
