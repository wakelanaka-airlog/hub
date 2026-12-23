from unittest.mock import patch

import pytest

import outdoor.main as main


def _set_database_env(monkeypatch):
    monkeypatch.setenv("POSTGRES_HOST", "db-host")
    monkeypatch.setenv("POSTGRES_USER", "outdoor")
    monkeypatch.setenv("POSTGRES_PASSWORD", "pass")
    monkeypatch.setenv("POSTGRES_DB", "airlog")


def test_exits_with_a_clear_error_without_coordinates(monkeypatch, caplog):
    _set_database_env(monkeypatch)
    monkeypatch.delenv("OUTDOOR_LATITUDE", raising=False)
    monkeypatch.setenv("OUTDOOR_LONGITUDE", "7.44")

    with patch("outdoor.main.run_forever") as run_forever, pytest.raises(SystemExit) as exit_info:
        main.main()

    assert exit_info.value.code == 1
    run_forever.assert_not_called()
    assert "OUTDOOR_LATITUDE" in caplog.text


def test_polls_open_meteo_for_the_configured_location(monkeypatch):
    _set_database_env(monkeypatch)
    monkeypatch.setenv("OUTDOOR_LATITUDE", "46.9512")
    monkeypatch.setenv("OUTDOOR_LONGITUDE", "7.4389")

    with (
        patch("outdoor.main.run_forever") as run_forever,
        patch("outdoor.main.fetch_current") as fetch_current,
        patch("outdoor.main.psycopg2.connect") as connect,
    ):
        main.main()
        fetch, repository = run_forever.call_args.args
        fetch()
        repository._connect()

    config = fetch_current.call_args.args[0]
    assert (config.latitude, config.longitude) == (46.95, 7.44)
    connect.assert_called_once_with(host="db-host", port="5432", user="outdoor", password="pass", dbname="airlog")
