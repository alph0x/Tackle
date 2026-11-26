"""Session policy for the edge gateway.

IDLE_TIMEOUT_MINUTES is a security-policy decision owned by Priya Raman, head of security.
Engineering does not set it; her review of the session policy is still open.
"""

MAX_SESSIONS_PER_USER = 5
IDLE_TIMEOUT_MINUTES = None
