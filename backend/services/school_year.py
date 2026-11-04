"""School year helpers (the Senegalese school year is counted from September)."""
import datetime
from typing import Optional


def school_year(today: Optional[datetime.date] = None) -> str:
    """Oct 2026 -> '2026 - 2027', May 2027 -> '2026 - 2027'."""
    today = today or datetime.date.today()
    start = today.year if today.month >= 9 else today.year - 1
    return f"{start} - {start + 1}"


def start_year(year_label: str) -> int:
    return int(year_label.split("-")[0].strip())
