from dataclasses import dataclass

@dataclass
class ServerLog:
    id: int
    ip_address: str
    timestamp: str
    request_method: str
    request_path: str
    status_code: int
    user_agent: str