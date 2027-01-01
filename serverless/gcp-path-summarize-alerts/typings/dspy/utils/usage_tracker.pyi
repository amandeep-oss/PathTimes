from typing import Any

class UsageTracker:
    def get_total_tokens(self) -> dict[str, dict[str, Any]]: ...
