import logging
from asyncio import timeout
from collections.abc import Mapping
from time import monotonic

import httpx2

logger = logging.getLogger(__name__)


class RequestService:
    """Send outbound requests and log body structure without logging values."""

    def __init__(self, client: httpx2.AsyncClient, timeout_seconds: float = 5) -> None:
        self.client = client
        self.timeout_seconds = timeout_seconds

    async def post_form(
        self,
        url: str,
        *,
        operation: str,
        fields: Mapping[str, str],
        headers: Mapping[str, str],
        response_fields: tuple[str, ...] = (),
    ) -> httpx2.Response:
        started = monotonic()
        details = {
            "operation": operation,
            "method": "POST",
            "url": url,
            "request_body": {
                name: "********" if name.casefold() == "password" else "[REDACTED]"
                for name in fields
            },
        }
        try:
            async with timeout(self.timeout_seconds):
                response = await self.client.post(
                    url,
                    headers=headers,
                    data=fields,
                    follow_redirects=False,
                )
        except (httpx2.HTTPError, TimeoutError) as exc:
            logger.warning(
                "outbound_request_failed",
                extra={
                    **details,
                    "elapsed_ms": round((monotonic() - started) * 1000),
                    "error_type": type(exc).__name__,
                },
            )
            raise

        logger.info(
            "outbound_request_completed",
            extra={
                **details,
                "elapsed_ms": round((monotonic() - started) * 1000),
                "status_code": response.status_code,
                "response_body": summarize_response(response, response_fields),
            },
        )
        return response


def summarize_response(response: httpx2.Response, fields: tuple[str, ...]) -> dict:
    summary = {"bytes": len(response.content), "format": "redacted"}
    if not response.content or len(response.content) > 65_536:
        return summary
    try:
        body = response.json()
    except (ValueError, RecursionError):
        return summary

    summary["format"] = "json"
    if isinstance(body, dict):
        summary["fields"] = {name: "[REDACTED]" for name in fields if name in body}
        summary["other_field_count"] = len(body) - len(summary["fields"])
    return summary
