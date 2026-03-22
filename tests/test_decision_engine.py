"""
Tests del DecisionEngine.
Verifica que las reglas de negocio se aplican correctamente
tanto en el fallback hardcodeado como en la respuesta de Claude.
"""
import json
import pytest
from unittest.mock import MagicMock, patch


# ──────────────────────────────────────────────
# Fixtures de datos de prueba
# ──────────────────────────────────────────────

@pytest.fixture
def metricas_cuenta_normal():
    """Cuenta con gasto bajo — sin alertas."""
    return {"spend_today": 2.0, "impressions": 5000, "clicks": 50, "conversions": 2}


@pytest.fixture
def metricas_cuenta_limite():
    """Cuenta en $10 — debe pausar todo."""
    return {"spend_today": 10.0, "impressions": 20000, "clicks": 100, "conversions": 0}


@pytest.fixture
def metricas_cuenta_preventiva():
    """Cuenta en $8.50 — debe enviar alerta preventiva."""
    return {"spend_today": 8.50, "impressions": 18000, "clicks": 90, "conversions": 3}


@pytest.fixture
def anuncio_ok():
    """Anuncio con buen rendimiento — no debe pausarse."""
    return {
        "ad_id": "ad_ok_001",
        "ad_name": "Anuncio OK",
        "status": "ACTIVE",
        "spend": 1.50,
        "impressions": 4000,
        "clicks": 45,
        "ctr": 1.12,
        "cpm": 8.0,
        "frequency": 1.5,
        "conversions": 2,
        "age_hours": 48,
    }


@pytest.fixture
def anuncio_bajo_ctr():
    """Anuncio con gasto > $3 y CTR < 0.5% — debe pausarse."""
    return {
        "ad_id": "ad_bajo_ctr_001",
        "ad_name": "Anuncio Bajo CTR",
        "status": "ACTIVE",
        "spend": 3.50,
        "impressions": 10000,
        "clicks": 40,
        "ctr": 0.40,  # < 0.5%
        "cpm": 9.0,
        "frequency": 1.8,
        "conversions": 0,
        "age_hours": 48,
    }


@pytest.fixture
def anuncio_sin_conversiones():
    """Anuncio con gasto > $5 y sin conversiones — debe pausarse."""
    return {
        "ad_id": "ad_sin_conv_001",
        "ad_name": "Anuncio Sin Conversiones",
        "status": "ACTIVE",
        "spend": 5.50,
        "impressions": 8000,
        "clicks": 60,
        "ctr": 0.75,
        "cpm": 10.0,
        "frequency": 2.1,
        "conversions": 0,  # Sin conversiones
        "age_hours": 72,
    }


@pytest.fixture
def anuncio_cpm_alto():
    """Anuncio con CPM > $15 — debe pausarse."""
    return {
        "ad_id": "ad_cpm_001",
        "ad_name": "Anuncio CPM Alto",
        "status": "ACTIVE",
        "spend": 2.0,
        "impressions": 100,
        "clicks": 3,
        "ctr": 3.0,
        "cpm": 16.0,  # > $15
        "frequency": 1.2,
        "conversions": 0,
        "age_hours": 48,
    }


@pytest.fixture
def anuncio_alta_frecuencia():
    """Anuncio con frecuencia > 3.0 — debe pausarse."""
    return {
        "ad_id": "ad_freq_001",
        "ad_name": "Anuncio Alta Frecuencia",
        "status": "ACTIVE",
        "spend": 2.0,
        "impressions": 4000,
        "clicks": 30,
        "ctr": 0.75,
        "cpm": 8.0,
        "frequency": 3.5,  # > 3.0
        "conversions": 1,
        "age_hours": 48,
    }


@pytest.fixture
def anuncio_nuevo():
    """Anuncio nuevo (< 24hs) — NO debe pausarse (período de gracia)."""
    return {
        "ad_id": "ad_nuevo_001",
        "ad_name": "Anuncio Nuevo",
        "status": "ACTIVE",
        "spend": 4.0,  # Alto gasto
        "impressions": 500,
        "clicks": 1,
        "ctr": 0.2,  # Bajo CTR
        "cpm": 20.0,  # CPM alto
        "frequency": 1.0,
        "conversions": 0,
        "age_hours": 12,  # Solo 12 horas de vida → período de gracia
    }


@pytest.fixture
def decision_engine():
    """Instancia del DecisionEngine para tests."""
    from agents.decision_engine import DecisionEngine
    return DecisionEngine()


# ──────────────────────────────────────────────
# Tests del fallback hardcodeado
# ──────────────────────────────────────────────

class TestReglasHardcodeadas:
    """Tests del fallback que aplica las reglas sin Claude."""

    def test_anuncio_ok_no_se_pausa(self, decision_engine, metricas_cuenta_normal, anuncio_ok):
        """Un anuncio con buen rendimiento no debe pausarse."""
        resultado = decision_engine._aplicar_reglas_hardcodeadas(
            metricas_cuenta_normal, [anuncio_ok]
        )
        acciones_pausa = [a for a in resultado["acciones"] if a["tipo"] == "PAUSE"]
        assert len(acciones_pausa) == 0

    def test_pausa_por_bajo_ctr(self, decision_engine, metricas_cuenta_normal, anuncio_bajo_ctr):
        """Gasto > $3 con CTR < 0.5% → pausar."""
        resultado = decision_engine._aplicar_reglas_hardcodeadas(
            metricas_cuenta_normal, [anuncio_bajo_ctr]
        )
        acciones_pausa = [a for a in resultado["acciones"] if a["tipo"] == "PAUSE"]
        assert len(acciones_pausa) == 1
        assert acciones_pausa[0]["ad_id"] == "ad_bajo_ctr_001"

    def test_pausa_por_sin_conversiones(
        self, decision_engine, metricas_cuenta_normal, anuncio_sin_conversiones
    ):
        """Gasto > $5 sin conversiones → pausar."""
        resultado = decision_engine._aplicar_reglas_hardcodeadas(
            metricas_cuenta_normal, [anuncio_sin_conversiones]
        )
        acciones_pausa = [a for a in resultado["acciones"] if a["tipo"] == "PAUSE"]
        assert len(acciones_pausa) == 1
        assert acciones_pausa[0]["ad_id"] == "ad_sin_conv_001"

    def test_pausa_por_cpm_alto(self, decision_engine, metricas_cuenta_normal, anuncio_cpm_alto):
        """CPM > $15 → pausar."""
        resultado = decision_engine._aplicar_reglas_hardcodeadas(
            metricas_cuenta_normal, [anuncio_cpm_alto]
        )
        acciones_pausa = [a for a in resultado["acciones"] if a["tipo"] == "PAUSE"]
        assert len(acciones_pausa) == 1
        assert acciones_pausa[0]["ad_id"] == "ad_cpm_001"

    def test_pausa_por_alta_frecuencia(
        self, decision_engine, metricas_cuenta_normal, anuncio_alta_frecuencia
    ):
        """Frecuencia > 3.0 → pausar."""
        resultado = decision_engine._aplicar_reglas_hardcodeadas(
            metricas_cuenta_normal, [anuncio_alta_frecuencia]
        )
        acciones_pausa = [a for a in resultado["acciones"] if a["tipo"] == "PAUSE"]
        assert len(acciones_pausa) == 1
        assert acciones_pausa[0]["ad_id"] == "ad_freq_001"

    def test_periodo_de_gracia_no_pausa(self, decision_engine, metricas_cuenta_normal, anuncio_nuevo):
        """Anuncio < 24hs no se pausa aunque tenga malas métricas."""
        resultado = decision_engine._aplicar_reglas_hardcodeadas(
            metricas_cuenta_normal, [anuncio_nuevo]
        )
        acciones_pausa = [a for a in resultado["acciones"] if a["tipo"] == "PAUSE"]
        assert len(acciones_pausa) == 0, (
            "Un anuncio nuevo no debe pausarse durante el período de gracia"
        )

    def test_limite_absoluto_pausa_todo(
        self, decision_engine, metricas_cuenta_limite, anuncio_ok, anuncio_bajo_ctr
    ):
        """Cuando el gasto llega a $10 → pausar TODO."""
        resultado = decision_engine._aplicar_reglas_hardcodeadas(
            metricas_cuenta_limite, [anuncio_ok, anuncio_bajo_ctr]
        )
        acciones_pausa = [a for a in resultado["acciones"] if a["tipo"] == "PAUSE"]
        assert len(acciones_pausa) == 2, "Todos los anuncios activos deben pausarse"

    def test_alerta_preventiva_gasto(self, decision_engine, metricas_cuenta_preventiva, anuncio_ok):
        """Cuando el gasto llega a $8 → alerta preventiva (sin pausar)."""
        resultado = decision_engine._aplicar_reglas_hardcodeadas(
            metricas_cuenta_preventiva, [anuncio_ok]
        )
        alertas_warning = [a for a in resultado["alertas"] if a["tipo"] == "WARNING"]
        assert len(alertas_warning) >= 1, "Debe haber alerta preventiva al llegar a $8"

    def test_anuncio_pausado_se_ignora(self, decision_engine, metricas_cuenta_normal):
        """Los anuncios ya pausados no se analizan ni se vuelven a pausar."""
        anuncio_ya_pausado = {
            "ad_id": "ad_pausado_001",
            "ad_name": "Ya pausado",
            "status": "PAUSED",  # Ya pausado
            "spend": 6.0,
            "ctr": 0.1,
            "cpm": 20.0,
            "frequency": 4.0,
            "conversions": 0,
            "age_hours": 72,
        }
        resultado = decision_engine._aplicar_reglas_hardcodeadas(
            metricas_cuenta_normal, [anuncio_ya_pausado]
        )
        assert len(resultado["acciones"]) == 0

    def test_multiples_anuncios_mix(
        self,
        decision_engine,
        metricas_cuenta_normal,
        anuncio_ok,
        anuncio_bajo_ctr,
        anuncio_nuevo,
    ):
        """Con varios anuncios, solo pausa los que corresponde."""
        resultado = decision_engine._aplicar_reglas_hardcodeadas(
            metricas_cuenta_normal, [anuncio_ok, anuncio_bajo_ctr, anuncio_nuevo]
        )
        acciones_pausa = [a for a in resultado["acciones"] if a["tipo"] == "PAUSE"]
        ids_pausados = {a["ad_id"] for a in acciones_pausa}

        assert "ad_ok_001" not in ids_pausados, "El anuncio OK no debe pausarse"
        assert "ad_bajo_ctr_001" in ids_pausados, "El anuncio con bajo CTR debe pausarse"
        assert "ad_nuevo_001" not in ids_pausados, "El anuncio nuevo no debe pausarse"


# ──────────────────────────────────────────────
# Tests del parseo de respuesta de Claude
# ──────────────────────────────────────────────

class TestParseoRespuestaClaude:
    """Tests del parseo de JSON devuelto por Claude."""

    def test_parsear_json_valido(self, decision_engine):
        """Parsea correctamente un JSON bien formado."""
        json_valido = json.dumps({
            "acciones": [
                {
                    "tipo": "PAUSE",
                    "ad_id": "ad_001",
                    "ad_name": "Test Ad",
                    "razon_simple": "Gastó demasiado sin resultados",
                    "razon_tecnica": "spend=$5.50, conversions=0",
                }
            ],
            "alertas": [],
            "resumen": "Un anuncio pausado.",
            "recomendacion": "Revisá las creatividades.",
        })

        resultado = decision_engine._parsear_respuesta_claude(json_valido)

        assert len(resultado["acciones"]) == 1
        assert resultado["acciones"][0]["ad_id"] == "ad_001"
        assert resultado["acciones"][0]["tipo"] == "PAUSE"

    def test_parsear_json_con_markdown(self, decision_engine):
        """Parsea correctamente aunque Claude agregue bloques de código markdown."""
        json_en_markdown = """```json
{
    "acciones": [],
    "alertas": [],
    "resumen": "Todo bien.",
    "recomendacion": "Continuar."
}
```"""
        resultado = decision_engine._parsear_respuesta_claude(json_en_markdown)
        assert isinstance(resultado["acciones"], list)
        assert resultado["resumen"] == "Todo bien."

    def test_parsear_json_invalido_lanza_error(self, decision_engine):
        """Un JSON inválido lanza ValueError."""
        with pytest.raises(ValueError):
            decision_engine._parsear_respuesta_claude("esto no es json { invalido")

    def test_parsear_estructura_faltante_usa_defaults(self, decision_engine):
        """Si falta alguna clave en el JSON, usa valores por defecto."""
        json_incompleto = json.dumps({"resumen": "Parcial"})
        resultado = decision_engine._parsear_respuesta_claude(json_incompleto)

        assert isinstance(resultado["acciones"], list)
        assert isinstance(resultado["alertas"], list)


# ──────────────────────────────────────────────
# Tests del método analizar() completo
# ──────────────────────────────────────────────

class TestAnalizar:
    """Tests del método analizar() que integra Claude + fallback."""

    def test_analizar_usa_fallback_cuando_claude_falla(
        self,
        decision_engine,
        metricas_cuenta_normal,
        anuncio_bajo_ctr,
    ):
        """Si Claude lanza excepción, el método analizar() usa el fallback."""
        with patch.object(
            decision_engine,
            "_analizar_con_claude",
            side_effect=Exception("API timeout"),
        ):
            resultado = decision_engine.analizar(
                metricas_cuenta_normal, [anuncio_bajo_ctr], []
            )

        assert resultado["uso_claude"] is False
        acciones_pausa = [a for a in resultado["acciones"] if a["tipo"] == "PAUSE"]
        assert len(acciones_pausa) == 1  # El fallback debe detectar el bajo CTR

    def test_analizar_marca_uso_claude_true(
        self,
        decision_engine,
        metricas_cuenta_normal,
        anuncio_ok,
    ):
        """Cuando Claude responde, uso_claude es True."""
        respuesta_claude_mock = {
            "acciones": [],
            "alertas": [],
            "resumen": "Todo OK.",
            "recomendacion": "Seguir así.",
        }
        with patch.object(
            decision_engine,
            "_analizar_con_claude",
            return_value=respuesta_claude_mock,
        ):
            resultado = decision_engine.analizar(metricas_cuenta_normal, [anuncio_ok], [])

        assert resultado["uso_claude"] is True
        assert resultado["resumen"] == "Todo OK."
