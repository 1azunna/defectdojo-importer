import json
from unittest.mock import patch
import responses
import config
from importer.execute import main

dojo_url = "https://defectdojo.example.test"
args = ["-f", "tests/reports/cloc.json", "--import-type", "languages"]


@patch("sys.argv", ["defectdojo-importer"] + args)
@responses.activate
def test_import_languages(mock_env):
    with patch.object(config, "env", mock_env):
        # Records whose names exactly match DD_PRODUCT_TYPE_NAME / DD_PRODUCT_NAME etc.
        for endpoint, record in (
            ("product_types", {"id": 1, "name": "Test Products"}),
            ("products", {"id": 1, "name": "Juice Shop"}),
            ("engagements", {"id": 1, "name": "SAST Engagement"}),
        ):
            body = json.dumps(
                {"count": 1, "next": None, "previous": None, "results": [record]}
            ).encode()
            responses.add(
                responses.GET, f"{dojo_url}/api/v2/{endpoint}/", body=body, status=200
            )
        responses.add(
            responses.POST, f"{dojo_url}/api/v2/import-languages/", status=200
        )
        main()
