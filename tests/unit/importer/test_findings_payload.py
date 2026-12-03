import logging
from unittest.mock import MagicMock, patch

import pytest

from importer.findings import (
    TOOL_CONFIGURATION_DEPRECATION_WARNING,
    import_findings,
    setup_product_engagement,
)
from models.common import ReimportConditions, SeverityLevel
from models.config import Config
from models.product import Product
from models.scan import Scan


def make_config(**overrides) -> Config:
    values = dict(
        api_url="https://defectdojo.example.test",
        api_key="key",
        product_name="Product",
        product_type_name="Type",
        critical_product=False,
        product_platform=None,
        engagement_name="CI/CD Engagement",
        test_name="Test",
        test_type_name="Snyk Scan",
        tool_configuration_name=None,
        tool_configuration_params=None,
        static_tool=False,
        dynamic_tool=False,
        minimum_severity=SeverityLevel.INFO,
        push_to_jira=False,
        close_old_findings=True,
        build_id=None,
        commit_hash=None,
        branch_tag=None,
        scm_uri=None,
        reimport=False,
        reimport_condition=ReimportConditions.DEFAULT,
        debug=False,
        dtrack_api_url=None,
        dtrack_api_key=None,
        dtrack_project_name=None,
        dtrack_project_version=None,
        dtrack_reimport=False,
        dtrack_reactivate=False,
    )
    values.update(overrides)
    return Config(**values)


def run_import(config: Config, test_id=None, api_scan_configuration_id=None) -> dict:
    """Run import_findings with a mocked DefectDojo client; return the uploaded payload."""
    defectdojo = MagicMock()
    defectdojo.tool_configurations.get.return_value = 7
    defectdojo.product_api_scan_configuration.get_or_create.return_value = api_scan_configuration_id
    with patch("importer.findings.utils.get_files", return_value=[]):
        import_findings(
            defectdojo,
            config,
            "report.json",
            {"test_id": test_id},
            {"engagement_id": 3, "product_id": 2},
        )
    method = defectdojo.scans.upload if test_id is None else defectdojo.scans.reupload
    assert method.call_count == 1
    scan = method.call_args.args[0]
    assert isinstance(scan, Scan)
    return scan.to_dict()


class TestScanPayload:
    def test_scan_model_uses_api_scan_configuration_field(self):
        payload = Scan("Snyk Scan", "P", "T", 1, "E", api_scan_configuration=5).to_dict()
        assert payload["api_scan_configuration"] == 5
        assert "api_scan_id" not in payload

    def test_scan_model_omits_active_verified_by_default(self):
        payload = Scan("Snyk Scan", "P", "T", 1, "E").to_dict()
        assert "active" not in payload
        assert "verified" not in payload

    @pytest.mark.parametrize("test_id", [None, 11], ids=["import", "reimport"])
    def test_payload_sends_api_scan_configuration(self, test_id):
        config = make_config(
            tool_configuration_name="Sonar",
            tool_configuration_params="project-key,org",
        )
        payload = run_import(config, test_id=test_id, api_scan_configuration_id=42)
        assert payload["api_scan_configuration"] == 42
        assert "api_scan_id" not in payload

    def test_payload_without_tool_configuration_omits_field(self):
        payload = run_import(make_config())
        assert "api_scan_configuration" not in payload
        assert "api_scan_id" not in payload

    @pytest.mark.parametrize("test_id", [None, 11])
    def test_payload_honors_minimum_severity_and_close_old_findings(self, test_id):
        config = make_config(minimum_severity=SeverityLevel.HIGH, close_old_findings=False)
        payload = run_import(config, test_id=test_id)
        assert payload["minimum_severity"] == "High"
        assert payload["close_old_findings"] is False

    def test_payload_omits_active_verified_when_unset(self):
        payload = run_import(make_config())
        assert "active" not in payload
        assert "verified" not in payload

    def test_payload_sends_active_verified_when_set(self):
        payload = run_import(make_config(active=False, verified=True))
        assert payload["active"] is False
        assert payload["verified"] is True


class TestToolConfigurationDeprecation:
    def test_deprecation_warning_logged(self, caplog):
        config = make_config(
            tool_configuration_name="Sonar",
            tool_configuration_params="project-key,org",
        )
        with caplog.at_level(logging.WARNING, logger="defectdojo_importer"):
            payload = run_import(config, api_scan_configuration_id=42)
        assert TOOL_CONFIGURATION_DEPRECATION_WARNING in caplog.text
        assert "3.6.0" in caplog.text
        assert "connectors" in caplog.text
        # feature keeps working
        assert payload["api_scan_configuration"] == 42

    def test_no_deprecation_warning_without_tool_configuration(self, caplog):
        with caplog.at_level(logging.WARNING, logger="defectdojo_importer"):
            run_import(make_config())
        assert TOOL_CONFIGURATION_DEPRECATION_WARNING not in caplog.text


class TestProductPlatform:
    def _create_product(self, config: Config) -> Product:
        defectdojo = MagicMock()
        defectdojo.product_types.get_or_create.return_value = 1
        defectdojo.products.get_or_create.return_value = 2
        defectdojo.engagements.get_or_create.return_value = 3
        result = setup_product_engagement(defectdojo, config)
        assert result == {"product_id": 2, "product_type_id": 1, "engagement_id": 3}
        return defectdojo.products.get_or_create.call_args.args[0]

    def test_platform_sent_when_configured(self):
        product = self._create_product(make_config(product_platform="web service"))
        assert product.to_dict()["platform"] == "web service"

    def test_platform_omitted_when_unset(self):
        product = self._create_product(make_config())
        assert "platform" not in product.to_dict()
