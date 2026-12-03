import logging
from types import SimpleNamespace
from unittest.mock import patch
import pytest
from requests.exceptions import HTTPError
from importer import Importer
from importer.execute import main


def _base_config(**overrides):
    defaults = {
        "api_url": "https://defectdojo.example.com",
        "api_key": "dd-api-key",
        "debug": False,
        "dtrack_api_url": "https://dtrack.example.com",
    }
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


class TestImporter:
    def test_no_args(self, capsys):
        with pytest.raises(SystemExit) as exc_info:
            Importer.run([])
        captured = capsys.readouterr()
        assert "usage:" in captured.out
        assert exc_info.value.code == 0

    def test_invalid_config(self, capsys, caplog):
        """Test that invalid config (eg. missing file) causes SystemExit with error message."""
        args = ["-v"]
        with caplog.at_level(logging.ERROR):
            with pytest.raises(SystemExit) as exc_info:
                Importer.run(args)

        captured = capsys.readouterr()
        # The error should be logged
        assert "Configuration error: File is required for import." in caplog.text
        assert caplog.records[0].levelname == "ERROR"
        # Help should be printed to stdout
        assert "usage:" in captured.out
        assert exc_info.value.code == 1

    @pytest.mark.parametrize(
        ("extra_args", "expected_ssl_verify"),
        [
            ([], True),
            (["--insecure"], False),
        ],
    )
    @patch("importer.importer.import_findings")
    @patch("importer.importer.setup_test", return_value={"test_id": None})
    @patch(
        "importer.importer.setup_product_engagement",
        return_value={"product_id": 1, "engagement_id": 2},
    )
    @patch("importer.importer.DefectDojo")
    @patch("importer.importer.HttpClient")
    @patch("importer.importer.validate_config")
    def test_ssl_verify_flag(
        self,
        mock_validate_config,
        mock_http_client_cls,
        mock_defectdojo_cls,
        mock_setup_engagement,
        mock_setup_test,
        mock_import_findings,
        extra_args,
        expected_ssl_verify,
    ):
        mock_validate_config.return_value = _base_config()
        Importer.run(["-f", "scan.json", *extra_args])

        assert mock_http_client_cls.call_args.kwargs["ssl_verify"] is expected_ssl_verify

    @pytest.mark.parametrize(
        ("extra_args", "expected_ssl_verify"),
        [
            ([], True),
            (["--insecure"], False),
        ],
    )
    @patch("importer.importer.integration_findings")
    @patch(
        "importer.importer.setup_product_engagement",
        return_value={"product_id": 1, "engagement_id": 2},
    )
    @patch("importer.importer.DefectDojo")
    @patch("importer.importer.HttpClient")
    @patch("importer.importer.validate_config")
    def test_dtrack_ssl_verify_flag(
        self,
        mock_validate_config,
        mock_http_client_cls,
        mock_defectdojo_cls,
        mock_setup_engagement,
        mock_integration_findings,
        extra_args,
        expected_ssl_verify,
    ):
        mock_validate_config.return_value = _base_config()
        Importer.run(["integration", "dtrack", *extra_args])

        assert len(mock_http_client_cls.call_args_list) == 2
        assert all(
            call.kwargs["ssl_verify"] is expected_ssl_verify
            for call in mock_http_client_cls.call_args_list
        )

    @patch("importer.importer.import_findings")
    @patch("importer.importer.setup_test", return_value={"test_id": None})
    @patch(
        "importer.importer.setup_product_engagement",
        return_value={"product_id": 1, "engagement_id": 2},
    )
    @patch("importer.importer.DefectDojo")
    @patch("importer.importer.HttpClient")
    @patch("importer.importer.validate_config")
    def test_failed_findings_upload_exits_nonzero_no_traceback(
        self,
        mock_validate_config,
        mock_http_client_cls,
        mock_defectdojo_cls,
        mock_setup_engagement,
        mock_setup_test,
        mock_import_findings,
        caplog,
    ):
        mock_validate_config.return_value = _base_config(debug=False)
        mock_import_findings.side_effect = HTTPError(
            "Upload failed (413): report file too large\nServer response: too big"
        )

        with caplog.at_level(logging.ERROR, logger="defectdojo_importer"):
            with pytest.raises(SystemExit) as exc_info:
                Importer.run(["-f", "scan.json"])

        assert exc_info.value.code == 1
        error_records = [r for r in caplog.records if r.levelname == "ERROR"]
        assert len(error_records) == 1
        assert "\n" not in error_records[0].message
        assert error_records[0].exc_info is None

    @patch("importer.importer.import_findings")
    @patch("importer.importer.setup_test", return_value={"test_id": 55})
    @patch(
        "importer.importer.setup_product_engagement",
        return_value={"product_id": 1, "engagement_id": 2},
    )
    @patch("importer.importer.DefectDojo")
    @patch("importer.importer.HttpClient")
    @patch("importer.importer.validate_config")
    def test_failed_reimport_exits_nonzero_no_traceback(
        self,
        mock_validate_config,
        mock_http_client_cls,
        mock_defectdojo_cls,
        mock_setup_engagement,
        mock_setup_test,
        mock_import_findings,
        caplog,
    ):
        mock_validate_config.return_value = _base_config(debug=False)
        mock_import_findings.side_effect = HTTPError("Authentication failed (401): token expired")

        with caplog.at_level(logging.ERROR, logger="defectdojo_importer"):
            with pytest.raises(SystemExit) as exc_info:
                Importer.run(["-f", "scan.json", "--reimport"])

        assert exc_info.value.code == 1
        error_records = [r for r in caplog.records if r.levelname == "ERROR"]
        assert len(error_records) == 1
        assert "401" in error_records[0].message
        assert error_records[0].exc_info is None

    @patch("importer.importer.import_languages")
    @patch(
        "importer.importer.setup_product_engagement",
        return_value={"product_id": 1, "engagement_id": 2},
    )
    @patch("importer.importer.DefectDojo")
    @patch("importer.importer.HttpClient")
    @patch("importer.importer.validate_config")
    def test_failed_languages_upload_exits_nonzero_no_traceback(
        self,
        mock_validate_config,
        mock_http_client_cls,
        mock_defectdojo_cls,
        mock_setup_engagement,
        mock_import_languages,
        caplog,
    ):
        mock_validate_config.return_value = _base_config(debug=False)
        mock_import_languages.side_effect = HTTPError(
            "Upload failed (413): report file too large for server upload limits"
        )

        with caplog.at_level(logging.ERROR, logger="defectdojo_importer"):
            with pytest.raises(SystemExit) as exc_info:
                Importer.run(["-f", "cloc.json", "-t", "languages"])

        assert exc_info.value.code == 1
        error_records = [r for r in caplog.records if r.levelname == "ERROR"]
        assert len(error_records) == 1
        assert "report file too large" in error_records[0].message
        assert error_records[0].exc_info is None

    @patch("importer.importer.import_findings")
    @patch("importer.importer.setup_test", return_value={"test_id": None})
    @patch(
        "importer.importer.setup_product_engagement",
        return_value={"product_id": 1, "engagement_id": 2},
    )
    @patch("importer.importer.DefectDojo")
    @patch("importer.importer.HttpClient")
    @patch("importer.importer.validate_config")
    def test_failed_upload_with_debug_includes_traceback(
        self,
        mock_validate_config,
        mock_http_client_cls,
        mock_defectdojo_cls,
        mock_setup_engagement,
        mock_setup_test,
        mock_import_findings,
        caplog,
    ):
        mock_validate_config.return_value = _base_config(debug=True)
        mock_import_findings.side_effect = HTTPError("Boom")

        with caplog.at_level(logging.ERROR, logger="defectdojo_importer"):
            with pytest.raises(SystemExit) as exc_info:
                Importer.run(["-f", "scan.json", "-v"])

        assert exc_info.value.code == 1
        error_records = [r for r in caplog.records if r.levelname == "ERROR"]
        assert len(error_records) == 1
        assert error_records[0].exc_info is not None

    @patch("importer.execute.Importer.run")
    def test_execute_main_handles_unexpected_exception(self, mock_run, monkeypatch, caplog):
        monkeypatch.setattr("sys.argv", ["defectdojo-importer", "-f", "scan.json"])
        mock_run.side_effect = RuntimeError("boom\nmultiline")

        with caplog.at_level(logging.ERROR, logger="defectdojo_importer"):
            with pytest.raises(SystemExit) as exc_info:
                main()

        assert exc_info.value.code == 1
        error_records = [r for r in caplog.records if r.levelname == "ERROR"]
        assert len(error_records) == 1
        assert error_records[0].message == "boom multiline"
        assert error_records[0].exc_info is None

    @patch("importer.importer.integration_findings")
    @patch(
        "importer.importer.setup_product_engagement",
        return_value={"product_id": 1, "engagement_id": 2},
    )
    @patch("importer.importer.DefectDojo")
    @patch("importer.importer.HttpClient")
    @patch("importer.importer.validate_config")
    def test_failed_dtrack_integration_exits_nonzero_no_traceback(
        self,
        mock_validate_config,
        mock_http_client_cls,
        mock_defectdojo_cls,
        mock_setup_engagement,
        mock_integration_findings,
        caplog,
    ):
        mock_validate_config.return_value = _base_config(debug=False)
        mock_integration_findings.side_effect = HTTPError("500 Server Error")

        with caplog.at_level(logging.ERROR, logger="defectdojo_importer"):
            with pytest.raises(SystemExit) as exc_info:
                Importer.run(["integration", "dtrack"])

        assert exc_info.value.code == 1
        error_records = [r for r in caplog.records if r.levelname == "ERROR"]
        assert len(error_records) == 1
        assert "500 Server Error" in error_records[0].message
        assert error_records[0].exc_info is None

    @pytest.mark.parametrize(
        ("extra_args", "expect_warning"),
        [
            ([], False),
            (["--insecure"], True),
        ],
    )
    @patch("importer.importer.import_findings")
    @patch("importer.importer.setup_test", return_value={"test_id": None})
    @patch(
        "importer.importer.setup_product_engagement",
        return_value={"product_id": 1, "engagement_id": 2},
    )
    @patch("importer.importer.DefectDojo")
    @patch("importer.importer.HttpClient")
    @patch("importer.importer.validate_config")
    def test_insecure_logs_warning(
        self,
        mock_validate_config,
        mock_http_client_cls,
        mock_defectdojo_cls,
        mock_setup_engagement,
        mock_setup_test,
        mock_import_findings,
        extra_args,
        expect_warning,
        caplog,
    ):
        mock_validate_config.return_value = _base_config()

        with caplog.at_level(logging.WARNING, logger="defectdojo_importer"):
            Importer.run(["-f", "scan.json", *extra_args])

        warnings = [r for r in caplog.records if r.levelname == "WARNING"]
        if expect_warning:
            assert len(warnings) == 1
            assert "--insecure" in warnings[0].message
        else:
            assert warnings == []
