import pytest

from app import main
from app.config import get_settings


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch, tmp_path):
    """Every test gets a known configuration and fresh caches."""
    cv = tmp_path / "cv.md"
    cv.write_text("# Test Person\n\n## Experience\n- Engineer at Example Corp", encoding="utf-8")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:TEST")
    monkeypatch.setenv("TELEGRAM_WEBHOOK_SECRET", "s3cret")
    monkeypatch.setenv("CV_PATH", str(cv))
    monkeypatch.setenv("RATE_LIMIT_PER_HOUR", "20")
    for name in ("GOOGLE_TOKEN_JSON", "CV_PDF_DRIVE_FILE_ID"):
        monkeypatch.delenv(name, raising=False)

    get_settings.cache_clear()
    for fn in (
        main.get_telegram,
        main.get_google,
        main.get_limiter,
        main.get_memory,
        main.get_cv_text,
    ):
        fn.cache_clear()
    yield
    get_settings.cache_clear()
