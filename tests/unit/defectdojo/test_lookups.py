"""Lookup correctness for DefectDojo get-by-name helpers (mocked HTTP)."""

import json

import pytest

from defectdojo.lookups import fetch_all_results, select_exact
from defectdojo.engagements import Engagements
from defectdojo.product_api_scan import ProductApiScan
from defectdojo.product_types import ProductTypes
from defectdojo.products import Products
from defectdojo.test_types import TestTypes
from defectdojo.tests import Tests
from defectdojo.tool_configurations import ToolConfigurations
from models.api_scan_configuration import ApiScanConfig
from models.engagement import Engagement
from models.exceptions import DefectDojoApiError
from models.product import Product, ProductType
from models.tests import Test, TestType

BASE = "https://example.com"


def page(results, next_url=None):
    return json.dumps(
        {"count": len(results), "next": next_url, "previous": None, "results": results}
    )


def set_pages(client, *pages):
    client.request.side_effect = list(pages)


class TestHelpers:
    def test_fetch_all_results_follows_next_links(self, mock_http_client):
        url = BASE + "/api/v2/things/"
        next1 = url + "?limit=25&name=x&offset=25"
        next2 = url + "?limit=25&name=x&offset=50"
        set_pages(
            mock_http_client,
            page([{"id": 1}], next1),
            page([{"id": 2}], next2),
            page([{"id": 3}]),
        )

        results = fetch_all_results(mock_http_client, url, {"name": "x"})

        assert [r["id"] for r in results] == [1, 2, 3]
        calls = mock_http_client.request.call_args_list
        assert calls[0].args == ("GET", url)
        assert calls[0].kwargs == {"params": {"name": "x"}}
        assert calls[1].args == ("GET", next1)
        assert calls[2].args == ("GET", next2)

    def test_fetch_all_results_stops_on_repeated_next(self, mock_http_client):
        url = BASE + "/api/v2/things/"
        loop = url + "?offset=25"
        set_pages(mock_http_client, page([{"id": 1}], loop), page([{"id": 2}], loop))

        results = fetch_all_results(mock_http_client, url, {})

        assert [r["id"] for r in results] == [1, 2]
        assert mock_http_client.request.call_count == 2
        mock_http_client.logger.warning.assert_called_once()

    def test_fetch_all_results_resolves_relative_next(self, mock_http_client):
        url = BASE + "/api/v2/things/"
        set_pages(
            mock_http_client,
            page([{"id": 1}], "/api/v2/things/?offset=25"),
            page([{"id": 2}], "?offset=50"),
            page([{"id": 3}]),
        )

        results = fetch_all_results(mock_http_client, url, {})

        assert [r["id"] for r in results] == [1, 2, 3]
        calls = mock_http_client.request.call_args_list
        assert calls[1].args == ("GET", url + "?offset=25")
        assert calls[2].args == ("GET", url + "?offset=50")

    @pytest.mark.parametrize(
        "next_url",
        [
            "https://evil.example.net/api/v2/things/?offset=25",
            "//evil.example.net/api/v2/things/?offset=25",
            "https://example.com:8443/api/v2/things/?offset=25",
            "http://example.com:80/api/v2/things/?offset=25",
        ],
    )
    def test_fetch_all_results_rejects_cross_origin_next(
        self, mock_http_client, next_url
    ):
        set_pages(mock_http_client, page([{"id": 1}], next_url))

        with pytest.raises(DefectDojoApiError):
            fetch_all_results(mock_http_client, BASE + "/api/v2/things/", {})
        assert mock_http_client.request.call_count == 1

    def test_fetch_all_results_upgrades_scheme_downgrade(self, mock_http_client):
        url = BASE + "/api/v2/things/"
        set_pages(
            mock_http_client,
            page([{"id": 1}], "http://example.com/api/v2/things/?offset=25"),
            page([{"id": 2}]),
        )

        results = fetch_all_results(mock_http_client, url, {})

        assert [r["id"] for r in results] == [1, 2]
        assert mock_http_client.request.call_args_list[1].args == (
            "GET",
            url + "?offset=25",
        )

    @pytest.mark.parametrize(
        "next_url",
        [
            "ftp://example.com/api/v2/things/?offset=25",
            "ws://example.com/api/v2/things/?offset=25",
            "wss://example.com/api/v2/things/?offset=25",
        ],
    )
    def test_fetch_all_results_rejects_other_scheme_changes(
        self, mock_http_client, next_url
    ):
        set_pages(mock_http_client, page([{"id": 1}], next_url))

        with pytest.raises(DefectDojoApiError, match="unexpected scheme"):
            fetch_all_results(mock_http_client, BASE + "/api/v2/things/", {})
        assert mock_http_client.request.call_count == 1

    def test_fetch_all_results_rejects_http_to_https_change(self, mock_http_client):
        url = "http://example.com/api/v2/things/"
        set_pages(
            mock_http_client,
            page([{"id": 1}], "https://example.com/api/v2/things/?offset=25"),
        )

        with pytest.raises(DefectDojoApiError, match="unexpected scheme"):
            fetch_all_results(mock_http_client, url, {})

    @pytest.mark.parametrize(
        "next_value",
        [
            123,
            ["https://example.com/api/v2/things/?offset=25"],
            {"href": "https://example.com/"},
            "https://example.com:notaport/api/v2/things/?offset=25",
            "https://example.com:99999/api/v2/things/?offset=25",
            "https://[::1/api/v2/things/?offset=25",
        ],
    )
    def test_fetch_all_results_rejects_malformed_next(
        self, mock_http_client, next_value
    ):
        set_pages(mock_http_client, page([{"id": 1}], next_value))

        with pytest.raises(DefectDojoApiError):
            fetch_all_results(mock_http_client, BASE + "/api/v2/things/", {})
        assert mock_http_client.request.call_count == 1

    @pytest.mark.parametrize(
        "next_url",
        [
            "https://attacker@example.com/api/v2/things/?offset=25",
            "https://user:pass@example.com/api/v2/things/?offset=25",
        ],
    )
    def test_fetch_all_results_rejects_userinfo_change(
        self, mock_http_client, next_url
    ):
        set_pages(mock_http_client, page([{"id": 1}], next_url))

        with pytest.raises(DefectDojoApiError):
            fetch_all_results(mock_http_client, BASE + "/api/v2/things/", {})
        assert mock_http_client.request.call_count == 1

    @pytest.mark.parametrize(
        "next_url",
        [
            BASE + "/api/v2/things/?name=x&product=1",
            BASE + "/api/v2/things/?product=1&name=x&offset=0",
            "/api/v2/things/?name=x&product=1",
        ],
    )
    def test_fetch_all_results_stops_when_next_points_to_first_page(
        self, mock_http_client, next_url
    ):
        set_pages(mock_http_client, page([{"id": 1}], next_url))

        results = fetch_all_results(
            mock_http_client, BASE + "/api/v2/things/", {"name": "x", "product": 1}
        )

        assert [r["id"] for r in results] == [1]
        assert mock_http_client.request.call_count == 1
        mock_http_client.logger.warning.assert_called_once()

    def test_fetch_all_results_accepts_explicit_default_port(self, mock_http_client):
        url = BASE + "/api/v2/things/"
        set_pages(
            mock_http_client,
            page([{"id": 1}], "https://example.com:443/api/v2/things/?offset=25"),
            page([{"id": 2}]),
        )

        assert [r["id"] for r in fetch_all_results(mock_http_client, url, {})] == [1, 2]

    @pytest.mark.parametrize(
        "body",
        [
            json.dumps([{"id": 1}]),
            json.dumps({"count": 0}),
            json.dumps({"results": None}),
            json.dumps({"detail": "Not found."}),
        ],
    )
    def test_fetch_all_results_rejects_malformed_page(self, mock_http_client, body):
        set_pages(mock_http_client, body)

        with pytest.raises(DefectDojoApiError):
            fetch_all_results(mock_http_client, BASE + "/api/v2/things/", {})

    def test_fetch_all_results_rejects_malformed_later_page(self, mock_http_client):
        set_pages(
            mock_http_client,
            page([{"id": 1}], BASE + "/api/v2/things/?offset=25"),
            json.dumps({"oops": True}),
        )

        with pytest.raises(DefectDojoApiError):
            fetch_all_results(mock_http_client, BASE + "/api/v2/things/", {})

    def test_fetch_all_results_stops_at_page_cap(self, mock_http_client, mocker):
        mocker.patch("defectdojo.lookups.MAX_PAGES", 3)
        url = BASE + "/api/v2/things/"
        set_pages(
            mock_http_client,
            *(page([{"id": i}], f"{url}?offset={i * 25}") for i in range(1, 10)),
        )

        results = fetch_all_results(mock_http_client, url, {})

        assert [r["id"] for r in results] == [1, 2, 3]
        assert mock_http_client.request.call_count == 3
        mock_http_client.logger.warning.assert_called_once()

    def test_lookup_with_malformed_response_does_not_create(self, mock_http_client):
        set_pages(mock_http_client, json.dumps({"detail": "Not found."}))

        with pytest.raises(DefectDojoApiError):
            Products(mock_http_client).get_or_create(Product("Juice Shop", 1))
        assert mock_http_client.request.call_count == 1

    def test_select_exact_warns_and_picks_highest_id_on_ties(self, mock_http_client):
        logger = mock_http_client.logger
        results = [
            {"id": 4, "name": "A"},
            {"id": 9, "name": "A"},
            {"id": 50, "name": "AB"},
        ]

        assert select_exact(results, {"name": "A"}, logger, "thing")["id"] == 9
        logger.warning.assert_called_once()

    def test_select_exact_no_match(self, mock_http_client):
        assert (
            select_exact(
                [{"id": 1, "name": "a"}], {"name": "A"}, mock_http_client.logger, "x"
            )
            is None
        )


class TestProducts:
    def test_get_failure_logs_without_exception_info(self, mock_http_client):
        mock_http_client.request.side_effect = RuntimeError("request failed")

        with pytest.raises(RuntimeError):
            Products(mock_http_client).get(Product("Juice Shop", 1))

        mock_http_client.logger.error.assert_not_called()
        mock_http_client.logger.debug.assert_called_once()

    @pytest.mark.parametrize(
        "results",
        [
            [{"id": 1, "name": "Juice Shop"}, {"id": 2, "name": "Juice Shop API"}],
            [{"id": 2, "name": "Juice Shop"}, {"id": 1, "name": "Juice Shop API"}],
            [{"id": 1, "name": "Juice Shop API"}, {"id": 2, "name": "Juice Shop"}],
            [{"id": 2, "name": "Juice Shop API"}, {"id": 1, "name": "Juice Shop"}],
        ],
    )
    def test_exact_name_wins_regardless_of_id_order(self, mock_http_client, results):
        set_pages(mock_http_client, page(results))
        expected = next(r["id"] for r in results if r["name"] == "Juice Shop")

        assert Products(mock_http_client).get(Product("Juice Shop", 1)) == expected
        call = mock_http_client.request.call_args_list[0]
        assert call.kwargs["params"] == {"name_exact": "Juice Shop"}

    def test_case_sensitive_compare_after_iexact(self, mock_http_client):
        set_pages(mock_http_client, page([{"id": 7, "name": "juice shop"}]))

        assert Products(mock_http_client).get(Product("Juice Shop", 1)) is None

    def test_match_on_second_page(self, mock_http_client):
        next_url = BASE + "/api/v2/products/?limit=25&name_exact=Juice+Shop&offset=25"
        set_pages(
            mock_http_client,
            page([{"id": i, "name": "juice shop"} for i in range(1, 26)], next_url),
            page([{"id": 99, "name": "Juice Shop"}]),
        )

        assert Products(mock_http_client).get(Product("Juice Shop", 1)) == 99

    def test_no_match_creates(self, mock_http_client):
        set_pages(
            mock_http_client, page([]), json.dumps({"id": 42, "name": "Juice Shop"})
        )

        assert Products(mock_http_client).get_or_create(Product("Juice Shop", 1)) == 42
        post = mock_http_client.request.call_args_list[1]
        assert post.args == ("POST", BASE + "/api/v2/products/")

    def test_create_failure_raises(self, mock_http_client):
        set_pages(mock_http_client, json.dumps({"name": ["already exists"]}))

        with pytest.raises(DefectDojoApiError):
            Products(mock_http_client).create(Product("Juice Shop", 1))

    def test_create_invalid_json_raises(self, mock_http_client):
        set_pages(mock_http_client, "<html>oops</html>")

        with pytest.raises(DefectDojoApiError):
            Products(mock_http_client).create(Product("Juice Shop", 1))

        mock_http_client.logger.error.assert_not_called()
        mock_http_client.logger.debug.assert_called_once()


def fuzzy_then_exact(key, wanted, decoy):
    """Page 1 holds a fuzzy decoy with a higher id; page 2 holds the exact match."""
    return (
        page([{"id": 100, key: decoy}], BASE + "/next?offset=25"),
        page([{"id": 5, key: wanted}]),
    )


class TestOtherLookups:
    def test_product_types(self, mock_http_client):
        set_pages(mock_http_client, *fuzzy_then_exact("name", "Web", "Web Apps"))
        assert ProductTypes(mock_http_client).get(ProductType("Web")) == 5

    def test_product_types_no_match_creates(self, mock_http_client):
        set_pages(
            mock_http_client,
            page([{"id": 1, "name": "Web Apps"}]),
            json.dumps({"id": 8}),
        )
        assert ProductTypes(mock_http_client).get_or_create(ProductType("Web")) == 8

    def test_engagements(self, mock_http_client):
        set_pages(mock_http_client, *fuzzy_then_exact("name", "CI", "CI/CD Engagement"))
        assert Engagements(mock_http_client).get(Engagement("CI", 1)) == 5

    def test_engagements_no_match(self, mock_http_client):
        set_pages(mock_http_client, page([{"id": 1, "name": "CI/CD Engagement"}]))
        assert Engagements(mock_http_client).get(Engagement("CI", 1)) is None

    def test_tests(self, mock_http_client):
        set_pages(mock_http_client, *fuzzy_then_exact("title", "ZAP", "ZAP Baseline"))
        assert Tests(mock_http_client).get(Test("ZAP", 1, 2)) == 5

    def test_tests_no_match(self, mock_http_client):
        set_pages(mock_http_client, page([{"id": 1, "title": "ZAP Baseline"}]))
        assert Tests(mock_http_client).get(Test("ZAP", 1, 2)) is None

    def test_test_types(self, mock_http_client):
        set_pages(
            mock_http_client, *fuzzy_then_exact("name", "ZAP Scan", "ZAP Scan Detailed")
        )
        assert TestTypes(mock_http_client).get(TestType("ZAP Scan")) == 5

    def test_tool_configurations(self, mock_http_client):
        set_pages(
            mock_http_client, *fuzzy_then_exact("name", "SonarQube", "SonarQube Prod")
        )
        assert ToolConfigurations(mock_http_client).get("SonarQube") == 5

    def test_tool_configurations_no_match(self, mock_http_client):
        set_pages(mock_http_client, page([{"id": 1, "name": "SonarQube Prod"}]))
        assert ToolConfigurations(mock_http_client).get("SonarQube") is None

    def test_product_api_scan(self, mock_http_client):
        other = {
            "id": 100,
            "product": 1,
            "tool_configuration": 2,
            "service_key_1": "proj-b",
        }
        wanted = {
            "id": 5,
            "product": 1,
            "tool_configuration": 2,
            "service_key_1": "proj",
        }
        set_pages(
            mock_http_client, page([other], BASE + "/next?offset=25"), page([wanted])
        )

        config = ApiScanConfig(1, 2, service_key_1="proj")
        assert ProductApiScan(mock_http_client).get(config) == 5

    def test_product_api_scan_no_match_creates(self, mock_http_client):
        set_pages(mock_http_client, page([]), json.dumps({"id": 11}))
        assert ProductApiScan(mock_http_client).get_or_create(ApiScanConfig(1, 2)) == 11
