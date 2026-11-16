from dataclasses import dataclass

@dataclass
class Issue:
    id: int
    url: str
    issue_type: str
    severity: str
    details: str