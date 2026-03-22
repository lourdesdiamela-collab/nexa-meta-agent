"""
Formateador de mensajes para Telegram.
Centraliza el formateo de todos los mensajes que envía el bot.
Todos los mensajes usan español rioplatense y emojis.
"""
from datetime import datetime
from zoneinfo import ZoneInfo

from config.settings import settings


def mensaje_bienvenida() -> str:
    """Mensaje de bienvenida cuando el bot se conecta por primera vez."""
    return (
        "👋 *¡Hola! Soy el agente de publicidad de NEXA.*\n\n"
        "Mi trabajo es vigilar tus campañas de Meta Ads las 24 horas "
        "y pausar automáticamente los anuncios que no estén funcionando bien.\n\n"
        "📋 *Lo que puedo hacer por vos:*\n"
        "  • Monitorear campañas cada 2 horas\n"
        "  • Pausar anuncios con bajo rendimiento\n"
        "  • Enviarte reportes diarios a las 8:00 AM\n"
        "  • Alertarte si el gasto se acerca al límite\n\n"
        "🔒 *Límite de seguridad:* $10 USD/día máximo\n\n"
        "Para empezar, usá /start para configurar tus credenciales de Meta."
    )


def mensaje_ayuda() -> str:
    """Lista de comandos disponibles."""
    return (
        "🤖 *Comandos disponibles:*\n\n"
        "📊 /estado — Estado actual de todas las campañas\n"
        "📋 /reporte — Reporte completo del día\n"
        "🚫 /pausados — Anuncios que pausé y por qué\n"
        "⚙️ /config — Ver y modificar los límites\n"
        "🧪 /test — Probar el agente en modo simulación\n"
        "❓ /ayuda — Esta lista de comandos\n\n"
        "💬 *También podés preguntarme en lenguaje natural:*\n"
        "  • \"¿Cómo vienen mis campañas?\"\n"
        "  • \"¿Cuánto gasté hoy?\"\n"
        "  • \"¿Qué está andando mejor?\"\n"
        "  • \"¿Por qué pausaste ese anuncio?\""
    )


def mensaje_sin_credenciales() -> str:
    """Mensaje cuando no están configuradas las credenciales de Meta."""
    return (
        "⚠️ *Todavía no configuraste tus credenciales de Meta.*\n\n"
        "Usá /start para iniciar el proceso de configuración paso a paso. "
        "Te lleva menos de 10 minutos."
    )


def mensaje_configuracion(max_spend: float, check_interval: int, report_time: str) -> str:
    """Muestra la configuración actual del agente."""
    return (
        "⚙️ *Configuración actual del agente:*\n\n"
        f"💰 Gasto máximo diario: *${max_spend} USD*\n"
        f"⏰ Revisión automática: cada *{check_interval} horas*\n"
        f"📊 Reporte diario: *{report_time} hs* (hora Argentina)\n\n"
        "Para modificar estos valores, escribime:\n"
        "  `cambiar límite a [número]`\n"
        "  `cambiar intervalo a [horas]`\n"
        "  `cambiar reporte a [HH:MM]`"
    )


def mensaje_test_iniciando() -> str:
    """Mensaje cuando el usuario inicia un test."""
    return (
        "🧪 *Iniciando test en modo simulación...*\n\n"
        "Voy a ejecutar un ciclo completo de revisión pero sin "
        "hacer cambios reales en tus campañas. "
        "Te muestro qué haría si estuviera en modo real.\n\n"
        "⏳ _Esto puede tomar unos segundos..._"
    )


def mensaje_token_expirado() -> str:
    """Alerta cuando el token de Meta expiró."""
    return (
        "🔑 *¡El token de Meta expiró!*\n\n"
        "Necesitás renovarlo para que yo pueda seguir trabajando. "
        "Acá te explico cómo:\n\n"
        "1️⃣ Andá a https://developers.facebook.com/tools/explorer\n"
        "2️⃣ Seleccioná tu aplicación en el menú\n"
        "3️⃣ Hacé clic en \"Generate Access Token\"\n"
        "4️⃣ Copiá el token y mandámelo acá\n\n"
        "⚠️ *Mientras tanto, pausé mi actividad automática para no hacer nada sin los permisos correctos.*"
    )


def mensaje_error_bd(duracion_minutos: int) -> str:
    """Alerta cuando la base de datos no responde."""
    return (
        f"🚨 *Problema técnico — Base de datos no responde*\n\n"
        f"Llevo {duracion_minutos} minutos tratando de conectarme a la base de datos sin éxito.\n\n"
        f"Mientras tanto *seguí monitoreando y ejecutando acciones*, "
        f"pero no puedo guardar el historial.\n\n"
        f"Si esto persiste, reiniciá el agente con: `python main_local.py`"
    )


def formatear_respuesta_lenguaje_natural(pregunta: str, respuesta_claude: str) -> str:
    """
    Formatea la respuesta a una pregunta en lenguaje natural.

    Args:
        pregunta: Lo que preguntó el usuario
        respuesta_claude: La respuesta generada por Claude

    Returns:
        Mensaje formateado para Telegram
    """
    return f"💬 {respuesta_claude}"


def mensaje_onboarding_paso(paso: int, total: int, titulo: str, instruccion: str) -> str:
    """
    Formatea un paso del proceso de onboarding.

    Args:
        paso: Número del paso actual
        total: Total de pasos
        titulo: Título del paso
        instruccion: Instrucción detallada

    Returns:
        Mensaje formateado para el paso
    """
    progreso = "▓" * paso + "░" * (total - paso)
    return (
        f"🚀 *Configuración — Paso {paso}/{total}*\n"
        f"[{progreso}]\n\n"
        f"📌 *{titulo}*\n\n"
        f"{instruccion}"
    )
