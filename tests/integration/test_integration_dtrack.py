import re
import responses
import json
import logging
import pytest
import config
from unittest.mock import patch
from importer.execute import main

dojo_url = "https://defectdojo.example.test"
dtrack_url = "https://dtrack.example.test"
mock_url = re.compile(dojo_url + "/api/v2/(?!import-scan|reimport-scan).*")
dtrack_url_property = re.compile(dtrack_url + "/api/v1/project/(.*)/property")
dtrack_url_config_property = re.compile(dtrack_url + "/api/v1/configProperty(.*)")
dtrack_args = ["integration", "dtrack", "-v"]


@patch("sys.argv", ["defectdojo-importer"] + dtrack_args)
class TestDtrackIntegration:

    @responses.activate
    def test_failed_enable_logs_one_error(self, mock_env, caplog):
        with patch.object(config, "env", mock_env), patch(
            "sys.argv", ["defectdojo-importer", "integration", "dtrack"]
        ):
            record = json.dumps({"count": 1, "results": [{"id": 1, "name": "x"}]})
            responses.add(responses.GET, mock_url, body=record)
            responses.add(responses.POST, mock_url, body=json.dumps({"id": 1}))
            disabled = json.dumps(
                [
                    {
                        "groupName": "integrations",
                        "propertyName": "defectdojo.enabled",
                        "propertyValue": "false",
                    }
                ]
            )
            responses.add(
                responses.GET,
                dtrack_url + "/api/v1/configProperty",
                body=disabled,
            )
            responses.add(
                responses.POST,
                dtrack_url + "/api/v1/configProperty/aggregate",
                status=401,
            )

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
    def test_dtrack_with_existing_integration(self, mock_env):
        with patch.object(config, "env", mock_env):
            get_response = json.dumps({"count": 0, "results": []}).encode()
            create_response = json.dumps({"id": 1, "name": "Test Item"}).encode()
            dtrack_uuid_response = json.dumps(
                {"uuid": "18841bb6-8f30-47a6-9fe2-caa4336e10d5"}
            ).encode()
            dtrack_config_property_response = json.dumps(
                [
                    {
                        "groupName": "integrations",
                        "propertyName": "defectdojo.enabled",
                        "propertyValue": "true",
                        "propertyType": "BOOLEAN",
                    },
                ]
            ).encode()
            dtrack_project_property_response = json.dumps(
                [
                    {
                        "groupName": "integrations",
                        "propertyName": "defectdojo.engagementId",
                        "propertyValue": "1",
                        "propertyType": "STRING",
                    }
                ]
            ).encode()
            responses.add(responses.POST, mock_url, body=create_response, status=201)
            responses.add(responses.GET, mock_url, body=get_response, status=200)
            responses.add(
                responses.GET,
                dtrack_url_config_property,
                body=dtrack_config_property_response,
                status=200,
            )
            responses.add(
                responses.GET,
                re.compile(dtrack_url + "/api/v1/project/lookup(.*)"),
                body=dtrack_uuid_response,
                status=200,
            )
            responses.add(
                responses.GET,
                dtrack_url_property,
                body=dtrack_project_property_response,
                status=200,
            )
            responses.add(responses.POST, dtrack_url_property, status=201)
            responses.add(responses.PUT, dtrack_url_property, status=201)
            main()
