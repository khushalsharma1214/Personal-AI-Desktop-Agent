"""Safe read-only system status tool."""
from __future__ import annotations

import platform
from datetime import datetime
from typing import Any, Dict

from backend.security.policy import SecurityPolicy


def get_system_status(policy: SecurityPolicy) -> Dict[str, Any]:
    now = datetime.now().astimezone()
    return {
        "status": "ok",
        "local_time": now.strftime("%I:%M %p"),
        "local_date": now.strftime("%A, %B %d, %Y"),
        "timezone": str(now.tzinfo),
        "os": f"{platform.system()} {platform.release()}",
        "python_version": platform.python_version(),
        "approved_dir_count": len(policy.get_approved_dirs()),
        "message": f"It is {now.strftime('%I:%M %p')} on {now.strftime('%A, %B %d, %Y')}. Running {platform.system()} {platform.release()}.",
    }
