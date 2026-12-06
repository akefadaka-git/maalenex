from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.db.session import get_db
from app.main import app


class FakeResult:
    def __init__(self, rows=None):
        self.rows = rows or []

    def mappings(self):
        return self

    def all(self):
        return self.rows


class FakeSession:
    def __init__(self, rows=None, fail=False):
        self.rows = rows or []
        self.fail = fail
        self.statements = []
        self.rollback_called = False

    def execute(self, statement, parameters=None):
        query = str(statement)
        self.statements.append(query)
        if self.fail and "geo_public.source_attributions" in query:
            raise SQLAlchemyError("synthetic database failure")
        return FakeResult(self.rows)

    def rollback(self):
        self.rollback_called = True


def _client(fake_db):
    def db_override():
        yield fake_db

    app.dependency_overrides[get_db] = db_override
    return TestClient(app)


def teardown_function():
    app.dependency_overrides.clear()


def test_public_attributions_are_read_only_and_use_the_public_reader_role():
    fake_db = FakeSession([{
        "provider": "Synthetic GIS fixture",
        "source_name": "Approved public source",
        "source_uri": "https://example.invalid/dataset",
        "source_version": "2026-test",
        "license_identifier": "TEST-LICENSE",
        "license_name": "Synthetic test terms",
        "license_uri": "https://example.invalid/license",
        "attribution_text": "Synthetic attribution only",
        "source_srid": 4326,
        "collected_at": "2026-12-01T00:00:00+00:00",
        "verified_at": "2026-12-02T00:00:00+00:00",
        "license_reviewed_at": "2026-12-02T00:00:00+00:00",
        "published_feature_count": 3,
    }])
    response = _client(fake_db).get("/api/v1/geo/public/attributions")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "public, max-age=60, stale-while-revalidate=300"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "SET LOCAL ROLE maalenex_geo_public_reader" in fake_db.statements[0]
    assert any("FROM geo_public.source_attributions" in item for item in fake_db.statements)
    assert fake_db.statements[-1] == "RESET ROLE"
    assert response.json()["sources"][0]["license_identifier"] == "TEST-LICENSE"
    assert response.json()["sources"][0]["published_feature_count"] == 3


def test_public_attributions_fail_closed_when_database_is_unavailable():
    fake_db = FakeSession(fail=True)
    response = _client(fake_db).get("/api/v1/geo/public/attributions")

    assert response.status_code == 503
    assert fake_db.rollback_called is True
    assert response.json()["detail"] == "Public geography attribution metadata is unavailable."
