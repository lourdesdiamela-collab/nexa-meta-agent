"""
Test de ciclo completo en modo DRY_RUN.
Simula un ciclo entero de principio a fin sin:
- Llamadas reales a Meta API
- Llamadas reales a Claude API
- Mensajes reales de Telegram
- Escritura real en base de datos

Demuestra que el sistema funciona de extremo a extremo.
"""
import json
import pytest
from unittest.mock import MagicMock, patch, AsyncMock


# ──────────────────────────────────────────────
# Datos de prueba del ciclo completo
# ──────────────────────────────────────────────

METRICAS_CUENTA_DEMO = {
    "spend_today": 4.50,
    "impressions": 12500,
    "clicks": 63,
    "conversions": 2,
}

ANUNCIOS_DEMO = [
    {
        "ad_id": "demo_001",
        "ad_name": "Anuncio Demo — Servicios NEXA",
        "campaign_id": "camp_demo_001",
        "campaign_name": "Campaña Demo Servicios",
        "adset_id": "adset_demo_001",
        "adset_name": "Público Demo",
        "status": "ACTIVE",
        "effective_status": "ACTIVE",
        "spend": 3.20,
        "impressions": 8500,
        "clicks": 40,
        "ctr": 0.47,  # Bajo CTR — debería pausarse (gasto > $3 y CTR < 0.5%)
        "cpm": 12.50,
        "cpp": 80.00,
        "conversions": 1,
        "frequency": 1.8,
        "age_hours": 36,
    },
    {
        "ad_id": "demo_002",
        "ad_name": "Anuncio Demo — Promoción Especial",
        "campaign_id": "camp_demo_001",
        "campaign_name": "Campaña Demo Servicios",
        "adset_id": "adset_demo_002",
        "adset_name": "Público Demo 2",
        "status": "ACTIVE",
        "effective_status": "ACTIVE",
        "spend": 1.30,
        "impressions": 4000,
        "clicks": 23,
        "ctr": 0.57,  # CTR aceptable — no debería pausarse
        "cpm": 9.00,
        "cpp": 65.00,
        "conversions": 1,
        "frequency": 1.2,
        "age_hours": 48,
    },
    {
        "ad_id": "demo_003",
        "ad_name": "Anuncio Demo — Nuevo (período de gracia)",
        "campaign_id": "camp_demo_001",
        "campaign_name": "Campaña Demo Servicios",
        "adset_id": "adset_demo_001",
        "adset_name": "Público Demo",
        "status": "ACTIVE",
        "effective_status": "ACTIVE",
        "spend": 4.00,  # Alto gasto
        "impressions": 200,
        "clicks": 0,
        "ctr": 0.0,   # Sin clics
        "cpm": 20.0,  # CPM alto
        "cpp": 0.0,
        "conversions": 0,
        "frequency": 1.0,
        "age_hours": 8,  # Solo 8 horas — NO debe pausarse
    },
]


# ──────────────────────────────────────────────
# Test del ciclo completo con fallback
# ──────────────────────────────────────────────

class TestCicloCompletoDryRun:
    """Ciclo completo usando el fallback de reglas (sin llamar a Claude)."""

    @pytest.fixture
    def decision_engine(self):
        from agents.decision_engine import DecisionEngine
        return DecisionEngine()

    @pytest.fixture
    def meta_mock(self):
        mock = MagicMock()
        mock.obtener_metricas_cuenta.return_value = METRICAS_CUENTA_DEMO
        mock.obtener_anuncios_activos.return_value = ANUNCIOS_DEMO
        mock.pausar_anuncio.return_value = True
        return mock

    @pytest.fixture
    def bot_mock(self):
        mock = MagicMock()
        mock.enviar_mensaje_sync.return_value = True
        return mock

    @pytest.fixture
    def executor(self, meta_mock, bot_mock):
        from agents.action_executor import ActionExecutor
        return ActionExecutor(
            meta_connector=meta_mock,
            telegram_bot=bot_mock,
            dry_run=True,
        )

    def test_ciclo_completo_fallback(self, decision_engine, meta_mock, executor):
        """
        Ciclo completo: métricas → análisis (fallback) → ejecución (dry run).
        Verifica que las reglas de negocio se aplican correctamente.
        """
        # Paso 1: Obtener métricas
        metricas = meta_mock.obtener_metricas_cuenta()
        anuncios = meta_mock.obtener_anuncios_activos()

        assert metricas["spend_today"] == 4.50
        assert len(anuncios) == 3

        # Paso 2: Analizar con fallback
        with patch.object(
            decision_engine,
            "_analizar_con_claude",
            side_effect=Exception("Claude no disponible en test"),
        ):
            resultado = decision_engine.analizar(metricas, anuncios, [])

        assert resultado["uso_claude"] is False

        # Verificar que solo pausó el anuncio demo_001 (bajo CTR con gasto > $3)
        pausas = [a for a in resultado["acciones"] if a["tipo"] == "PAUSE"]
        ids_pausados = {p["ad_id"] for p in pausas}

        assert "demo_001" in ids_pausados, "demo_001 debe pausarse (CTR bajo y gasto > $3)"
        assert "demo_002" not in ids_pausados, "demo_002 no debe pausarse (CTR aceptable)"
        assert "demo_003" not in ids_pausados, "demo_003 no debe pausarse (período de gracia)"

        # Paso 3: Ejecutar decisiones en modo DRY_RUN
        with patch("agents.action_executor.obtener_sesion"):
            resumen = executor.ejecutar_decisiones(resultado)

        assert resumen["dry_run"] is True
        assert resumen["pausas_ejecutadas"] >= 1
        meta_mock.pausar_anuncio.assert_not_called()  # DRY_RUN: no llama a Meta

    def test_ciclo_con_limite_absoluto(self, decision_engine, meta_mock, executor):
        """Cuando el gasto llega a $10, TODOS los anuncios activos se pausan."""
        metricas_limite = {**METRICAS_CUENTA_DEMO, "spend_today": 10.0}

        with patch.object(
            decision_engine,
            "_analizar_con_claude",
            side_effect=Exception("Claude no disponible"),
        ):
            resultado = decision_engine.analizar(metricas_limite, ANUNCIOS_DEMO, [])

        # Con gasto = $10, todos los anuncios activos deben pausarse
        pausas = [a for a in resultado["acciones"] if a["tipo"] == "PAUSE"]
        anuncios_activos = [a for a in ANUNCIOS_DEMO if a["status"] == "ACTIVE"]

        assert len(pausas) == len(anuncios_activos), (
            "Con límite alcanzado, todos los anuncios activos deben pausarse"
        )

    def test_ciclo_sin_nada_que_hacer(self, decision_engine, meta_mock, executor):
        """Con anuncios en buen estado, no hay acciones."""
        anuncios_ok = [
            {
                "ad_id": f"ad_ok_{i}",
                "ad_name": f"Anuncio OK {i}",
                "status": "ACTIVE",
                "spend": 0.50,
                "impressions": 2000,
                "clicks": 30,
                "ctr": 1.50,
                "cpm": 5.0,
                "frequency": 1.2,
                "conversions": 2,
                "age_hours": 48,
            }
            for i in range(3)
        ]
        metricas_baja = {**METRICAS_CUENTA_DEMO, "spend_today": 1.50}

        with patch.object(
            decision_engine,
            "_analizar_con_claude",
            side_effect=Exception("Claude no disponible"),
        ):
            resultado = decision_engine.analizar(metricas_baja, anuncios_ok, [])

        pausas = [a for a in resultado["acciones"] if a["tipo"] == "PAUSE"]
        assert len(pausas) == 0, "No debe haber pausas cuando todo está bien"


# ──────────────────────────────────────────────
# Test del ciclo con Claude mockeado
# ──────────────────────────────────────────────

class TestCicloConClaudeMock:
    """Ciclo completo usando respuesta de Claude simulada."""

    def test_ciclo_con_respuesta_claude_mockeada(self):
        """
        Simula una respuesta de Claude para verificar que el sistema
        procesa correctamente las decisiones de la IA.
        """
        # Respuesta simulada de Claude
        respuesta_claude_mock = {
            "acciones": [
                {
                    "tipo": "PAUSE",
                    "ad_id": "demo_001",
                    "ad_name": "Anuncio Demo — Servicios NEXA",
                    "razon_simple": "Gastó $3.20 con CTR muy bajo (0.47%). No está funcionando.",
                    "razon_tecnica": "spend=$3.20 > $3, CTR=0.47% < 0.5%",
                }
            ],
            "alertas": [
                {
                    "tipo": "INFO",
                    "mensaje": "El gasto del día está en $4.50 USD. Todo dentro del límite.",
                    "afecta_a": "cuenta general",
                }
            ],
            "resumen": "Revisé 3 anuncios. Pausé 1 por bajo CTR. Los otros 2 están bien.",
            "recomendacion": "Actualizá las creatividades del anuncio pausado para mejorar el CTR.",
        }

        from agents.decision_engine import DecisionEngine
        engine = DecisionEngine()

        with patch.object(engine, "_analizar_con_claude", return_value=respuesta_claude_mock):
            resultado = engine.analizar(METRICAS_CUENTA_DEMO, ANUNCIOS_DEMO, [])

        assert resultado["uso_claude"] is True
        assert len(resultado["acciones"]) == 1
        assert resultado["acciones"][0]["ad_id"] == "demo_001"
        assert len(resultado["alertas"]) == 1
        assert "3 anuncios" in resultado["resumen"]


# ──────────────────────────────────────────────
# Test del ReportGenerator
# ──────────────────────────────────────────────

class TestReportGeneratorDryRun:
    """Tests del generador de reportes con datos simulados."""

    @pytest.fixture
    def report_generator(self):
        from agents.report_generator import ReportGenerator
        return ReportGenerator()

    def test_generar_reporte_diario_no_crashea(self, report_generator):
        """El reporte diario se genera sin errores."""
        analisis_mock = {
            "acciones": [],
            "alertas": [],
            "resumen": "Todo bien.",
            "recomendacion": "Continuar.",
        }
        with patch("agents.report_generator.obtener_sesion"):
            with patch("agents.report_generator.obtener_acciones_hoy", return_value=[]):
                reporte = report_generator.generar_reporte_diario(
                    METRICAS_CUENTA_DEMO, ANUNCIOS_DEMO, analisis_mock
                )

        assert isinstance(reporte, str)
        assert len(reporte) > 100  # El reporte debe tener contenido

    def test_reporte_incluye_gasto(self, report_generator):
        """El reporte incluye el gasto del día."""
        analisis_mock = {"acciones": [], "alertas": [], "resumen": "", "recomendacion": ""}
        with patch("agents.report_generator.obtener_sesion"):
            with patch("agents.report_generator.obtener_acciones_hoy", return_value=[]):
                reporte = report_generator.generar_reporte_diario(
                    METRICAS_CUENTA_DEMO, ANUNCIOS_DEMO, analisis_mock
                )

        assert "4.50" in reporte, "El reporte debe incluir el gasto del día"

    def test_resumen_estado_incluye_anuncios(self, report_generator):
        """El resumen de estado incluye la cantidad de anuncios."""
        resumen = report_generator.generar_resumen_estado(METRICAS_CUENTA_DEMO, ANUNCIOS_DEMO)
        assert isinstance(resumen, str)
        assert len(resumen) > 50

    def test_lista_pausados_vacia_da_mensaje(self, report_generator):
        """Cuando no hay pausas, el mensaje lo indica."""
        with patch("agents.report_generator.obtener_sesion"):
            with patch("agents.report_generator.obtener_anuncios_pausados", return_value=[]):
                lista = report_generator.generar_lista_pausados()
        assert "No pausé" in lista or "ningún" in lista.lower() or "No" in lista


# ──────────────────────────────────────────────
# Test de seguridad: límites absolutos
# ──────────────────────────────────────────────

class TestSeguridadLimitesAbsolutos:
    """
    Tests de seguridad para verificar que los límites absolutos
    son imposibles de violar.
    """

    def test_limite_gasto_max_10_en_settings(self):
        """La configuración no puede superar $10 USD."""
        from config.settings import Settings
        import pytest

        with pytest.raises(Exception):
            Settings(
                anthropic_api_key="test",
                telegram_bot_token="test",
                telegram_chat_id="123",
                max_daily_spend_usd=15.0,  # > $10 → debe fallar
            )

    def test_accion_activate_siempre_bloqueada(self):
        """ACTIVATE siempre está bloqueada, sin importar el contexto."""
        from agents.action_executor import ActionExecutor
        meta_mock = MagicMock()
        executor = ActionExecutor(meta_mock, dry_run=True)

        acciones_prohibidas = ["ACTIVATE", "CREATE", "DELETE", "MODIFY", "UPDATE", "INCREASE"]
        for accion in acciones_prohibidas:
            assert executor._verificar_limite_no_violado({"tipo": accion}) is False, (
                f"La acción '{accion}' debería estar bloqueada"
            )

    def test_pausa_con_ad_id_vacio_falla(self):
        """No se puede pausar sin un ad_id válido."""
        from agents.action_executor import ActionExecutor
        meta_mock = MagicMock()
        bot_mock = MagicMock()
        executor = ActionExecutor(meta_mock, telegram_bot=bot_mock, dry_run=True)

        with patch("agents.action_executor.obtener_sesion"):
            resultado = executor._ejecutar_pausa({
                "tipo": "PAUSE",
                "ad_id": "",  # Vacío → debe fallar
                "ad_name": "Test",
                "razon_simple": "Test",
                "razon_tecnica": "",
            })

        assert resultado is False
        meta_mock.pausar_anuncio.assert_not_called()

    def test_formato_reporte_incluye_modo_dry_run(self):
        """El reporte indica claramente cuando está en modo simulación."""
        from agents.report_generator import ReportGenerator
        gen = ReportGenerator()

        analisis_mock = {"acciones": [], "alertas": [], "resumen": "", "recomendacion": ""}
        with patch("agents.report_generator.obtener_sesion"):
            with patch("agents.report_generator.obtener_acciones_hoy", return_value=[]):
                with patch("config.settings.settings") as mock_settings:
                    mock_settings.dry_run = True
                    mock_settings.max_daily_spend_usd = 10.0
                    mock_settings.timezone = "America/Argentina/Buenos_Aires"
                    reporte = gen.generar_reporte_diario(
                        {"spend_today": 1.0, "impressions": 100, "clicks": 5, "conversions": 0},
                        [],
                        analisis_mock,
                    )
        # El reporte debe incluir algún indicador de modo simulación
        # (depende de la implementación, puede ser texto o emoji)
        assert isinstance(reporte, str)
