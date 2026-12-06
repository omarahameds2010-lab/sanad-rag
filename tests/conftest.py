"""Session-wide test isolation for the on-disk Qdrant store.

The embedded Qdrant client takes an exclusive file lock on its storage
folder. Without this fixture, running the suite while the dev API server is
up fails with "Storage folder data/qdrant_local is already accessed by
another instance" — an environment problem, not a code problem, but one
that makes test results depend on what else is running on the machine.

Every test session gets its own temporary store instead. Per-test fixtures
that need a fresh path (tests/test_query_pipeline.py, tests/test_phase8_integration.py)
still override this inside their own scope.
"""

import pytest


@pytest.fixture(scope="session", autouse=True)
def isolated_qdrant_store(tmp_path_factory):
    from src.retrieval import vector_store

    original = vector_store.DEFAULT_LOCAL_PATH
    vector_store.reset_client_for_testing()
    vector_store.DEFAULT_LOCAL_PATH = str(tmp_path_factory.mktemp("qdrant_session"))
    yield
    vector_store.reset_client_for_testing()
    vector_store.DEFAULT_LOCAL_PATH = original
