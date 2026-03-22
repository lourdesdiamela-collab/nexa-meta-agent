"""
Generador de reportes diarios del agente NEXA.
Produce reportes formateados para Telegram con el resumen del día.
"""
from datetime import date, datetime
from zoneinfo import ZoneInfo

from config.settings import settings
from database.connection import obtener_sesion
from database.queries import obtener_acciones_hoy, obtener_snapshots_hoy, obtener_anuncios_pausados
from utils.logger import obtener_logger

logger = obtener_logger("report_generator")


class ReportGenerator:
    """
    Genera reportes de actividad formateados para enviar por Telegram.
    Los reportes incluyen gasto, estado de campañas, acciones del agente
    y alertas activas.
    """

    def generar_reporte_diario(
        self,
        metricas_cuenta: dict,
        anuncios: list[dict],
        analisis: dict,
    ) -> str:
        """
        Genera el reporte diario completo para enviar a las 8:00 AM.

        Args:
            metricas_cuenta: Métricas de la cuenta (gasto total, impresiones, etc.)
            anuncios: Lista de anuncios con sus métricas
            analisis: Resultado del análisis del DecisionEngine

        Returns:
            Texto del reporte formateado con Markdown de Telegram
        """
        tz = ZoneInfo(settings.timezone)
        hoy = datetime.now(tz)
        fecha_str = hoy.strftime("%d/%m/%Y")

        # Obtener acciones del día desde la base de datos
        with obtener_sesion() as db:
            acciones_hoy = obtener_acciones_hoy(db, solo_reales=not settings.dry_run)

        gasto = metricas_cuenta.get("spend_today", 0)
        impresiones = metricas_cuenta.get("impressions", 0)
        clics = metricas_cuenta.get("clicks", 0)
        conversiones = metricas_cuenta.get("conversions", 0)

        # Separar anuncios activos y pausados
        activos = [a for a in anuncios if a.get("status") == "ACTIVE"]
        pausados_meta = [a for a in anuncios if a.get("status") == "PAUSED"]

        # Acciones de pausa del agente hoy
        pausas_agente = [a for a in acciones_hoy if a.action_type == "PAUSE"]

        # Alertas activas
        alertas_hoy = analisis.get("alertas", [])

        modo_texto = " 🔵 *[MODO SIMULACIÓN]*" if settings.dry_run else ""

        reporte = f"""📊 *Reporte NEXA — {fecha_str}*{modo_texto}

💰 *Gasto total del día:* ${gasto:.2f} USD
👁 *Alcance total:* {impresiones:,} personas
🖱 *Clics totales:* {clics:,}
🎯 *Conversiones:* {conversiones}

---
📋 *Estado de campañas:*
"""

        # Anuncios activos
        if activos:
            for anuncio in activos:
                ctr_str = f"{anuncio.get('ctr', 0):.2f}%"
                reporte += (
                    f"\n✅ *{anuncio.get('ad_name', 'Sin nombre')}* — Activo\n"
                    f"   💰 Gasto: ${anuncio.get('spend', 0):.2f} | "
                    f"🖱 Clics: {anuncio.get('clicks', 0)} | "
                    f"📈 CTR: {ctr_str}\n"
                )
        else:
            reporte += "\n_No hay anuncios activos en este momento._\n"

        # Anuncios pausados por el agente hoy
        if pausas_agente:
            reporte += "\n"
            for pausa in pausas_agente:
                nombre = pausa.target_name or "Anuncio desconocido"
                razon = pausa.reason or "Sin razón registrada"
                reporte += f"❌ *{nombre}* — Pausado por el agente\n   📝 Razón: {razon}\n"

        # Anuncios pausados en Meta (no por el agente hoy)
        ids_pausados_agente = {p.target_id for p in pausas_agente}
        pausados_previos = [
            a for a in pausados_meta
            if a.get("ad_id") not in ids_pausados_agente
        ]
        if pausados_previos:
            for anuncio in pausados_previos:
                reporte += f"⏸ *{anuncio.get('ad_name', 'Sin nombre')}* — Pausado\n"

        # Acciones del agente hoy
        reporte += "\n---\n🤖 *Acciones que tomé hoy:*\n"
        if acciones_hoy:
            for accion in acciones_hoy:
                if accion.action_type == "PAUSE":
                    reporte += f"- ❌ Pausé *{accion.target_name}*: {accion.reason}\n"
                elif accion.action_type == "ALERT":
                    reporte += f"- ⚠️ Alerté sobre: {accion.reason[:80]}...\n"
        else:
            reporte += "_No tomé ninguna acción hoy — todo en orden. ✅_\n"

        # Alertas activas
        if alertas_hoy:
            reporte += "\n---\n⚠️ *Alertas activas:*\n"
            for alerta in alertas_hoy:
                reporte += f"- {alerta.get('mensaje', '')}\n"

        # Recomendación del día
        recomendacion = analisis.get("recomendacion", "")
        if recomendacion:
            reporte += f"\n---\n💡 *Mi recomendación de hoy:*\n{recomendacion}"

        return reporte

    def generar_resumen_estado(
        self,
        metricas_cuenta: dict,
        anuncios: list[dict],
    ) -> str:
        """
        Genera un resumen rápido del estado actual para el comando /estado.

        Args:
            metricas_cuenta: Métricas de la cuenta
            anuncios: Lista de anuncios con métricas

        Returns:
            Texto del resumen formateado
        """
        gasto = metricas_cuenta.get("spend_today", 0)
        limite = settings.max_daily_spend_usd
        porcentaje_gasto = (gasto / limite * 100) if limite > 0 else 0

        # Barra de progreso de gasto
        barra = self._generar_barra_progreso(porcentaje_gasto)

        activos = [a for a in anuncios if a.get("status") == "ACTIVE"]
        pausados = [a for a in anuncios if a.get("status") == "PAUSED"]

        tz = ZoneInfo(settings.timezone)
        hora_actual = datetime.now(tz).strftime("%H:%M")

        modo_texto = " 🔵 _[simulación]_" if settings.dry_run else ""

        resumen = (
            f"📊 *Estado actual — {hora_actual} hs*{modo_texto}\n\n"
            f"💰 *Gasto hoy:* ${gasto:.2f} / ${limite:.2f} USD\n"
            f"{barra} {porcentaje_gasto:.0f}%\n\n"
            f"📋 *Campañas:*\n"
            f"  ✅ Activas: {len(activos)}\n"
            f"  ⏸ Pausadas: {len(pausados)}\n"
            f"  📊 Total: {len(anuncios)}\n"
        )

        if activos:
            resumen += "\n📢 *Anuncios activos ahora:*\n"
            for anuncio in activos[:5]:  # Máximo 5 para no hacer el mensaje muy largo
                resumen += (
                    f"  • {anuncio.get('ad_name', 'Sin nombre')}\n"
                    f"    ${anuncio.get('spend', 0):.2f} gastado | "
                    f"CTR: {anuncio.get('ctr', 0):.2f}%\n"
                )
            if len(activos) > 5:
                resumen += f"  _...y {len(activos) - 5} más_\n"

        return resumen

    def generar_lista_pausados(self) -> str:
        """
        Genera la lista de anuncios pausados por el agente con fecha y razón.

        Returns:
            Texto formateado con el historial de pausas
        """
        with obtener_sesion() as db:
            pausados = obtener_anuncios_pausados(db, limit=20)

        if not pausados:
            return "✅ *No pausé ningún anuncio aún.*\n\nTodo está dentro de los parámetros normales."

        tz = ZoneInfo(settings.timezone)
        texto = f"🚫 *Anuncios pausados por el agente* ({len(pausados)} total)\n\n"

        for pausa in pausados:
            fecha_local = pausa.executed_at
            if fecha_local:
                try:
                    fecha_str = fecha_local.strftime("%d/%m %H:%M")
                except Exception:
                    fecha_str = str(fecha_local)
            else:
                fecha_str = "?"

            modo = " 🔵[simulación]" if pausa.dry_run else ""
            texto += (
                f"❌ *{pausa.target_name or 'Anuncio desconocido'}*{modo}\n"
                f"   📅 {fecha_str} hs\n"
                f"   💬 {pausa.reason}\n\n"
            )

        return texto

    def _generar_barra_progreso(self, porcentaje: float, longitud: int = 10) -> str:
        """
        Genera una barra de progreso visual con emojis.

        Args:
            porcentaje: Valor de 0 a 100
            longitud: Cantidad de bloques en la barra

        Returns:
            String con la barra (ej: "▓▓▓▓▓░░░░░")
        """
        porcentaje = max(0, min(100, porcentaje))
        llenos = int(porcentaje / 100 * longitud)
        vacios = longitud - llenos

        # Usar colores según el nivel de gasto
        if porcentaje >= 80:
            emoji_lleno = "🔴"
        elif porcentaje >= 60:
            emoji_lleno = "🟡"
        else:
            emoji_lleno = "🟢"

        return f"[{'▓' * llenos}{'░' * vacios}]"
