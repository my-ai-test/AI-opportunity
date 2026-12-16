from __future__ import annotations

import pytest

from backend.collectors.multi_source import MultiSourceCollector, ensure_six_track_lead_coverage


@pytest.fixture(autouse=True)
def _fast_deterministic_signal_collector(monkeypatch: pytest.MonkeyPatch) -> None:
    """Avoids 10s external ArXiv/HF network timeouts during unit/integration tests."""

    async def _fast_collect_all(self: MultiSourceCollector):
        return ensure_six_track_lead_coverage(self._fallback_signals())

    monkeypatch.setattr(MultiSourceCollector, "collect_all", _fast_collect_all)
