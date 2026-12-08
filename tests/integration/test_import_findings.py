import re
import json
import logging
import pytest
from unittest.mock import patch
import responses
from importer.execute import main
import config

dojo_url = "https://defectdojo.example.test"
mock_url = re.compile(dojo_url + "/api/v2/(?!import-scan|reimport-scan).*")
mock_url_except_test_type = re.compile(dojo_url + "/api/v2/(?!test_types).*")
args = ["-f", "tests/reports/eslint-report.json", "--import-type", "findings"]
# Records DefectDojo would return for the names requested via .env.sample / api_scan_args.
EXISTING_RECORDS = {
    "product_types": {"id": 1, "name": "Test Products"},
    "products": {"id": 1, "name": "Juice Shop"},
    "engagements": {"id": 1, "name": "SAST Engagement"},
    "test_types": {"id": 1, "name": "Snyk Scan"},
    # DD_TEST_NAME is empty, so the test title falls back to the test type name.
    "tests": {"id": 1, "title": "Snyk Scan"},
    "tool_configurations": {"id": 1, "name": "Sonarqube"},
    "product_api_scan_configurations": {
        "id": 1,
        "product": 1,
        "tool_configuration": 1,
        "service_key_1": "Sonar_Project-key",
        "service_key_2": "Sonar-org",
    },
}


def list_body(results):
    return json.dumps(
        {"count": len(results), "next": None, "previous": None, "results": results}
    ).encode()


def add_existing(*endpoints):
    """Mock GET list endpoints so each returns its exactly-matching existing record."""
    for endpoint in endpoints:
        responses.add(
            responses.GET,
            f"{dojo_url}/api/v2/{endpoint}/",
            body=list_body([EXISTING_RECORDS[endpoint]]),
            status=200,
        )


api_scan_args = [
    "--import-type",
    "findings",
    "--tool-configuration-name",
    "Sonarqube",
    "--tool-configuration-params",
    "Sonar_Project-key,Sonar-org",
]


@patch("sys.argv", ["defectdojo-importer"] + args)
class TestImportFindingsFromFile:
    @responses.activate
    def test_product_lookup_failure_logs_one_error(self, mock_env, caplog):
        with patch.object(config, "env", mock_env):
            record = json.dumps(
                {"count": 1, "results": [{"id": 1, "name": "Test Products"}]}
            )
            responses.add(responses.GET, dojo_url + "/api/v2/product_types/", body=record)
            responses.add(responses.GET, dojo_url + "/api/v2/products/", status=401)

            with caplog.at_level(logging.ERROR, logger="defectdojo_importer"):
                with pytest.raises(SystemExit):
                    main()

        errors = [
            log_record
            for log_record in caplog.records
            if log_record.levelno == logging.ERROR
        ]
        assert len(errors) == 1

    @responses.activate
    def test_import_existing_test_findings(self, mock_env):
        with patch.object(config, "env", mock_env):
            add_existing(
                "product_types", "products", "engagements", "test_types", "tests"
            )
            responses.add(
                responses.POST, dojo_url + "/api/v2/reimport-scan/", status=200
            )
            main()

    @responses.activate
    def test_import_new_test_findings(self, mock_env):
        with patch.object(config, "env", mock_env):
            get_response = json.dumps({"count": 0, "results": []}).encode()
            create_response = json.dumps({"id": 1, "name": "Test Type"}).encode()
            responses.add(responses.POST, mock_url, body=create_response, status=201)
            add_existing("test_types")
            responses.add(
                responses.GET, mock_url_except_test_type, body=get_response, status=200
            )
            responses.add(responses.POST, dojo_url + "/api/v2/import-scan/", status=200)
            main()

    @responses.activate
    def test_invalid_test_type(self, mock_env, caplog):
        with patch.object(config, "env", mock_env):
            create_response = json.dumps({"id": 1, "name": "Test Type"}).encode()
            get_response = json.dumps({"count": 0, "results": []}).encode()
            responses.add(responses.GET, mock_url, body=get_response, status=200)
            responses.add(responses.POST, mock_url, body=create_response, status=201)
            with pytest.raises(SystemExit) as exc_info:
                main()
            assert exc_info.value.code == 1
            assert "is not valid." in caplog.text


@patch("sys.argv", ["defectdojo-importer"] + api_scan_args)
class TestApiScanImport:
    @responses.activate
    def test_import_with_existing_configuration(self, mock_env):
        with patch.object(config, "env", mock_env):
            get_response = json.dumps({"count": 0, "results": []}).encode()
            create_response = json.dumps(
                {"id": 1, "name": "API Scan Configuration"}
            ).encode()
            responses.add(responses.POST, mock_url, body=create_response, status=201)
            responses.add(
                responses.GET,
                dojo_url + "/api/v2/product_api_scan_configurations/",
                body=get_response,
                status=200,
            )
            add_existing(
                "product_types",
                "products",
                "engagements",
                "test_types",
                "tests",
                "tool_configurations",
            )
            responses.add(
                responses.POST, dojo_url + "/api/v2/reimport-scan/", status=200
            )
            main()

    @responses.activate
    def test_import_with_new_configuration(self, mock_env):
        with patch.object(config, "env", mock_env):
            create_response = json.dumps(
                {"id": 1, "name": "API Scan Configuration"}
            ).encode()
            responses.add(responses.POST, mock_url, body=create_response, status=201)
            add_existing(*EXISTING_RECORDS)
            responses.add(
                responses.POST, dojo_url + "/api/v2/reimport-scan/", status=200
            )
            main()
