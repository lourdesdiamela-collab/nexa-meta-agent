"""
Sistema de logging del agente NEXA.
Usa Rich para logs con formato claro y colorido en consola.
Nunca loguea tokens ni credenciales — hay un filtro automático.
"""
import logging
import re
import sys
from typing import Optional
from rich.logging import RichHandler
from rich.console import Console

import io
console = Console(file=io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace") if hasattr(sys.stdout, "buffer") else sys.stdout)

# Patrones de strings que NUNCA deben aparecer en los logs
_PATRONES_SENSIBLES = [
    r"sk-ant-[a-zA-Z0-9\-]+",                  # API keys de Anthropic
    r"EAA[a-zA-Z0-9]+",                          # Tokens de Meta (empiezan con EAA)
    r"\d{10}:[a-zA-Z0-9\-_]+",                   # Tokens de Telegram bot
    r"[0-9a-f]{32}",                              # App secrets de Meta (32 hex chars)
    r"postgres(?:ql)?://[^\s]+",                  # URLs de base de datos con credenciales
]


class FiltroCredenciales(logging.Filter):
    """
    Filtro de logging que reemplaza credenciales en los mensajes
    con [REDACTADO] para que nunca aparezcan en los logs.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        """Aplica el filtro a cada mensaje antes de loguearlo."""
        record.msg = self._redactar(str(record.msg))
        if record.args:
            record.args = tuple(
                self._redactar(str(arg)) if isinstance(arg, str) else arg
                for arg in record.args
            )
        return True

    def _redactar(self, texto: str) -> str:
        """Reemplaza patrones sensibles con [REDACTADO]."""
        for patron in _PATRONES_SENSIBLES:
            texto = re.sub(patron, "[REDACTADO]", texto)
        return texto


def obtener_logger(nombre: str, nivel: Optional[str] = None) -> logging.Logger:
    """
    Crea y configura un logger para el módulo indicado.

    Args:
        nombre: Nombre del módulo (ej: "meta_connector", "decision_engine")
        nivel: Nivel de logging (DEBUG, INFO, WARNING, ERROR). Default: INFO

    Returns:
        Logger configurado con Rich y filtro de credenciales

    Ejemplo:
        logger = obtener_logger(__name__)
        logger.info("Ciclo de revisión iniciado")
    """
    nivel_logging = getattr(logging, (nivel or "INFO").upper(), logging.INFO)

    logger = logging.getLogger(nombre)

    if logger.handlers:
        return logger  # Ya configurado, no duplicar handlers

    logger.setLevel(nivel_logging)

    # Handler para consola con Rich (bonito y colorido)
    handler_consola = RichHandler(
        console=console,
        rich_tracebacks=True,
        tracebacks_show_locals=False,  # No mostrar variables locales (pueden tener credenciales)
        show_time=True,
        show_level=True,
        show_path=True,
    )
    handler_consola.setLevel(nivel_logging)

    # Agregar filtro de credenciales
    filtro = FiltroCredenciales()
    handler_consola.addFilter(filtro)
    logger.addFilter(filtro)

    logger.addHandler(handler_consola)
    logger.propagate = False  # No propagar al root logger para evitar duplicados

    return logger


# Logger raíz del sistema
logger_sistema = obtener_logger("nexa_agent")
