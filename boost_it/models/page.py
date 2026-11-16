from dataclasses import dataclass, field
from typing import Optional, List, Dict

@dataclass
class Page:
    id: Optional[int] = None
    url: str = ""
    status: int = 0
    title: str = ""
    meta_description: str = ""
    h1: str = ""
    canonical: str = ""
    word_count: int = 0
    size_bytes: int = 0
    ttfb_ms: int = 0
    outlinks: int = 0
    issues: str = ""
    issue_count: int = 0