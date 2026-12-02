"""Deterministic keyword classification of error messages into coarse categories."""
from __future__ import annotations

import re

_DB = re.compile(r"(?i)postgres|mysql|mongo|sequelize|database|db connection|connection pool|too many connections|pool (is )?exhausted|econnrefused[^\n]*:(5432|3306|27017|1433)|could not connect to server|deadlock")
_MEM = re.compile(r"(?i)out of memory|heap|\boom\b|enomem|allocation failed")
_AUTH = re.compile(r"(?i)unauthorized|invalid (token|credentials|password|signature)|authentication ?(error|failed)|jwt|forbidden|login failed|token signature")
_LAT = re.compile(r"(?i)timed out|timeout|slow query|upstream|latency|deadline exceeded")


def classify(text: str) -> str:
    if _DB.search(text):
        return "db"
    if _MEM.search(text):
        return "memory"
    if _AUTH.search(text):
        return "auth"
    if _LAT.search(text):
        return "latency"
    return "other"
