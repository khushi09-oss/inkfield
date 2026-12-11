"""Gemini, over plain HTTPS with the standard library. Implements `FieldFinder`.

The key goes only in a request header and is never logged. Redirects are not followed, so the
key cannot be sent to another site. Errors never include the document text or the answer.
"""

import http.client
import json
import logging
import urllib.error
import urllib.request
from decimal import Decimal
from typing import Any

from inkfield.domain.ai_fields import FinderError

BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
MAX_RESPONSE_BYTES = 2_000_000

logger = logging.getLogger(__name__)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


class Gemini:
    def __init__(self, api_key: str, model: str, timeout: float, base_url: str = BASE_URL) -> None:
        self._key = api_key
        self._url = f"{base_url}/models/{model}:generateContent"
        self._timeout = timeout
        self._opener = urllib.request.build_opener(_NoRedirect)

    def find(self, prompt: str) -> object:
        body = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0},
        }
        request = urllib.request.Request(  # noqa: S310 - the address is fixed, not user input.
            self._url,
            data=json.dumps(body).encode(),
            headers={"x-goog-api-key": self._key, "content-type": "application/json"},
            method="POST",
        )
        try:
            with self._opener.open(request, timeout=self._timeout) as response:
                raw = response.read(MAX_RESPONSE_BYTES + 1)
        except urllib.error.HTTPError as error:
            logger.warning("gemini answered with status %s", error.code)
            raise FinderError(f"The AI service answered with error {error.code}.") from None
        # OSError includes timeouts; HTTPException is a reply that was cut off or garbled.
        except (urllib.error.URLError, OSError, http.client.HTTPException):
            logger.warning("gemini could not be reached")
            raise FinderError("The AI service could not be reached.") from None
        try:
            if len(raw) > MAX_RESPONSE_BYTES:
                raise ValueError
            parts = json.loads(raw)["candidates"][0]["content"]["parts"]
            text = "".join(p["text"] for p in parts if "text" in p and not p.get("thought"))
            return json.loads(text, parse_float=Decimal)  # 168.00 stays 168.00.
        except (ValueError, KeyError, IndexError, TypeError):
            logger.warning("gemini sent an answer that could not be understood")
            raise FinderError("The AI's answer could not be understood.") from None
