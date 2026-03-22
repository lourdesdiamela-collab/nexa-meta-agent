"""
Tests del ActionExecutor.
Verifica que las acciones se registran correctamente en BD
y que los límites absolutos no pueden violarse.
"""
import pytest
from unittest.mock import MagicMock, patch


# ──────────────────────────────────────────────
# Fixtures
# ──────────────────────────────────────────────

@pytest.fixture
def meta_mock():
    """Mock del MetaConnector."""
    mock = MagicMock()
    mock.pausar_anuncio.return_value = True
    return mock


@pytest.fixture
def bot_mock():
    """Mock del NexaBot."""
    mock = MagicMock()
    mock.enviar_mensaje_sync.return_value = True
    return mock


@pytest.fixture
def executor_dry_run(meta_mock, bot_mock):
    """ActionExecutor en modo DRY_RUN=True (simulación)."""
    from agents.action_executor import ActionExecutor
    return ActionExecutor(meta_connector=meta_mock, telegram_bot=bot_mock, dry_run=True)


@pytest.fixture
def executor_real(meta_mock, bot_mock):
    """ActionExecutor en modo real (DRY_RUN=False)."""
    from agents.action_executor import ActionExecutor
    return ActionExecutor(meta_connector=meta_mock, telegram_bot=bot_mock, dry_run=False)


@pytest.fixture
def accion_pausa_valida():
    """Acción de pausa válida con todos los campos."""
    return {
        "tipo": "PAUSE",
        "ad_id": "ad_123",
        "ad_name": "Anuncio de prueba",
        "razon_simple": "Gastó $3.50 con CTR muy bajo",
        "razon_tecnica": "spend=$3.50, CTR=0.3%",
    }


@pytest.fixture
def resultado_analisis_con_pausa(accion_pausa_valida):
    """Resultado de análisis con una acción de pausa."""
    return {
        "acciones": [accion_pausa_valida],
        "alertas": [],
        "resumen": "Un anuncio pausado.",
        "recomendacion": "Revisá las creatividades.",
    }


@pytest.fixture
def resultado_analisis_sin_acciones():
    """Resultado de análisis sin acciones."""
    return {
        "acciones": [],
        "alertas": [],
        "resumen": "Todo bien.",
        "recomendacion": "Continuar.",
    }


# ──────────────────────────────────────────────
# Tests de verificación de límites
# ──────────────────────────────────────────────

class TestVerificacionLimites:

    def test_pausa_es_accion_permitida(self, executor_dry_run):
        """PAUSE es la única acción permitida."""
        accion = {"tipo": "PAUSE", "ad_id": "ad_1", "ad_name": "Test", "razon_simple": "Test", "razon_tecnica": ""}
        assert executor_dry_run._verificar_limite_no_violado(accion) is True

    def test_alerta_es_accion_permitida(self, executor_dry_run):
        """ALERT también es una acción permitida."""
        accion = {"tipo": "ALERT", "ad_id": "ad_1", "ad_name": "Test", "razon_simple": "Test", "razon_tecnica": ""}
        assert executor_dry_run._verificar_limite_no_violado(accion) is True

    def test_activate_no_es_accion_permitida(self, executor_dry_run):
        """ACTIVATE no está permitida nunca."""
        accion = {"tipo": "ACTIVATE", "ad_id": "ad_1", "ad_name": "Test"}
        assert executor_dry_run._verificar_limite_no_violado(accion) is False

    def test_create_no_es_accion_permitida(self, executor_dry_run):
        """CREATE no está permitida nunca."""
        accion = {"tipo": "CREATE", "ad_id": "ad_1", "ad_name": "Test"}
        assert executor_dry_run._verificar_limite_no_violado(accion) is False

    def test_modify_no_es_accion_permitida(self, executor_dry_run):
        """MODIFY no está permitida nunca."""
        accion = {"tipo": "MODIFY", "ad_id": "ad_1", "ad_name": "Test"}
        assert executor_dry_run._verificar_limite_no_violado(accion) is False

    def test_delete_no_es_accion_permitida(self, executor_dry_run):
        """DELETE no está permitida nunca."""
        accion = {"tipo": "DELETE", "ad_id": "ad_1", "ad_name": "Test"}
        assert executor_dry_run._verificar_limite_no_violado(accion) is False


# ──────────────────────────────────────────────
# Tests de modo DRY_RUN
# ──────────────────────────────────────────────

class TestModoDryRun:

    def test_dry_run_no_llama_a_meta(self, executor_dry_run, meta_mock, resultado_analisis_con_pausa):
        """En modo DRY_RUN, no se llama a Meta API."""
        with patch("agents.action_executor.obtener_sesion"):
            executor_dry_run.ejecutar_decisiones(resultado_analisis_con_pausa)
        meta_mock.pausar_anuncio.assert_not_called()

    def test_modo_real_si_llama_a_meta(self, executor_real, meta_mock, resultado_analisis_con_pausa):
        """En modo real, se llama a Meta API para pausar."""
        with patch("agents.action_executor.obtener_sesion"):
            executor_real.ejecutar_decisiones(resultado_analisis_con_pausa)
        meta_mock.pausar_anuncio.assert_called_once_with("ad_123")

    def test_dry_run_devuelve_resumen_correcto(
        self, executor_dry_run, resultado_analisis_con_pausa
    ):
        """El resumen de ejecución indica dry_run=True."""
        with patch("agents.action_executor.obtener_sesion"):
            resumen = executor_dry_run.ejecutar_decisiones(resultado_analisis_con_pausa)
        assert resumen["dry_run"] is True

    def test_modo_real_devuelve_dry_run_false(
        self, executor_real, resultado_analisis_con_pausa
    ):
        """El resumen de ejecución indica dry_run=False en modo real."""
        with patch("agents.action_executor.obtener_sesion"):
            resumen = executor_real.ejecutar_decisiones(resultado_analisis_con_pausa)
        assert resumen["dry_run"] is False


# ──────────────────────────────────────────────
# Tests de ejecución de acciones
# ──────────────────────────────────────────────

class TestEjecucionAcciones:

    def test_pausa_sin_ad_id_no_se_ejecuta(self, executor_dry_run, meta_mock):
        """Una pausa sin ad_id no se ejecuta."""
        accion_sin_id = {
            "tipo": "PAUSE",
            "ad_id": "",  # Sin ID
            "ad_name": "Test",
            "razon_simple": "Test",
            "razon_tecnica": "",
        }
        with patch("agents.action_executor.obtener_sesion"):
            resultado = executor_dry_run._ejecutar_pausa(accion_sin_id)
        assert resultado is False

    def test_conteo_pausas_exitosas(self, executor_dry_run, meta_mock):
        """El resumen cuenta correctamente las pausas exitosas."""
        resultado_multi = {
            "acciones": [
                {"tipo": "PAUSE", "ad_id": "ad_1", "ad_name": "Ad 1", "razon_simple": "Test", "razon_tecnica": ""},
                {"tipo": "PAUSE", "ad_id": "ad_2", "ad_name": "Ad 2", "razon_simple": "Test", "razon_tecnica": ""},
            ],
            "alertas": [],
            "resumen": "",
            "recomendacion": "",
        }
        with patch("agents.action_executor.obtener_sesion"):
            resumen = executor_dry_run.ejecutar_decisiones(resultado_multi)
        assert resumen["pausas_ejecutadas"] == 2

    def test_conteo_alertas_enviadas(self, executor_dry_run):
        """El resumen cuenta correctamente las alertas."""
        resultado_con_alertas = {
            "acciones": [],
            "alertas": [
                {"tipo": "WARNING", "mensaje": "Alerta 1", "afecta_a": "cuenta"},
                {"tipo": "INFO", "mensaje": "Alerta 2", "afecta_a": "ad_1"},
            ],
            "resumen": "",
            "recomendacion": "",
        }
        with patch("agents.action_executor.obtener_sesion"):
            resumen = executor_dry_run.ejecutar_decisiones(resultado_con_alertas)
        assert resumen["alertas_enviadas"] == 2

    def test_sin_acciones_devuelve_ceros(self, executor_dry_run, resultado_analisis_sin_acciones):
        """Sin acciones, los contadores son 0."""
        with patch("agents.action_executor.obtener_sesion"):
            resumen = executor_dry_run.ejecutar_decisiones(resultado_analisis_sin_acciones)
        assert resumen["pausas_ejecutadas"] == 0
        assert resumen["alertas_enviadas"] == 0


# ──────────────────────────────────────────────
# Tests del formateo de mensajes
# ──────────────────────────────────────────────

class TestFormateoMensajes:

    def test_mensaje_pausa_incluye_nombre_anuncio(self, executor_dry_run):
        """El mensaje de notificación incluye el nombre del anuncio."""
        mensaje = executor_dry_run._formatear_mensaje_pausa(
            ad_name="Campaña Verano",
            razon_simple="Gastó mucho sin resultados",
            razon_tecnica="spend=$5, conversions=0",
            dry_run=False,
        )
        assert "Campaña Verano" in mensaje

    def test_mensaje_pausa_dry_run_incluye_simulacion(self, executor_dry_run):
        """El mensaje de DRY_RUN incluye indicador de simulación."""
        mensaje = executor_dry_run._formatear_mensaje_pausa(
            ad_name="Test",
            razon_simple="Test",
            razon_tecnica="",
            dry_run=True,
        )
        assert "SIMULACIÓN" in mensaje or "DRY" in mensaje or "simulación" in mensaje.lower()

    def test_mensaje_pausa_real_no_incluye_simulacion(self, executor_dry_run):
        """El mensaje real no incluye indicador de simulación."""
        mensaje = executor_dry_run._formatear_mensaje_pausa(
            ad_name="Test",
            razon_simple="Test",
            razon_tecnica="",
            dry_run=False,
        )
        assert "SIMULACIÓN" not in mensaje
