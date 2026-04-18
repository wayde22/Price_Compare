from app.cli import run_cli
from app.core.config import AppConfig
from app.storage.repository import PriceRepository


def test_run_cli_accepts_input_and_prints_results(mocker, capsys, workspace_db_path) -> None:
    mocker.patch("builtins.input", side_effect=["search", "paper towels", "60601", "none", "n"])

    run_cli(AppConfig(database_path=workspace_db_path))

    captured = capsys.readouterr()
    assert "Price comparison results" in captured.out
    assert "paper towels" in captured.out
    assert "60601" in captured.out
    assert "store" in captured.out
    assert "product name" in captured.out
    assert "kroger" in captured.out
    assert "walmart" in captured.out
    assert "menards" in captured.out
    assert "Cheapest item:" in captured.out
    assert "Lowest saved price:" in captured.out


def test_run_cli_exports_json_and_csv(mocker, capsys, workspace_db_path, workspace_temp_dir, monkeypatch) -> None:
    monkeypatch.chdir(workspace_temp_dir)
    mocker.patch("builtins.input", side_effect=["search", "paper towels", "60601", "both", "n"])

    run_cli(AppConfig(database_path=workspace_db_path))

    captured = capsys.readouterr()
    assert "Exported JSON:" in captured.out
    assert "Exported CSV:" in captured.out
    assert (workspace_temp_dir / "exports" / "paper_towels_60601.json").exists()
    assert (workspace_temp_dir / "exports" / "paper_towels_60601.csv").exists()


def test_run_cli_watchlist_mode_lists_saved_queries(mocker, capsys, workspace_db_path) -> None:
    repository = PriceRepository(workspace_db_path)
    repository.save_watchlist_query("paper towels", "60601")
    mocker.patch("builtins.input", side_effect=["watchlist", "n"])

    run_cli(AppConfig(database_path=workspace_db_path))

    captured = capsys.readouterr()
    assert "Watchlist" in captured.out
    assert "paper towels" in captured.out


def test_run_cli_history_mode_prints_saved_history(mocker, capsys, workspace_db_path) -> None:
    service_config = AppConfig(database_path=workspace_db_path)

    run_cli_inputs = ["search", "paper towels", "60601", "none", "n"]
    mocker.patch("builtins.input", side_effect=run_cli_inputs)
    run_cli(service_config)

    mocker.patch("builtins.input", side_effect=["history", "Bounty Paper Towels"])
    run_cli(service_config)

    captured = capsys.readouterr()
    assert "Price history" in captured.out
    assert "Historical lowest:" in captured.out
    assert "Last known prices by store:" in captured.out


def test_run_cli_schedule_mode_executes_watchlist_queries(mocker, capsys, workspace_db_path) -> None:
    repository = PriceRepository(workspace_db_path)
    repository.save_watchlist_query("paper towels", "60601")
    mocker.patch("builtins.input", side_effect=["schedule"])

    run_cli(AppConfig(database_path=workspace_db_path))

    captured = capsys.readouterr()
    assert "Scheduled run starting..." in captured.out
    assert "Price comparison results" in captured.out


def test_run_cli_saves_watchlist_threshold(mocker, capsys, workspace_db_path) -> None:
    repository = PriceRepository(workspace_db_path)
    mocker.patch("builtins.input", side_effect=["search", "paper towels", "60601", "none", "y", "9.50"])

    run_cli(AppConfig(database_path=workspace_db_path))

    watchlist = repository.get_watchlist_queries()
    captured = capsys.readouterr()
    assert "Saved to watchlist." in captured.out
    assert any(entry["query"] == "paper towels" and entry["target_price"] == "9.50" for entry in watchlist)


def test_run_cli_kroger_check_mode_reports_disabled_when_live_api_off(mocker, capsys, workspace_db_path) -> None:
    mocker.patch("builtins.input", side_effect=["kroger-check"])

    run_cli(AppConfig(database_path=workspace_db_path, use_live_kroger_api=False))

    captured = capsys.readouterr()
    assert "Kroger live connectivity check" in captured.out
    assert "Config summary:" in captured.out
    assert "live API enabled: no" in captured.out
    assert "client ID configured: no" in captured.out
    assert "client secret configured: no" in captured.out
    assert "Live Kroger API mode is disabled in config." in captured.out


def test_run_cli_kroger_check_mode_prints_sample_results(mocker, capsys, workspace_db_path) -> None:
    mock_adapter = mocker.MagicMock()
    mock_result = mocker.MagicMock()
    normalized = mocker.MagicMock()
    normalized.store = "kroger"
    normalized.product_name = "Simple Truth Organic Whole Milk"
    normalized.price = "3.99"
    normalized.unit_price = "0.07"
    normalized.match_confidence = None
    normalized.location = "62959"
    mock_adapter.search_products.return_value = [mock_result]
    mock_adapter.normalize_result.return_value = normalized
    mocker.patch("app.cli.KrogerAdapter", return_value=mock_adapter)
    mocker.patch("builtins.input", side_effect=["kroger-check", "milk", "62959"])

    run_cli(
        AppConfig(
            database_path=workspace_db_path,
            use_live_kroger_api=True,
            kroger_client_id="client-id",
            kroger_client_secret="client-secret",
        )
    )

    captured = capsys.readouterr()
    assert "Config summary:" in captured.out
    assert "live API enabled: yes" in captured.out
    assert "client ID configured: yes" in captured.out
    assert "client secret configured: yes" in captured.out
    assert "Connection successful. Retrieved 1 raw result(s)." in captured.out
    assert "Sample normalized results:" in captured.out
    assert "Simple Truth Organic Whole Milk" in captured.out


def test_run_cli_walmart_check_mode_reports_disabled_when_live_api_off(mocker, capsys, workspace_db_path) -> None:
    mocker.patch("builtins.input", side_effect=["walmart-check"])

    run_cli(AppConfig(database_path=workspace_db_path, use_live_walmart_api=False))

    captured = capsys.readouterr()
    assert "Walmart live connectivity check" in captured.out
    assert "Config summary:" in captured.out
    assert "live API enabled: no" in captured.out
    assert "client ID configured: no" in captured.out
    assert "client secret configured: no" in captured.out
    assert "Live Walmart API mode is disabled in config." in captured.out


def test_run_cli_walmart_check_mode_prints_sample_results(mocker, capsys, workspace_db_path) -> None:
    mock_adapter = mocker.MagicMock()
    mock_result = mocker.MagicMock()
    normalized = mocker.MagicMock()
    normalized.store = "walmart"
    normalized.product_name = "Great Value Whole Milk"
    normalized.price = "3.78"
    normalized.unit_price = None
    normalized.match_confidence = None
    normalized.location = "62959"
    mock_adapter.search_products.return_value = [mock_result]
    mock_adapter.normalize_result.return_value = normalized
    mocker.patch("app.cli.WalmartAdapter", return_value=mock_adapter)
    mocker.patch("builtins.input", side_effect=["walmart-check", "milk", "62959"])

    run_cli(
        AppConfig(
            database_path=workspace_db_path,
            use_live_walmart_api=True,
            walmart_client_id="client-id",
            walmart_client_secret="client-secret",
        )
    )

    captured = capsys.readouterr()
    assert "Config summary:" in captured.out
    assert "live API enabled: yes" in captured.out
    assert "client ID configured: yes" in captured.out
    assert "client secret configured: yes" in captured.out
    assert "Connection successful. Retrieved 1 raw result(s)." in captured.out
    assert "Sample normalized results:" in captured.out
    assert "Great Value Whole Milk" in captured.out
