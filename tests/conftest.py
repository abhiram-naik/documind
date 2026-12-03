import dataclasses

import pytest

from documind.config import Settings
from documind.service import DocuMind


@pytest.fixture
def settings(tmp_path) -> Settings:
    """Isolated settings: temp database, no API key, no built UI, no startup evaluation."""
    return dataclasses.replace(
        Settings(),
        data_dir=tmp_path / "data",
        live_enabled=False,
        live_access_code="",
        run_eval_on_start=False,
        static_dir=tmp_path / "no-ui",
        ask_rate_per_min=0,
    )


@pytest.fixture
def dm(settings):
    service = DocuMind(settings)
    service.load_samples()
    yield service
    service.close()
