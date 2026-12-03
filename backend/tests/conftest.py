"""Shared test fixtures."""
import pytest
@pytest.fixture
def old_style_payments(monkeypatch):
    """2026-12-03: part payments and kept advance are refused on the platform.
    Tests whose fixtures build old-style history (part-paid invoices, advance)
    to check reports, ledgers and the like switch the old rules back on."""
    from app.services.payments import receipts_service

    monkeypatch.setattr(receipts_service, "ALLOW_OLD_STYLE_PAYMENTS", True)
