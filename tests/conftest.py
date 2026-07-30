import pytest

from core.storage import DEFAULT_CONTENT_DIR, Storage


@pytest.fixture
def storage(tmp_path):
    """Storage backed by a throwaway data dir and the real content dir."""
    return Storage(data_dir=tmp_path / "data", content_dir=DEFAULT_CONTENT_DIR)


@pytest.fixture(autouse=True)
def offline_llm(monkeypatch):
    """Tests never hit the network, and never inherit the developer's .env.

    LLMSettings.load reads .env into os.environ, which persists for the rest of
    the process. Pinning both variables here keeps that side effect from
    leaking between tests.
    """
    monkeypatch.setenv("JAM_LIVE_LLM", "0")
    monkeypatch.setenv("JAM_LLM_PROVIDER", "fake")
