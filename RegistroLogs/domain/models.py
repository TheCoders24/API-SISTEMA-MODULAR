<<<<<<< HEAD
from datetime import datetime
=======
from datetime import datetime, timezone
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0

class  BadAttempt:
    def __init__(self, ip: str, route: str, attempts: int = 0, window_expires_at: datetime = None):
        self.ip = ip
        self.route = route
        self.attempts = attempts
<<<<<<< HEAD
        self.window_expires_at = window_expires_at or datetime.utcnow()
=======
        self.window_expires_at = window_expires_at or datetime.now(timezone.utc).replace(tzinfo=None)
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0


class BlockedIP:
    def __init__(self, ip: str, blocked_until: datetime, reason: str = ""):
        self.ip = ip
        self.blocked_util = blocked_until
        self.reason = reason

class SuspiciousLog:
    def __init__(self, ip: str, route:str, method: str, pattern: str, playload_snippet: str, created_at: datetime = None):
        self.ip = ip
        self.route = route
        self.method = method
        self.pattern = pattern
        self.playload_snippet = playload_snippet
<<<<<<< HEAD
        self.created_at = created_at = datetime.utcnow()
=======
        self.created_at = created_at = datetime.now(timezone.utc).replace(tzinfo=None)
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
        
        