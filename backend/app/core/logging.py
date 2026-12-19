"""Process logging configuration and request correlation identifiers."""

import logging
import re
import sys
import uuid
from contextvars import ContextVar

_request_id: ContextVar[str] = ContextVar("ventra_request_id", default="-")
_REQUEST_ID_FORMAT = re.compile(r"^[A-Za-z0-9._:-]{8,128}$")
_CONFIGURED = False


class _RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = _request_id.get()
        return True


def configure_logging(level: str) -> None:
    """Send application logs to stdout once; uvicorn keeps its own handlers."""
    global _CONFIGURED
    app_logger = logging.getLogger("app")
    app_logger.setLevel(level)
    if _CONFIGURED:
        return
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s %(levelname)s %(name)s request_id=%(request_id)s %(message)s"
        )
    )
    handler.addFilter(_RequestIdFilter())
    app_logger.addHandler(handler)
    app_logger.propagate = False
    _CONFIGURED = True


def new_request_id(inbound: str | None) -> str:
    """Accept a well-formed inbound X-Request-ID or generate one."""
    if inbound and _REQUEST_ID_FORMAT.fullmatch(inbound):
        return inbound
    return uuid.uuid4().hex


def set_request_id(value: str) -> object:
    return _request_id.set(value)


def reset_request_id(token: object) -> None:
    _request_id.reset(token)  # type: ignore[arg-type]


def current_request_id() -> str:
    return _request_id.get()
