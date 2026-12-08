"""Server-side context mode (--server-side-context / DD_SERVER_SIDE_CONTEXT)."""

import json
import logging
import re
from datetime import date
from unittest.mock import MagicMock, patch

import pytest
import responses

from importer import Importer
from importer.findings import (
    SERVER_SIDE_ENGAGEMENT_END_DATE,
    import_findings_server_side,
)
from models.common import ReimportConditions, SeverityLevel
from models.exceptions import ConfigurationError
from models.scan import Scan
from tests.unit.importer.test_findings_payload import make_config, run_import

API_URL = "https://defectdojo.example.test"
CONTEXT_ENDPOINTS = ("/api/v2/product_types/", "/api/v2/products/", "/api/v2/engagements/")
IMPORT_RESPONSE = {
    "test_id": 31,
    "engagement_id": 21,
    "product_id": 11,
    "product_type_id": 1,
    "statistics": {"after": {}},
}


def multipart_fields(body: bytes) -> dict:
    """Return the non-file form fields of a multipart body (repeated names become lists)."""
    fields: dict = {}
    pattern = re.compile(rb'name="([^"]+)"\r\n\r\n(.*?)\r\n--', re.S)
    for name, value in pattern.findall(body):
        key, text = name.decode(), value.decode()
        if key in fields:
            existing = fields[key]
            fields[key] = existing + [text] if isinstance(existing, list) else [existing, text]
        else:
            fields[key] = text
    return fields


def base_args(report) -> list[str]:
    return [
        "--api-url",
        API_URL,
        "--api-key",
        "key",
        "--product-name",
        "Renamed App",
        "--product-type-name",
        "Org",
        "--engagement-name",
        "CI",
        "--test-type-name",
        "Snyk Scan",
        "--test-name",
        "snyk",
        "--build-id",
        "b-1",
        "--commit-hash",
        "abc123",
        "--branch-tag",
        "main",
        "--scm-uri",
        "https://git.example.test/app",
        "-f",
        str(report),
    ]


@pytest.fixture(name="report")
def fixture_report(tmp_path):
    path = tmp_path / "report.json"
    path.write_text("{}")
    return path


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch):
    """Ignore DD_* variables and dotenv files from the developer's environment."""
    monkeypatch.setattr("config.env", {})


class TestServerSideContextEndToEnd:
    @responses.activate
    def test_no_context_requests_and_names_in_payload(self, report, caplog):
        responses.add(
            responses.POST,
            f"{API_URL}/api/v2/reimport-scan/",
            json=IMPORT_RESPONSE,
            status=201,
        )
        with caplog.at_level(logging.INFO, logger="defectdojo_importer"):
            Importer.run([*base_args(report), "--server-side-context"])

        # Exactly one request, and nothing touched product types / products / engagements.
        assert len(responses.calls) == 1
        for call in responses.calls:
            assert not any(ep in call.request.url for ep in CONTEXT_ENDPOINTS)
        request = responses.calls[0].request
        assert request.method == "POST"
        assert request.url == f"{API_URL}/api/v2/reimport-scan/"

        fields = multipart_fields(request.body)
        assert fields["auto_create_context"] == "True"
        assert fields["product_type_name"] == "Org"
        assert fields["product_name"] == "Renamed App"
        assert fields["engagement_name"] == "CI"
        assert fields["test_title"] == "snyk"
        assert fields["scan_type"] == "Snyk Scan"
        assert fields["engagement_end_date"] == SERVER_SIDE_ENGAGEMENT_END_DATE
        assert fields["build_id"] == "b-1"
        assert fields["commit_hash"] == "abc123"
        assert fields["branch_tag"] == "main"
        assert fields["source_code_management_uri"] == "https://git.example.test/app"
        assert fields["minimum_severity"] == "Info"
        assert fields["close_old_findings"] == "True"
        assert fields["push_to_jira"] == "False"
        assert "engagement" not in fields
        assert "test" not in fields
        assert b'name="file"' in request.body

        # Summary uses the ids from the import response.
        assert "test_id=31, engagement_id=21, product_id=11" in caplog.text
        # No "before" statistics: the server created a new test, so don't say "re-imported".
        assert "Scan report imported successfully into a new test" in caplog.text
        assert "re-imported" not in caplog.text

    @pytest.mark.parametrize("condition", ["branch", "commit", "build", "pull_request"])
    def test_reimport_condition_fails_fast(self, report, caplog, condition):
        with responses.RequestsMock() as rsps:  # any HTTP request would fail the test
            with caplog.at_level(logging.ERROR, logger="defectdojo_importer"):
                with pytest.raises(SystemExit) as exc_info:
                    Importer.run(
                        [
                            *base_args(report),
                            "--server-side-context",
                            "--reimport",
                            "--reimport-condition",
                            condition,
                        ]
                    )
            assert not rsps.calls
        assert exc_info.value.code == 1
        errors = [r.getMessage() for r in caplog.records if r.levelno == logging.ERROR]
        assert len(errors) == 1
        assert f"--reimport-condition {condition} cannot be used with --server-side-context" in (
            errors[0]
        )
        assert "\n" not in errors[0]

    @responses.activate
    def test_default_reimport_condition_allowed(self, report):
        responses.add(
            responses.POST, f"{API_URL}/api/v2/reimport-scan/", json=IMPORT_RESPONSE, status=201
        )
        Importer.run(
            [
                *base_args(report),
                "--server-side-context",
                "--reimport",
                "--reimport-condition",
                "default",
            ]
        )
        assert len(responses.calls) == 1

    @responses.activate
    def test_env_var_enables_mode(self, report, monkeypatch):
        monkeypatch.setattr("config.env", {"DD_SERVER_SIDE_CONTEXT": "true"})
        responses.add(
            responses.POST, f"{API_URL}/api/v2/reimport-scan/", json=IMPORT_RESPONSE, status=201
        )
        Importer.run(base_args(report))
        assert [c.request.url for c in responses.calls] == [f"{API_URL}/api/v2/reimport-scan/"]

    def test_invalid_env_value_rejected(self, report, monkeypatch, caplog):
        monkeypatch.setattr("config.env", {"DD_SERVER_SIDE_CONTEXT": "maybe"})
        with caplog.at_level(logging.ERROR, logger="defectdojo_importer"):
            with pytest.raises(SystemExit) as exc_info:
                Importer.run(base_args(report))
        assert exc_info.value.code == 1
        assert "Invalid boolean value for server_side_context" in caplog.text

    @responses.activate
    def test_mode_off_still_resolves_context_client_side(self, report):
        """Default behaviour is unchanged: the importer looks the context up itself."""
        responses.add(
            responses.GET,
            f"{API_URL}/api/v2/product_types/",
            json={"count": 1, "next": None, "results": [{"id": 1, "name": "Org"}]},
        )
        responses.add(
            responses.GET,
            f"{API_URL}/api/v2/products/",
            json={"count": 1, "next": None, "results": [{"id": 11, "name": "Renamed App"}]},
        )
        responses.add(
            responses.GET,
            f"{API_URL}/api/v2/engagements/",
            json={"count": 1, "next": None, "results": [{"id": 21, "name": "CI"}]},
        )
        responses.add(
            responses.GET,
            f"{API_URL}/api/v2/test_types/",
            json={"count": 1, "next": None, "results": [{"id": 5, "name": "Snyk Scan"}]},
        )
        responses.add(
            responses.GET,
            f"{API_URL}/api/v2/tests/",
            json={"count": 0, "next": None, "results": []},
        )
        responses.add(
            responses.POST, f"{API_URL}/api/v2/import-scan/", json=IMPORT_RESPONSE, status=201
        )
        Importer.run(base_args(report))

        urls = [c.request.url.split("?")[0] for c in responses.calls]
        assert f"{API_URL}/api/v2/product_types/" in urls
        assert f"{API_URL}/api/v2/engagements/" in urls
        fields = multipart_fields(responses.calls[-1].request.body)
        assert fields["engagement"] == "21"
        for key in ("auto_create_context", "product_type_name", "engagement_end_date"):
            assert key not in fields

    @patch("importer.importer.import_findings")
    @patch("importer.importer.setup_test", return_value={"test_id": None})
    @patch(
        "importer.importer.setup_product_engagement",
        return_value={"product_id": 1, "engagement_id": 2},
    )
    @patch("importer.importer.import_findings_server_side")
    def test_tool_configuration_falls_back_to_client_side(
        self, mock_server_side, mock_setup, _mock_test, mock_import, report, caplog
    ):
        args = [
            *base_args(report),
            "--server-side-context",
            "--tool-configuration-name",
            "Sonar",
            "--tool-configuration-params",
            "key",
        ]
        with caplog.at_level(logging.WARNING, logger="defectdojo_importer"):
            Importer.run(args)
        mock_server_side.assert_not_called()
        mock_setup.assert_called_once()
        mock_import.assert_called_once()
        assert "--server-side-context only applies to findings imports" in caplog.text

    @patch("importer.importer.import_languages")
    @patch(
        "importer.importer.setup_product_engagement",
        return_value={"product_id": 1, "engagement_id": 2},
    )
    @patch("importer.importer.import_findings_server_side")
    def test_languages_keeps_client_side_flow(
        self, mock_server_side, mock_setup, mock_languages, report, caplog
    ):
        with caplog.at_level(logging.WARNING, logger="defectdojo_importer"):
            Importer.run([*base_args(report), "--server-side-context", "-t", "languages"])
        mock_server_side.assert_not_called()
        mock_setup.assert_called_once()
        assert mock_languages.call_args.args[2] == 1
        assert "--server-side-context only applies to findings imports" in caplog.text

    @patch("importer.importer.integration_findings")
    @patch(
        "importer.importer.setup_product_engagement",
        return_value={"product_id": 1, "engagement_id": 2},
    )
    @patch("importer.importer.import_findings_server_side")
    def test_dtrack_integration_keeps_client_side_flow(
        self, mock_server_side, mock_setup, mock_integration, report, caplog
    ):
        args = [
            "integration",
            "dtrack",
            *[a for a in base_args(report) if a not in ("-f", str(report))],
            "--server-side-context",
            "--dtrack-api-url",
            "https://dtrack.example.test",
            "--dtrack-api-key",
            "dtkey",
            "--dtrack-project-name",
            "app",
            "--dtrack-project-version",
            "main",
        ]
        with caplog.at_level(logging.WARNING, logger="defectdojo_importer"):
            Importer.run(args)
        mock_server_side.assert_not_called()
        mock_setup.assert_called_once()
        assert mock_integration.call_args.args[2] == 2
        assert mock_integration.call_args.args[3] == "dtrack"
        assert "--server-side-context only applies to findings imports" in caplog.text


def run_server_side(config) -> dict:
    defectdojo = MagicMock()
    with patch("importer.findings.utils.get_files", return_value=[]):
        import_findings_server_side(defectdojo, config, "report.json")
    assert not defectdojo.product_types.method_calls
    assert not defectdojo.products.method_calls
    assert not defectdojo.engagements.method_calls
    assert not defectdojo.tests.method_calls
    assert not defectdojo.test_types.method_calls
    defectdojo.scans.upload.assert_not_called()
    assert defectdojo.scans.reupload.call_count == 1
    return defectdojo.scans.reupload.call_args.args[0].to_dict()


class TestServerSidePayload:
    @pytest.mark.parametrize("reimport", [False, True], ids=["default", "reimport"])
    def test_reimport_payload_uses_names_only(self, reimport):
        config = make_config(
            reimport=reimport,
            server_side_context=True,
            minimum_severity=SeverityLevel.HIGH,
            close_old_findings=False,
            push_to_jira=True,
            active=True,
            verified=False,
            build_id="7",
            commit_hash="c0ffee",
            branch_tag="dev",
            scm_uri="https://scm.example.test/repo",
        )
        payload = run_server_side(config)
        assert payload == {
            "scan_type": "Snyk Scan",
            "product_name": "Product",
            "test_title": "Test",
            "engagement_name": "CI/CD Engagement",
            "push_to_jira": True,
            "active": True,
            "verified": False,
            "close_old_findings": False,
            "minimum_severity": "High",
            "tags": ["defectdojo-importer"],
            "scan_date": payload["scan_date"],
            "build_id": "7",
            "commit_hash": "c0ffee",
            "branch_tag": "dev",
            "source_code_management_uri": "https://scm.example.test/repo",
            "product_type_name": "Type",
            "auto_create_context": True,
            "engagement_end_date": "2999-12-31",
        }

    def test_ignored_settings_warning(self, caplog):
        config = make_config(
            server_side_context=True,
            critical_product=True,
            product_platform="web",
        )
        with caplog.at_level(logging.WARNING, logger="defectdojo_importer"):
            payload = run_server_side(config)
        warnings = [r for r in caplog.records if "Server-side context mode" in r.getMessage()]
        assert len(warnings) == 1
        message = warnings[0].getMessage()
        assert message == (
            "Server-side context mode: ignoring --critical-product, --product-platform "
            "(DefectDojo creates the product type/product with its own defaults and does not "
            "accept these settings on import)."
        )
        assert "platform" not in payload

    @pytest.mark.parametrize(
        "condition",
        [c for c in ReimportConditions if c != ReimportConditions.DEFAULT],
        ids=lambda c: c.value,
    )
    def test_reimport_condition_raises(self, condition):
        config = make_config(server_side_context=True, reimport=True, reimport_condition=condition)
        defectdojo = MagicMock()
        with pytest.raises(ConfigurationError) as exc_info:
            import_findings_server_side(defectdojo, config, "report.json")
        message = str(exc_info.value)
        assert "matches the test only by engagement name, test title and scan type" in message
        assert "may close each other's findings" in message
        assert "--engagement-name or --test-name" in message
        assert not defectdojo.mock_calls

    @pytest.mark.parametrize("reimport", [False, True])
    def test_default_condition_does_not_raise(self, reimport):
        run_server_side(
            make_config(
                server_side_context=True,
                reimport=reimport,
                reimport_condition=ReimportConditions.DEFAULT,
            )
        )

    def test_condition_ignored_without_reimport(self):
        """Without --reimport the condition is never applied, so it is not an error."""
        run_server_side(
            make_config(
                server_side_context=True,
                reimport=False,
                reimport_condition=ReimportConditions.BRANCH,
            )
        )

    def test_no_warning_without_client_side_settings(self, caplog):
        with caplog.at_level(logging.WARNING, logger="defectdojo_importer"):
            run_server_side(make_config(server_side_context=True))
        assert "Server-side context mode" not in caplog.text


class TestModeOffPayloadUnchanged:
    @pytest.mark.parametrize("test_id", [None, 11], ids=["import", "reimport"])
    def test_client_side_payload_keys_unchanged(self, test_id):
        payload = run_import(make_config(build_id="7"), test_id=test_id)
        expected = {
            "scan_type": "Snyk Scan",
            "product_name": "Product",
            "test_title": "Test",
            "engagement": 3,
            "engagement_name": "CI/CD Engagement",
            "push_to_jira": False,
            "close_old_findings": True,
            "minimum_severity": "Info",
            "tags": ["defectdojo-importer"],
            "scan_date": payload["scan_date"],
            "build_id": "7",
        }
        if test_id is not None:
            expected["test"] = test_id
        assert payload == expected

    def test_scan_model_serialization_unchanged(self):
        scan = Scan("Snyk Scan", "P", "T", 1, "E", test=2)
        assert json.loads(scan.to_json()) == {
            "scan_type": "Snyk Scan",
            "product_name": "P",
            "test_title": "T",
            "engagement": 1,
            "engagement_name": "E",
            "test": 2,
            "push_to_jira": False,
            "close_old_findings": True,
            "minimum_severity": "Info",
            "tags": ["defectdojo-importer"],
            "scan_date": scan.scan_date,
        }
        assert date.fromisoformat(scan.scan_date)
