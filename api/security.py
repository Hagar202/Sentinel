"""Who may do what: login with ADMIN_TOKEN, a rate limit for the LLM endpoints, and safe file serving."""
import secrets
import time
from collections import deque
from pathlib import PureWindowsPath
from threading import Lock

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from sentinel import config

MIN_TOKEN_LENGTH = 16
bearer = HTTPBearer(auto_error=False, description="The ADMIN_TOKEN from .env")

llm_calls = deque()     # times of the last calls to LLM endpoints (one limit for everybody: they share one LLM quota)
lock = Lock()


def token_ready():
    return len(config.ADMIN_TOKEN) >= MIN_TOKEN_LENGTH


def is_admin(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    """True if the request has the right token. For pages that everybody may open."""
    if credentials is None or not token_ready():
        return False
    return secrets.compare_digest(credentials.credentials.encode(), config.ADMIN_TOKEN.encode())


def need_login(admin: bool = Depends(is_admin)):
    """For every endpoint that changes something."""
    if not token_ready():      # closed by default: a forgotten setting must not open the app to everybody
        raise HTTPException(503, f"Login is not set up: put an ADMIN_TOKEN of at least {MIN_TOKEN_LENGTH} characters in .env")
    if not admin:
        raise HTTPException(401, "Wrong or missing admin token", headers={"WWW-Authenticate": "Bearer"})


def need_login_and_quota(_: None = Depends(need_login)):
    """For every endpoint that can call the LLM: login first, then at most LLM_RATE_LIMIT calls per minute."""
    now = time.monotonic()
    with lock:
        while llm_calls and now - llm_calls[0] >= 60:
            llm_calls.popleft()
        if len(llm_calls) >= config.LLM_RATE_LIMIT:
            wait = int(60 - (now - llm_calls[0])) + 1 if llm_calls else 60
            raise HTTPException(429, f"Too many agent runs: try again in {wait} seconds", headers={"Retry-After": str(wait)})
        llm_calls.append(now)


def file_inside(folder, path):
    """The file `path` inside `folder`, or None. Nothing outside the folder is ever returned."""
    parts = PureWindowsPath(path)      # understands both / and \ on every system
    if parts.drive or parts.root or ".." in parts.parts or ":" in path or "\0" in path:
        return None                    # checked on the text first: opening \\server\share would already contact that server
    folder = folder.resolve()
    file = (folder / path).resolve()   # the real path, after following links
    return file if file.is_relative_to(folder) and file.is_file() else None
