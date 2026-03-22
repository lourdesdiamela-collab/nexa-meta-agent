"""
Configuración de pytest y fixtures compartidas entre todos los tests.
"""
import os
import sys
from pathlib import Path

# Asegurar que el directorio raíz del proyecto esté en el path de Python
sys.path.insert(0, str(Path(__file__).parent.parent))

# Configurar variables de entorno para tests ANTES de importar settings
os.environ.setdefault("ANTHROPIC_API_KEY", "sk-ant-test-key-placeholder")
os.environ.setdefault("TELEGRAM_BOT_TOKEN", "1234567890:test-token-placeholder")
os.environ.setdefault("TELEGRAM_CHAT_ID", "987654321")
os.environ.setdefault("DATABASE_URL", "sqlite:///test_nexa_agent.db")
os.environ.setdefault("DRY_RUN", "true")
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("MAX_DAILY_SPEND_USD", "10")
os.environ.setdefault("META_AD_ACCOUNT_ID", "act_123456789")

import pytest


@pytest.fixture(autouse=True)
def resetear_bd_entre_tests(tmp_path):
    """
    Usa una base de datos temporal para cada test.
    Garantiza que los tests son independientes entre sí.
    """
    # Usar una BD en memoria para los tests
    os.environ["DATABASE_URL"] = "sqlite:///:memory:"
    yield
    # No hay cleanup necesario — la BD en memoria se destruye sola


@pytest.fixture
def datos_anuncio_activo():
    """Fixture de un anuncio activo con métricas normales."""
    return {
        "ad_id": "test_ad_001",
        "ad_name": "Test Ad 001",
        "campaign_id": "test_camp_001",
        "campaign_name": "Test Campaign",
        "adset_id": "test_adset_001",
        "adset_name": "Test AdSet",
        "status": "ACTIVE",
        "effective_status": "ACTIVE",
        "spend": 1.50,
        "impressions": 3000,
        "clicks": 35,
        "ctr": 1.17,
        "cpm": 8.50,
        "cpp": 42.86,
        "conversions": 2,
        "frequency": 1.5,
        "age_hours": 48,
    }


@pytest.fixture
def datos_metricas_cuenta():
    """Fixture de métricas de cuenta con valores normales."""
    return {
        "spend_today": 3.00,
        "impressions": 8000,
        "clicks": 80,
        "conversions": 4,
    }
