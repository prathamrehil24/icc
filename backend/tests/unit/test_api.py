"""
Unit Tests for FastAPI Endpoints

Tests the REST API endpoints for conversion operations.
All job_manager calls are async — tests use AsyncMock and override the
get_db FastAPI dependency with an in-memory SQLite session.
"""

import pytest
import pytest_asyncio
from datetime import datetime
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

from fastapi.testclient import TestClient

from app.main import app
from app.db.models import Job, JobStatus, StageStatus, PIPELINE_STAGES, User, UserRole
from app.db.session import get_db
from app.auth.dependencies import get_current_user, require_admin


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_mock_admin() -> Mock:
    """Build a mock User with admin role for auth dependency overrides."""
    u = Mock(spec=User)
    u.id = 1
    u.username = "testadmin"
    u.role = UserRole.ADMIN
    u.is_active = True
    u.email = "admin@test.com"
    u.spend_limit_usd = None
    return u


def _make_mock_job(
    job_id: str = "test-job-123",
    status: JobStatus = JobStatus.QUEUED,
    filename: str = "test.xml",
) -> Mock:
    """Build a lightweight Mock that looks like a Job ORM row."""
    m = Mock(spec=Job)
    m.job_id = job_id
    m.status = status
    m.progress = 0
    m.created_at = datetime.utcnow()
    m.updated_at = datetime.utcnow()
    m.started_at = None
    m.completed_at = None
    m.input_filename = filename
    m.input_file_size = 1024
    m.input_file_type = "xml"
    m.output_filename = None
    m.error_message = None
    m.current_stage = None
    m.stage_detail = None
    m.model = None
    m.model_provider = None
    m.input_tokens = 0
    m.output_tokens = 0
    m.total_tokens = 0
    m.cost_usd = 0.0
    m.statistics = None
    m.validation_enabled = True
    m.user_id = 1
    m.stages = []
    return m


@pytest.fixture
def client():
    """Test client with DB and auth dependencies overridden."""
    mock_db = AsyncMock()
    mock_admin = _make_mock_admin()
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: mock_admin
    app.dependency_overrides[require_admin] = lambda: mock_admin
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def mock_job():
    return _make_mock_job()


# ---------------------------------------------------------------------------
# Health Check Tests
# ---------------------------------------------------------------------------

class TestHealthEndpoints:
    def test_root_endpoint(self, client):
        response = client.get("/")
        assert response.status_code == 200
        data = response.json()
        assert data["service"] == "ICC XML Conversion API"
        assert data["status"] == "running"

    def test_health_check(self, client):
        response = client.get("/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "timestamp" in data

    def test_readiness_check(self, client):
        response = client.get("/api/ready")
        assert response.status_code == 200
        assert response.json()["ready"] is True


# ---------------------------------------------------------------------------
# Conversion Endpoint Tests
# ---------------------------------------------------------------------------

class TestConversionEndpoints:
    @patch("app.api.endpoints.conversion.job_manager")
    @patch("app.api.endpoints.conversion.process_conversion")
    def test_convert_file_success(self, mock_process, mock_jm, client, mock_job):
        mock_jm.create_job = AsyncMock(return_value=mock_job)

        response = client.post(
            "/api/convert",
            files={"file": ("test.xml", b'<?xml version="1.0"?><root/>', "application/xml")},
            data={"enable_validation": "true"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["job_id"] == "test-job-123"
        assert "job_id" in data["message"]
        mock_jm.create_job.assert_called_once()

    def test_convert_file_invalid_extension(self, client):
        response = client.post(
            "/api/convert",
            files={"file": ("test.txt", b"not xml", "text/plain")},
        )
        assert response.status_code == 400
        assert "Only .xml" in response.json()["detail"]

    @patch("app.api.endpoints.conversion.job_manager")
    def test_get_job_status_success(self, mock_jm, client, mock_job):
        mock_jm.get_job = AsyncMock(return_value=mock_job)

        response = client.get("/api/status/test-job-123")

        assert response.status_code == 200
        data = response.json()
        assert data["job_id"] == "test-job-123"
        assert data["status"] == "queued"
        assert data["progress"] == 0
        assert data["input_filename"] == "test.xml"

    @patch("app.api.endpoints.conversion.job_manager")
    def test_get_job_status_not_found(self, mock_jm, client):
        mock_jm.get_job = AsyncMock(return_value=None)

        response = client.get("/api/status/nonexistent")

        assert response.status_code == 404
        assert "not found" in response.json()["detail"]

    @patch("app.api.endpoints.conversion.job_manager")
    def test_download_completed_file(self, mock_jm, client, mock_job, tmp_path):
        outputs_dir = tmp_path / "outputs"
        outputs_dir.mkdir()
        out = outputs_dir / "test-job-123_converted.xml"
        out.write_text('<?xml version="1.0"?><root>converted</root>')

        mock_job.status = JobStatus.COMPLETED
        mock_job.output_filename = "test-job-123_converted.xml"
        mock_jm.get_job = AsyncMock(return_value=mock_job)

        with patch("app.api.endpoints.conversion.settings") as ms:
            ms.outputs_dir = outputs_dir
            response = client.get("/api/download/test-job-123")

        assert response.status_code == 200

    @patch("app.api.endpoints.conversion.job_manager")
    def test_download_incomplete_job(self, mock_jm, client, mock_job):
        mock_jm.get_job = AsyncMock(return_value=mock_job)  # status=QUEUED

        response = client.get("/api/download/test-job-123")

        assert response.status_code == 400
        assert "not completed" in response.json()["detail"]

    @patch("app.pipeline.validator.XMLValidator")
    def test_validate_xml_success(self, mock_validator_cls, client):
        mock_v = Mock()
        mock_r = Mock()
        mock_r.is_valid = True
        mock_r.xsd_result = Mock(valid=True, errors=[])
        mock_r.schematron_result = Mock(valid=True, errors=[], warnings=[])
        mock_v.validate_string.return_value = mock_r
        mock_validator_cls.return_value = mock_v

        response = client.post(
            "/api/validate",
            json={"xml_content": '<?xml version="1.0"?><root/>'},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["valid"] is True
        assert data["errors"] == []

    @patch("app.api.endpoints.conversion.job_manager")
    def test_cleanup_job(self, mock_jm, client, mock_job):
        mock_jm.get_job = AsyncMock(return_value=mock_job)
        mock_jm.cleanup_job = AsyncMock(return_value=True)

        response = client.delete("/api/jobs/test-job-123")

        assert response.status_code == 200
        assert "deleted" in response.json()["message"]

    @patch("app.api.endpoints.conversion.job_manager")
    def test_cleanup_nonexistent_job(self, mock_jm, client):
        mock_jm.get_job = AsyncMock(return_value=None)
        mock_jm.cleanup_job = AsyncMock(return_value=False)

        response = client.delete("/api/jobs/nonexistent")

        assert response.status_code == 404


# ---------------------------------------------------------------------------
# JobManager DB integration tests (use real in-memory SQLite)
# ---------------------------------------------------------------------------

@pytest.fixture
async def db_session():
    """Async in-memory SQLite session for integration tests."""
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
    from app.db.base import Base
    import app.db.models  # noqa: F401

    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        yield session

    await engine.dispose()


class TestJobManagerDB:
    """Integration tests hitting a real in-memory SQLite DB."""

    @pytest.mark.asyncio
    async def test_create_job(self, db_session):
        from app.services.job_manager import JobManager
        mgr = JobManager()
        job = await mgr.create_job(db_session, input_filename="test.xml")

        assert job.job_id.startswith("icc_")
        assert job.status == JobStatus.QUEUED
        assert job.input_filename == "test.xml"
        assert job.progress == 0

    @pytest.mark.asyncio
    async def test_create_job_has_6_stages(self, db_session):
        from app.services.job_manager import JobManager
        mgr = JobManager()
        job = await mgr.create_job(db_session, input_filename="test.xml")
        retrieved = await mgr.get_job(db_session, job.job_id)

        assert len(retrieved.stages) == 6
        names = [s.stage_name for s in retrieved.stages]
        assert names == ["parse", "normalize", "classify", "transform", "enrich", "validate"]

    @pytest.mark.asyncio
    async def test_get_job_not_found(self, db_session):
        from app.services.job_manager import JobManager
        mgr = JobManager()
        result = await mgr.get_job(db_session, "nonexistent")
        assert result is None

    @pytest.mark.asyncio
    async def test_update_job_status(self, db_session):
        from app.services.job_manager import JobManager
        mgr = JobManager()
        job = await mgr.create_job(db_session, input_filename="test.xml")

        updated = await mgr.update_job_status(
            db_session, job.job_id, JobStatus.PROCESSING, progress=42
        )

        assert updated.status == JobStatus.PROCESSING
        assert updated.progress == 42
        assert updated.started_at is not None

    @pytest.mark.asyncio
    async def test_complete_stage(self, db_session):
        from app.services.job_manager import JobManager
        mgr = JobManager()
        job = await mgr.create_job(db_session, input_filename="test.xml")

        await mgr.start_stage(db_session, job.job_id, 1)
        stage = await mgr.complete_stage(db_session, job.job_id, 1, duration_ms=480)

        assert stage.status == StageStatus.COMPLETED
        assert stage.duration_ms == 480

    @pytest.mark.asyncio
    async def test_daily_stats(self, db_session):
        from app.services.job_manager import JobManager
        mgr = JobManager()
        await mgr.create_job(db_session, input_filename="a.xml")
        await mgr.create_job(db_session, input_filename="b.xml")

        stats = await mgr.get_daily_stats(db_session)

        assert stats["jobs_today"] == 2
        assert "spend_all_time_usd" in stats
        assert "total_tokens_all_time" in stats
