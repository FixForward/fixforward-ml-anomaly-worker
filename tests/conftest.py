import pytest
from fastapi.testclient import TestClient

from fixforward_ml.api import app, get_store
from fixforward_ml.persistence import ResultStore


@pytest.fixture
def client(tmp_path):
    store = ResultStore(str(tmp_path / "test.db"))
    app.dependency_overrides[get_store] = lambda: store
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
