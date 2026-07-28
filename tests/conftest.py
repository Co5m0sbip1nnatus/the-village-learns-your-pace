import pytest

from core.storage import DEFAULT_CONTENT_DIR, Storage


@pytest.fixture
def storage(tmp_path):
    """Storage backed by a throwaway data dir and the real content dir."""
    return Storage(data_dir=tmp_path / "data", content_dir=DEFAULT_CONTENT_DIR)
