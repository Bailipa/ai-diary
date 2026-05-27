"""CS career stage management — tracking and configuration."""

from datetime import date, datetime
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class CareerProfile:
    career_start_date: Optional[date] = None
    current_stage: str = "auto"
    current_role: str = ""
    target_role: str = ""
    preferred_track: str = ""
    last_career_check: Optional[date] = None
    check_count: int = 0

    def years_of_experience(self, today: Optional[date] = None) -> float:
        if not self.career_start_date:
            return 0
        today = today or date.today()
        return (today - self.career_start_date).days / 365.25


DEFAULT_CAREER_CONFIG = {
    "enabled": True,
    "career_start_date": "",
    "current_stage": "auto",
    "current_role": "",
    "target_role": "",
    "preferred_track": "",
    "career_check_frequency": 4,
    "goal_check_frequency": 10,
    "weekly_review_day": 7,
}
