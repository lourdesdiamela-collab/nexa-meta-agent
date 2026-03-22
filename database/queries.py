"""
Queries frecuentes a la base de datos.
Centraliza las consultas más usadas en el sistema para evitar
repetir lógica de SQLAlchemy en múltiples módulos.
"""
import json
from datetime import datetime, date
from typing import Optional
from sqlalchemy.orm import Session
from sqlalchemy import desc, func

from database.models import AgentAction, CampaignSnapshot, Config, TelegramMessage
from utils.logger import obtener_logger

logger = obtener_logger("database.queries")


# ============================================================
# Queries de acciones del agente
# ============================================================

def guardar_accion(
    db: Session,
    action_type: str,
    reason: str,
    target_id: Optional[str] = None,
    target_name: Optional[str] = None,
    target_type: Optional[str] = None,
    metrics: Optional[dict] = None,
    dry_run: bool = False,
) -> AgentAction:
    """
    Guarda una acción del agente en la base de datos.

    Args:
        db: Sesión de SQLAlchemy
        action_type: Tipo de acción (PAUSE | ALERT | REPORT)
        reason: Explicación en lenguaje simple de por qué se tomó la acción
        target_id: ID del objeto afectado en Meta (ad_id, campaign_id, etc.)
        target_name: Nombre legible del objeto afectado
        target_type: Tipo de objeto (campaign | adset | ad)
        metrics: Diccionario con las métricas en el momento de la acción
        dry_run: True si fue una simulación (no se ejecutó en Meta)

    Returns:
        La acción guardada con su ID asignado
    """
    accion = AgentAction(
        action_type=action_type,
        reason=reason,
        target_id=target_id,
        target_name=target_name,
        target_type=target_type,
        dry_run=dry_run,
    )
    if metrics:
        accion.set_metrics(metrics)

    db.add(accion)
    db.flush()  # Asignar ID sin hacer commit todavía
    logger.debug(f"Acción guardada: {action_type} → {target_name or 'sistema'}")
    return accion


def obtener_acciones_hoy(db: Session, solo_reales: bool = False) -> list[AgentAction]:
    """
    Obtiene todas las acciones del agente realizadas hoy.

    Args:
        db: Sesión de SQLAlchemy
        solo_reales: Si True, excluye las acciones de DRY_RUN

    Returns:
        Lista de acciones ordenadas por hora descendente
    """
    hoy = date.today()
    query = db.query(AgentAction).filter(
        func.date(AgentAction.executed_at) == hoy
    )
    if solo_reales:
        query = query.filter(AgentAction.dry_run == False)

    return query.order_by(desc(AgentAction.executed_at)).all()


def obtener_anuncios_pausados(db: Session, limit: int = 20) -> list[AgentAction]:
    """
    Obtiene los anuncios que el agente pausó, más recientes primero.

    Args:
        db: Sesión de SQLAlchemy
        limit: Cantidad máxima de resultados

    Returns:
        Lista de acciones de tipo PAUSE
    """
    return (
        db.query(AgentAction)
        .filter(AgentAction.action_type == "PAUSE")
        .order_by(desc(AgentAction.executed_at))
        .limit(limit)
        .all()
    )


def marcar_notificado_telegram(db: Session, accion_id: int) -> None:
    """Marca una acción como notificada por Telegram."""
    accion = db.query(AgentAction).filter(AgentAction.id == accion_id).first()
    if accion:
        accion.notified_telegram = True


# ============================================================
# Queries de snapshots de campañas
# ============================================================

def guardar_snapshot(db: Session, datos: dict) -> CampaignSnapshot:
    """
    Guarda el estado actual de un anuncio/campaña en la BD.

    Args:
        db: Sesión de SQLAlchemy
        datos: Diccionario con las métricas extraídas de Meta

    Returns:
        El snapshot guardado
    """
    snapshot = CampaignSnapshot(**datos)
    db.add(snapshot)
    return snapshot


def obtener_ultimo_snapshot(db: Session, ad_id: str) -> Optional[CampaignSnapshot]:
    """
    Obtiene el snapshot más reciente de un anuncio específico.

    Args:
        db: Sesión de SQLAlchemy
        ad_id: ID del anuncio en Meta

    Returns:
        El snapshot más reciente, o None si no hay registros
    """
    return (
        db.query(CampaignSnapshot)
        .filter(CampaignSnapshot.ad_id == ad_id)
        .order_by(desc(CampaignSnapshot.checked_at))
        .first()
    )


def obtener_snapshots_hoy(db: Session) -> list[CampaignSnapshot]:
    """
    Obtiene el último snapshot de cada anuncio del día de hoy.

    Returns:
        Lista de snapshots únicos por anuncio (el más reciente del día)
    """
    hoy = date.today()
    subquery = (
        db.query(
            CampaignSnapshot.ad_id,
            func.max(CampaignSnapshot.checked_at).label("max_checked")
        )
        .filter(func.date(CampaignSnapshot.checked_at) == hoy)
        .group_by(CampaignSnapshot.ad_id)
        .subquery()
    )

    return (
        db.query(CampaignSnapshot)
        .join(
            subquery,
            (CampaignSnapshot.ad_id == subquery.c.ad_id) &
            (CampaignSnapshot.checked_at == subquery.c.max_checked)
        )
        .all()
    )


# ============================================================
# Queries de configuración
# ============================================================

def obtener_config(db: Session, key: str, default: Optional[str] = None) -> Optional[str]:
    """
    Lee un valor de configuración de la base de datos.

    Args:
        db: Sesión de SQLAlchemy
        key: Clave del parámetro de configuración
        default: Valor por defecto si no existe en la BD

    Returns:
        Valor del parámetro como string, o el default
    """
    config = db.query(Config).filter(Config.key == key).first()
    if config:
        return config.value
    return default


def guardar_config(db: Session, key: str, value: str) -> Config:
    """
    Guarda o actualiza un valor de configuración.

    Args:
        db: Sesión de SQLAlchemy
        key: Clave del parámetro
        value: Nuevo valor (siempre como string)

    Returns:
        El objeto Config guardado
    """
    config = db.query(Config).filter(Config.key == key).first()
    if config:
        config.value = value
        config.updated_at = datetime.utcnow()
    else:
        config = Config(key=key, value=value)
        db.add(config)

    logger.debug(f"Config actualizada: {key} = {value}")
    return config


# ============================================================
# Queries de mensajes de Telegram
# ============================================================

def guardar_mensaje_telegram(
    db: Session,
    direction: str,
    message_text: str,
    chat_id: str,
) -> TelegramMessage:
    """
    Guarda un mensaje de Telegram en el log.

    Args:
        db: Sesión de SQLAlchemy
        direction: 'IN' (recibido) o 'OUT' (enviado)
        message_text: Contenido del mensaje
        chat_id: ID del chat de Telegram

    Returns:
        El mensaje guardado
    """
    mensaje = TelegramMessage(
        direction=direction,
        message_text=message_text,
        chat_id=str(chat_id),
    )
    db.add(mensaje)
    return mensaje
