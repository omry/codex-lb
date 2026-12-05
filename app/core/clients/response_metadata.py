from __future__ import annotations

import inspect
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC
from email.utils import parsedate_to_datetime
from typing import Literal


def _header_value(headers: Mapping[str, object], name: str) -> object | None:
    get_all = getattr(headers, "get_all", None)
    if callable(get_all):
        values = get_all(name)
        return values[-1] if values else None

    getall = getattr(headers, "getall", None)
    if callable(getall):
        values = getall(name, [])
        return values[-1] if values else None

    value: object | None = None
    for key in headers:
        if not isinstance(key, str) or key.lower() != name:
            continue
        try:
            value = headers[key]
        except LookupError:
            continue
    return value


@dataclass(slots=True)
class UpstreamResponseMetadata:
    """Allowlisted response evidence owned by one upstream dispatch."""

    request_id: str | None = None
    timestamp: str | None = None
    http_status: int | None = None
    source: Literal["http_response", "websocket_handshake"] | None = None

    def reset(self) -> None:
        self.request_id = None
        self.timestamp = None
        self.http_status = None
        self.source = None

    def record(
        self,
        headers: Mapping[str, object],
        status: int | None,
        *,
        source: Literal["http_response", "websocket_handshake"] = "http_response",
    ) -> None:
        request_id = _header_value(headers, "x-request-id")
        self.request_id = request_id.strip() if isinstance(request_id, str) and request_id.strip() else None
        self.timestamp = None
        date = _header_value(headers, "date")
        if isinstance(date, str):
            try:
                parsed = parsedate_to_datetime(date)
                if parsed.tzinfo is not None:
                    self.timestamp = parsed.astimezone(UTC).isoformat().replace("+00:00", "Z")
            except (ValueError, TypeError, OverflowError):
                pass
        self.http_status = status
        self.source = source

    @classmethod
    def from_headers(
        cls,
        headers: Mapping[str, object],
        status: int | None,
        *,
        source: Literal["http_response", "websocket_handshake"] = "http_response",
    ) -> UpstreamResponseMetadata:
        result = cls()
        result.record(headers, status, source=source)
        return result

    @classmethod
    def from_websocket(cls, websocket: object, context: object | None = None) -> UpstreamResponseMetadata:
        reader = getattr(websocket, "response_header", None)
        headers: dict[str, str] = {}
        if callable(reader) and not inspect.iscoroutinefunction(reader):
            for name in ("x-request-id", "date"):
                try:
                    value = reader(name)
                except LookupError:
                    continue
                if isinstance(value, str):
                    headers[name] = value
        else:
            for source in (websocket, context):
                for response in (
                    source,
                    getattr(source, "_response", None),
                    getattr(source, "response", None),
                    getattr(source, "handshake_response", None),
                ):
                    values = getattr(response, "headers", None)
                    if values is None:
                        values = getattr(response, "response_headers", None)
                    if isinstance(values, Mapping):
                        for name in ("x-request-id", "date"):
                            value = _header_value(values, name)
                            if isinstance(value, str):
                                headers[name] = value
        return cls.from_headers(headers, 101, source="websocket_handshake")
