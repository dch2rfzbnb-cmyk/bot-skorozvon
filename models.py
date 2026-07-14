from dataclasses import dataclass
from typing import Optional


@dataclass
class Call:
    id: int
    phone: str
    contact_name: str
    call_project_id: str
    call_project_title: str
    result_name: Optional[str]
    started_at_utc: str
    duration_sec: int
    recording_url: Optional[str]
    operator_comment: Optional[str] = None
