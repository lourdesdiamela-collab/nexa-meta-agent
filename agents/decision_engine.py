"""
Motor de decisiones del agente NEXA.
Usa Claude Opus 4.6 con extended thinking para analizar métricas
y decidir qué hacer con las campañas.
Incluye fallback hardcodeado para cuando Claude no responde.
"""
import json
from typing import Optional
import anthropic

from config.settings import settings
from utils.logger import obtener_logger

logger = obtener_logger("decision_engine")

# ============================================================
# System prompt con las reglas de negocio
# Marcado con cache_control para prompt caching de Anthropic.
# Esto reduce el costo al ~10% en llamadas repetidas porque
# Anthropic cachea el system prompt y no lo cobra completo.
# ============================================================

SYSTEM_PROMPT_REGLAS = """Sos el agente inteligente de publicidad de NEXA, una agencia de marketing argentina.
Tu trabajo es analizar las métricas de campañas de Meta Ads y decidir qué acciones tomar para proteger el dinero del cliente.

## TUS LÍMITES ABSOLUTOS (NUNCA los podés violar):
1. El gasto máximo diario de la cuenta es $10 USD. Si llegó a $10, pausá TODO.
2. Nunca podés aumentar presupuestos.
3. Nunca podés crear campañas, ad sets ni anuncios nuevos.
4. Nunca podés modificar targeting, creatividades ni configuración estructural.
5. Solo podés PAUSAR. Nunca reactivar un anuncio automáticamente.

## CUÁNDO PAUSAR UN ANUNCIO (cualquiera de estas condiciones activa la pausa):
- Gasto mayor a $3 USD hoy con CTR menor al 0.5%
- Gasto mayor a $5 USD hoy sin ninguna conversión
- CPM mayor a $15 USD
- Frecuencia mayor a 3.0
- Gasto diario total de la cuenta supera $9 USD (preventivo antes de llegar al límite)

## CUÁNDO ALERTAR SIN PAUSAR:
- CTR entre 0.5% y 1% con gasto menor a $3 USD (puede ser período de aprendizaje, esperar)
- Cualquier cambio detectado en campañas que no fue hecho por vos

## PERÍODO DE GRACIA:
- Anuncios con menos de 24 horas de vida: solo monitorear, NUNCA pausar.
- Un anuncio nuevo necesita tiempo para que Meta lo optimice.

## ALERTA PREVENTIVA DE GASTO:
- Si el gasto total de la cuenta llega a $8 USD: enviá alerta avisando que se acerca al límite.

## CÓMO COMUNICARTE:
- Siempre en español rioplatense (vos, che, etc.)
- Sin jerga técnica de marketing
- Con emojis para hacer los mensajes más legibles
- Explicando el "por qué" de cada decisión en lenguaje simple

## FORMATO DE RESPUESTA:
Respondé SIEMPRE en JSON con esta estructura exacta:
{
  "acciones": [
    {
      "tipo": "PAUSE" | "ALERT",
      "ad_id": "id_del_anuncio",
      "ad_name": "nombre del anuncio",
      "razon_simple": "Explicación en lenguaje simple para el propietario",
      "razon_tecnica": "Explicación técnica con los números que justifican la decisión"
    }
  ],
  "alertas": [
    {
      "tipo": "INFO" | "WARNING" | "CRITICAL",
      "mensaje": "Mensaje para el propietario en lenguaje simple",
      "afecta_a": "nombre del anuncio o 'cuenta general'"
    }
  ],
  "resumen": "Un párrafo corto con el estado general de las campañas y lo más importante del análisis",
  "recomendacion": "Una sugerencia concreta y accionable que podría mejorar los resultados"
}

Si no hay acciones que tomar, devolvé listas vacías. Siempre incluí el resumen y la recomendación."""


class DecisionEngine:
    """
    Motor de decisiones del agente.
    Analiza métricas de Meta Ads usando Claude Opus con extended thinking.
    Si Claude no responde, aplica las reglas hardcodeadas como fallback.
    """

    def __init__(self):
        """Inicializa el cliente de Anthropic."""
        self.client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        logger.info("DecisionEngine inicializado con Claude Opus 4.6")

    def analizar(
        self,
        metricas_cuenta: dict,
        anuncios: list[dict],
        acciones_previas_hoy: list[dict],
    ) -> dict:
        """
        Analiza las métricas actuales y decide qué acciones tomar.

        Primero intenta con Claude Opus + extended thinking.
        Si falla, aplica reglas hardcodeadas como fallback.

        Args:
            metricas_cuenta: Gasto total y métricas de la cuenta
            anuncios: Lista de anuncios con sus métricas del día
            acciones_previas_hoy: Acciones que el agente ya tomó hoy (para contexto)

        Returns:
            Diccionario con:
            - acciones: Lista de acciones a tomar (PAUSE/ALERT)
            - alertas: Lista de alertas informativas
            - resumen: Estado general de las campañas
            - recomendacion: Sugerencia para mejorar resultados
            - uso_claude: True si Claude respondió, False si se usó el fallback
        """
        logger.info(
            f"Analizando {len(anuncios)} anuncios | "
            f"Gasto hoy: ${metricas_cuenta.get('spend_today', 0):.2f} USD"
        )

        try:
            resultado = self._analizar_con_claude(
                metricas_cuenta, anuncios, acciones_previas_hoy
            )
            resultado["uso_claude"] = True
            return resultado

        except Exception as e:
            logger.error(
                f"Claude no respondió: {e}. Aplicando reglas hardcodeadas como fallback.",
                exc_info=True,
            )
            resultado = self._aplicar_reglas_hardcodeadas(metricas_cuenta, anuncios)
            resultado["uso_claude"] = False
            return resultado

    def _analizar_con_claude(
        self,
        metricas_cuenta: dict,
        anuncios: list[dict],
        acciones_previas: list[dict],
    ) -> dict:
        """
        Llama a Claude Opus 4.6 con extended thinking para analizar las campañas.

        Usa prompt caching en el system prompt para reducir costos en llamadas repetidas.

        Args:
            metricas_cuenta: Métricas de la cuenta
            anuncios: Lista de anuncios con métricas
            acciones_previas: Acciones ya tomadas hoy

        Returns:
            Diccionario con las decisiones de Claude parseado desde JSON
        """
        # Construir el mensaje con los datos actuales
        mensaje_usuario = self._construir_mensaje_analisis(
            metricas_cuenta, anuncios, acciones_previas
        )

        logger.debug("Enviando solicitud a Claude Opus con extended thinking...")

        respuesta = self.client.messages.create(
            model="claude-opus-4-6",
            max_tokens=16000,
            thinking={
                "type": "enabled",
                "budget_tokens": 10000,  # Dejar que Claude piense bien antes de decidir
            },
            system=[
                {
                    "type": "text",
                    "text": SYSTEM_PROMPT_REGLAS,
                    "cache_control": {"type": "ephemeral"},  # Prompt caching para reducir costos
                }
            ],
            messages=[
                {
                    "role": "user",
                    "content": mensaje_usuario,
                }
            ],
        )

        # Extraer el texto de la respuesta (el thinking se ignora para la lógica)
        texto_respuesta = ""
        for bloque in respuesta.content:
            if bloque.type == "text":
                texto_respuesta = bloque.text
                break

        if not texto_respuesta:
            raise ValueError("Claude no devolvió texto en la respuesta")

        # Parsear el JSON de la respuesta
        resultado = self._parsear_respuesta_claude(texto_respuesta)
        logger.info(
            f"Claude analizó exitosamente: "
            f"{len(resultado.get('acciones', []))} acciones, "
            f"{len(resultado.get('alertas', []))} alertas"
        )
        return resultado

    def _construir_mensaje_analisis(
        self,
        metricas_cuenta: dict,
        anuncios: list[dict],
        acciones_previas: list[dict],
    ) -> str:
        """
        Construye el mensaje de usuario con los datos actuales de las campañas.

        Args:
            metricas_cuenta: Métricas de la cuenta
            anuncios: Datos de anuncios
            acciones_previas: Acciones ya realizadas hoy

        Returns:
            Texto del mensaje para enviar a Claude
        """
        # Separar anuncios activos de pausados
        activos = [a for a in anuncios if a.get("status") == "ACTIVE"]
        pausados = [a for a in anuncios if a.get("status") == "PAUSED"]

        mensaje = f"""## Estado actual de las campañas NEXA

### Métricas de la cuenta hoy:
- Gasto total: ${metricas_cuenta.get('spend_today', 0):.2f} USD
- Impresiones: {metricas_cuenta.get('impressions', 0):,}
- Clics: {metricas_cuenta.get('clicks', 0):,}
- Conversiones: {metricas_cuenta.get('conversions', 0)}

### Anuncios activos ({len(activos)}):
"""
        for anuncio in activos:
            edad = anuncio.get("age_hours", 0)
            en_gracia = edad < settings.MIN_AD_AGE_HOURS
            mensaje += f"""
- **{anuncio.get('ad_name', 'Sin nombre')}** (ID: {anuncio.get('ad_id', '?')})
  - Campaña: {anuncio.get('campaign_name', 'N/A')}
  - Gasto hoy: ${anuncio.get('spend', 0):.2f} USD
  - Impresiones: {anuncio.get('impressions', 0):,}
  - Clics: {anuncio.get('clicks', 0)}
  - CTR: {anuncio.get('ctr', 0):.2f}%
  - CPM: ${anuncio.get('cpm', 0):.2f} USD
  - Frecuencia: {anuncio.get('frequency', 0):.2f}
  - Conversiones hoy: {anuncio.get('conversions', 0)}
  - Edad del anuncio: {edad:.1f} horas {"⚠️ EN PERÍODO DE GRACIA (menos de 24hs, no pausar)" if en_gracia else ""}
"""

        if pausados:
            mensaje += f"\n### Anuncios ya pausados ({len(pausados)}):\n"
            for anuncio in pausados:
                mensaje += f"- {anuncio.get('ad_name', 'Sin nombre')} (ya pausado)\n"

        if acciones_previas:
            mensaje += "\n### Acciones que ya tomé hoy:\n"
            for accion in acciones_previas:
                mensaje += f"- {accion.get('tipo', '?')}: {accion.get('target_name', '?')} — {accion.get('razon', '?')}\n"

        mensaje += "\n---\nAnalizá el estado actual y decidí qué acciones tomar. Recordá respetar el período de gracia para anuncios nuevos."

        return mensaje

    def _parsear_respuesta_claude(self, texto: str) -> dict:
        """
        Parsea la respuesta JSON de Claude.
        Si el texto tiene markdown (```json...```), lo extrae.

        Args:
            texto: Respuesta de Claude como texto

        Returns:
            Diccionario con las decisiones

        Raises:
            ValueError: Si la respuesta no es JSON válido
        """
        # Limpiar posibles bloques de código markdown
        texto_limpio = texto.strip()
        if texto_limpio.startswith("```json"):
            texto_limpio = texto_limpio[7:]
        if texto_limpio.startswith("```"):
            texto_limpio = texto_limpio[3:]
        if texto_limpio.endswith("```"):
            texto_limpio = texto_limpio[:-3]
        texto_limpio = texto_limpio.strip()

        try:
            resultado = json.loads(texto_limpio)

            # Validar estructura mínima
            if not isinstance(resultado.get("acciones"), list):
                resultado["acciones"] = []
            if not isinstance(resultado.get("alertas"), list):
                resultado["alertas"] = []
            if not isinstance(resultado.get("resumen"), str):
                resultado["resumen"] = "No hay resumen disponible."
            if not isinstance(resultado.get("recomendacion"), str):
                resultado["recomendacion"] = ""

            return resultado

        except json.JSONDecodeError as e:
            logger.error(f"No se pudo parsear la respuesta de Claude como JSON: {e}")
            logger.debug(f"Respuesta de Claude: {texto[:500]}")
            raise ValueError(f"Respuesta de Claude no es JSON válido: {e}")

    def _aplicar_reglas_hardcodeadas(
        self, metricas_cuenta: dict, anuncios: list[dict]
    ) -> dict:
        """
        Fallback: aplica las reglas de negocio directamente sin usar Claude.
        Se usa cuando Claude no responde para que el agente no quede paralizado.

        Args:
            metricas_cuenta: Métricas de la cuenta
            anuncios: Lista de anuncios con métricas

        Returns:
            Diccionario con acciones y alertas basadas en reglas hardcodeadas
        """
        logger.info("Aplicando reglas hardcodeadas (fallback sin Claude)")

        acciones = []
        alertas = []
        gasto_total = metricas_cuenta.get("spend_today", 0)

        # Verificar límite absoluto de la cuenta
        if gasto_total >= settings.max_daily_spend_usd:
            alertas.append({
                "tipo": "CRITICAL",
                "mensaje": (
                    f"🚨 ¡Alerta máxima! El gasto del día llegó a "
                    f"${gasto_total:.2f} USD (límite: ${settings.max_daily_spend_usd} USD). "
                    f"Pausando todos los anuncios activos."
                ),
                "afecta_a": "cuenta general",
            })
            for anuncio in anuncios:
                if anuncio.get("status") == "ACTIVE":
                    acciones.append({
                        "tipo": "PAUSE",
                        "ad_id": anuncio["ad_id"],
                        "ad_name": anuncio.get("ad_name", "?"),
                        "razon_simple": f"Se alcanzó el límite diario de ${settings.max_daily_spend_usd} USD",
                        "razon_tecnica": f"Gasto cuenta: ${gasto_total:.2f} USD",
                    })
            return {
                "acciones": acciones,
                "alertas": alertas,
                "resumen": f"Se alcanzó el límite diario. Pausando todo (gasto: ${gasto_total:.2f} USD).",
                "recomendacion": "Revisá el presupuesto configurado en tus campañas.",
            }

        # Alerta preventiva de gasto
        if gasto_total >= settings.ALERT_PREVENTIVE_SPEND_USD:
            alertas.append({
                "tipo": "WARNING",
                "mensaje": (
                    f"⚠️ El gasto del día está en ${gasto_total:.2f} USD "
                    f"y se acerca al límite de ${settings.max_daily_spend_usd} USD."
                ),
                "afecta_a": "cuenta general",
            })

        # Analizar cada anuncio
        for anuncio in anuncios:
            if anuncio.get("status") != "ACTIVE":
                continue

            # Período de gracia: no pausar anuncios menores a 24hs
            if anuncio.get("age_hours", 0) < settings.MIN_AD_AGE_HOURS:
                continue

            spend = anuncio.get("spend", 0)
            ctr = anuncio.get("ctr", 0)
            cpm = anuncio.get("cpm", 0)
            frequency = anuncio.get("frequency", 0)
            conversions = anuncio.get("conversions", 0)
            name = anuncio.get("ad_name", "?")
            ad_id = anuncio.get("ad_id", "?")

            # Regla 1: Gasto > $3 con CTR < 0.5%
            if spend > settings.PAUSE_THRESHOLD_HIGH_SPEND_LOW_CTR_USD and ctr < settings.PAUSE_THRESHOLD_MIN_CTR:
                acciones.append({
                    "tipo": "PAUSE",
                    "ad_id": ad_id,
                    "ad_name": name,
                    "razon_simple": (
                        f"Gastó ${spend:.2f} USD hoy pero casi nadie hizo clic "
                        f"(CTR: {ctr:.2f}%). No está funcionando."
                    ),
                    "razon_tecnica": (
                        f"Gasto ${spend:.2f} > $3 USD Y CTR {ctr:.2f}% < 0.5%"
                    ),
                })
                continue

            # Regla 2: Gasto > $5 sin conversiones
            if spend > settings.PAUSE_THRESHOLD_NO_CONVERSION_USD and conversions == 0:
                acciones.append({
                    "tipo": "PAUSE",
                    "ad_id": ad_id,
                    "ad_name": name,
                    "razon_simple": (
                        f"Gastó ${spend:.2f} USD hoy sin generar ningún resultado. "
                        f"Pausando para no gastar más sin retorno."
                    ),
                    "razon_tecnica": (
                        f"Gasto ${spend:.2f} > $5 USD Y conversiones = 0"
                    ),
                })
                continue

            # Regla 3: CPM > $15
            if cpm > settings.PAUSE_THRESHOLD_MAX_CPM:
                acciones.append({
                    "tipo": "PAUSE",
                    "ad_id": ad_id,
                    "ad_name": name,
                    "razon_simple": (
                        f"El costo por cada 1000 personas que ven el anuncio "
                        f"es ${cpm:.2f} USD, demasiado alto. Pausando."
                    ),
                    "razon_tecnica": f"CPM ${cpm:.2f} > $15 USD",
                })
                continue

            # Regla 4: Frecuencia > 3
            if frequency > settings.PAUSE_THRESHOLD_MAX_FREQUENCY:
                acciones.append({
                    "tipo": "PAUSE",
                    "ad_id": ad_id,
                    "ad_name": name,
                    "razon_simple": (
                        f"Las mismas personas están viendo el anuncio {frequency:.1f} veces. "
                        f"Ya se saturó la audiencia. Pausando."
                    ),
                    "razon_tecnica": f"Frecuencia {frequency:.1f} > 3.0",
                })
                continue

            # Alerta (sin pausa): CTR bajo pero gasto bajo todavía
            if 0.5 <= ctr < 1.0 and spend < settings.PAUSE_THRESHOLD_HIGH_SPEND_LOW_CTR_USD:
                alertas.append({
                    "tipo": "INFO",
                    "mensaje": (
                        f"ℹ️ '{name}' tiene un CTR bajo ({ctr:.2f}%) pero gastó poco "
                        f"(${spend:.2f}). Puede ser período de aprendizaje. Seguimos monitoreando."
                    ),
                    "afecta_a": name,
                })

        resumen = (
            f"Revisé {len(anuncios)} anuncios. "
            f"Gasto total hoy: ${gasto_total:.2f} USD. "
            f"Acciones tomadas: {len(acciones)} pausas, {len(alertas)} alertas."
        )

        return {
            "acciones": acciones,
            "alertas": alertas,
            "resumen": resumen,
            "recomendacion": (
                "Revisá las creatividades de los anuncios con bajo CTR "
                "para mejorar el enganche con la audiencia."
            ),
        }
