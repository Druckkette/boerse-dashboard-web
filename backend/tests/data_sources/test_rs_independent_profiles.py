"""The computed provider must work without Fred's GitHub publication."""
import os

from app.data_sources import fred_rs_prices as provider


def test_existing_profile_catalog_is_reused_without_remote_publication(tmp_path, monkeypatch):
    catalog = {'AAPL': {'info': {'sector': 'Technology'}}}
    path = tmp_path / 'profiles.json.gz'
    provider._write_json(path, catalog)
    os.utime(path, (0, 0))

    def offline(*args, **kwargs):
        raise AssertionError('Local profiles must not depend on a remote catalog')

    monkeypatch.setattr(provider.requests, 'get', offline)
    assert provider._profiles(tmp_path) == catalog


def test_empty_installation_starts_with_local_catalog_for_yahoo_enrichment(tmp_path, monkeypatch):
    def offline(*args, **kwargs):
        raise AssertionError('No Fred bootstrap download is allowed')

    monkeypatch.setattr(provider.requests, 'get', offline)
    assert provider._profiles(tmp_path) == {}
