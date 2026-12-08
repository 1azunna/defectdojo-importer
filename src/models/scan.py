import json
from datetime import date
from dataclasses import dataclass, field, asdict
from .common import SeverityLevel


@dataclass
class Scan:
    scan_type: str
    product_name: str
    test_title: str
    # None in server-side context mode: DefectDojo resolves the engagement by name.
    engagement: int | None
    engagement_name: str
    test: int | None = None
    push_to_jira: bool = False
    # active/verified are only sent when explicitly configured; otherwise
    # DefectDojo applies its own defaults.
    active: bool | None = None
    verified: bool | None = None
    api_scan_configuration: int | None = None
    close_old_findings: bool = True
    minimum_severity: SeverityLevel = SeverityLevel.INFO
    tags: list[str] = field(default_factory=lambda: ["defectdojo-importer"])
    scan_date: str = date.today().isoformat()
    build_id: str | None = None
    commit_hash: str | None = None
    branch_tag: str | None = None
    source_code_management_uri: str | None = None
    # Server-side context mode only (omitted from the payload when None).
    product_type_name: str | None = None
    auto_create_context: bool | None = None
    engagement_end_date: str | None = None

    def to_dict(self):
        result = {}
        for key, value in asdict(self).items():
            if value is not None:
                if key == "minimum_severity":
                    result[key] = value.value
                else:
                    result[key] = value
        return result

    def to_json(self):
        return json.dumps(self.to_dict())
