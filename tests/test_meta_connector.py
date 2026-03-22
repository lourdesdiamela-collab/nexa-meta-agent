"""
Tests del MetaConnector con datos mockeados.
No requiere credenciales reales de Meta.
"""
import pytest
from unittest.mock import MagicMock, patch
from datetime import datetime, timezone, timedelta


# ──────────────────────────────────────────────
# Helpers y fixtures
# ──────────────────────────────────────────────

def crear_conector_sin_meta():
    """Crea un MetaConnector con FACEBOOK_SDK_DISPONIBLE = False para tests."""
    import agents.meta_connector as mod
    original = mod.FACEBOOK_SDK_DISPONIBLE
    mod.FACEBOOK_SDK_DISPONIBLE = False

    from agents.meta_connector import MetaConnector
    conector = MetaConnector(
        app_id="test_app_id",
        app_secret="test_secret",
        access_token="EAAtest",
        ad_account_id="act_123456",
    )
    conector._inicializado = False

    mod.FACEBOOK_SDK_DISPONIBLE = original
    return conector


# ──────────────────────────────────────────────
# Tests de inicialización
# ──────────────────────────────────────────────

class TestMetaConnectorInicializacion:

    def test_inicializacion_sin_sdk_devuelve_false(self):
        """Si no está el SDK de Meta instalado, inicializar devuelve False."""
        import agents.meta_connector as mod
        original = mod.FACEBOOK_SDK_DISPONIBLE
        mod.FACEBOOK_SDK_DISPONIBLE = False

        from agents.meta_connector import MetaConnector
        conector = MetaConnector(
            app_id="test", app_secret="test",
            access_token="EAAtest", ad_account_id="act_123",
        )
        resultado = conector.inicializar()

        mod.FACEBOOK_SDK_DISPONIBLE = original
        assert resultado is False

    def test_conector_sin_credenciales_devuelve_false(self, monkeypatch):
        """Si las credenciales no están configuradas, inicializar devuelve False."""
        monkeypatch.setattr("config.settings.settings.meta_app_id", None)
        monkeypatch.setattr("config.settings.settings.meta_app_secret", None)

        from agents.meta_connector import MetaConnector
        conector = MetaConnector()
        # Sin credenciales, tiene_credenciales_meta es False → devuelve False
        resultado = conector.inicializar()
        assert resultado is False

    def test_formato_cuenta_con_prefijo_act(self):
        """El account_id debe tener el prefijo act_ para ser válido."""
        from config.settings import Settings
        import pytest
        with pytest.raises(Exception):
            # Sin el prefijo act_ debe fallar la validación
            Settings(
                anthropic_api_key="test",
                telegram_bot_token="test",
                telegram_chat_id="123",
                meta_ad_account_id="123456",  # Sin act_ → debe fallar
            )


# ──────────────────────────────────────────────
# Tests de métricas de cuenta
# ──────────────────────────────────────────────

class TestMetricasCuenta:

    def test_metricas_cuenta_sin_inicializar(self):
        """Sin conexión activa, devuelve métricas vacías."""
        conector = crear_conector_sin_meta()
        resultado = conector.obtener_metricas_cuenta()

        assert resultado["spend_today"] == 0.0
        assert resultado["impressions"] == 0
        assert resultado["clicks"] == 0
        assert resultado["conversions"] == 0

    def test_anuncios_activos_sin_inicializar(self):
        """Sin conexión activa, devuelve lista vacía."""
        conector = crear_conector_sin_meta()
        resultado = conector.obtener_anuncios_activos()

        assert isinstance(resultado, list)
        assert len(resultado) == 0


# ──────────────────────────────────────────────
# Tests de funciones internas
# ──────────────────────────────────────────────

class TestFuncionesInternas:

    def test_extraer_conversiones_vacio(self):
        """Con lista vacía de acciones devuelve 0."""
        from agents.meta_connector import MetaConnector
        conector = MetaConnector()
        resultado = conector._extraer_conversiones([])
        assert resultado == 0

    def test_extraer_conversiones_con_lead(self):
        """Cuenta leads como conversiones."""
        from agents.meta_connector import MetaConnector
        conector = MetaConnector()
        acciones = [
            {"action_type": "lead", "value": "3"},
            {"action_type": "like", "value": "100"},  # No cuenta
        ]
        resultado = conector._extraer_conversiones(acciones)
        assert resultado == 3

    def test_extraer_conversiones_multiples_tipos(self):
        """Suma leads + purchases + conversaciones."""
        from agents.meta_connector import MetaConnector
        conector = MetaConnector()
        acciones = [
            {"action_type": "lead", "value": "2"},
            {"action_type": "purchase", "value": "1"},
            {"action_type": "messaging_conversation_started_7d", "value": "5"},
            {"action_type": "like", "value": "200"},  # No cuenta
        ]
        resultado = conector._extraer_conversiones(acciones)
        assert resultado == 8  # 2 + 1 + 5

    def test_calcular_antiguedad_anuncio_nuevo(self):
        """Anuncio creado hace 2 horas tiene ~2 horas de antigüedad."""
        from agents.meta_connector import MetaConnector
        conector = MetaConnector()

        hace_2_horas = datetime.now(timezone.utc) - timedelta(hours=2)
        created_time_str = hace_2_horas.isoformat()

        resultado = conector._calcular_antiguedad_horas(created_time_str)
        assert 1.8 <= resultado <= 2.2  # Margen de tolerancia

    def test_calcular_antiguedad_string_vacio(self):
        """Con string vacío devuelve 0."""
        from agents.meta_connector import MetaConnector
        conector = MetaConnector()
        resultado = conector._calcular_antiguedad_horas("")
        assert resultado == 0.0

    def test_calcular_antiguedad_string_invalido(self):
        """Con string inválido devuelve 0 sin crashear."""
        from agents.meta_connector import MetaConnector
        conector = MetaConnector()
        resultado = conector._calcular_antiguedad_horas("esto_no_es_una_fecha")
        assert resultado == 0.0

    def test_pausar_anuncio_sin_inicializar(self):
        """Sin conexión activa, pausar devuelve False."""
        conector = crear_conector_sin_meta()
        resultado = conector.pausar_anuncio("ad_123")
        assert resultado is False


# ──────────────────────────────────────────────
# Tests de manejo de errores
# ──────────────────────────────────────────────

class TestManejoErrores:

    def test_clasificar_error_token_expirado(self):
        """Los errores de token expirado se clasifican correctamente."""
        from agents.meta_connector import MetaConnector, TokenExpiradoError
        conector = MetaConnector()

        mock_error = MagicMock()
        mock_error.api_error_code.return_value = 190  # Código de token expirado
        mock_error.api_error_message.return_value = "Invalid OAuth access token"

        with pytest.raises(TokenExpiradoError):
            conector._manejar_error_meta(mock_error)

    def test_clasificar_error_rate_limit(self):
        """Los errores de rate limit se clasifican correctamente."""
        from agents.meta_connector import MetaConnector, RateLimitError
        conector = MetaConnector()

        mock_error = MagicMock()
        mock_error.api_error_code.return_value = 4  # Código de rate limit
        mock_error.api_error_message.return_value = "Application request limit reached"
        mock_error.http_headers = {"Retry-After": "1"}

        with pytest.raises(RateLimitError):
            conector._manejar_error_meta(mock_error)

    def test_clasificar_error_generico(self):
        """Los errores genéricos se clasifican como MetaConectorError."""
        from agents.meta_connector import MetaConnector, MetaConectorError
        conector = MetaConnector()

        mock_error = MagicMock()
        mock_error.api_error_code.return_value = 100  # Error genérico
        mock_error.api_error_message.return_value = "Invalid parameter"

        with pytest.raises(MetaConectorError):
            conector._manejar_error_meta(mock_error)
