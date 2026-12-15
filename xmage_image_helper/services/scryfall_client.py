"""Thin, rate-limited Scryfall API client (stdlib only)."""
from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Optional

API = "https://api.scryfall.com"
USER_AGENT = "XMageImageHelper/0.1 (single-card image helper for XMage)"
SEARCH_INTERVAL = 0.6   # docs: /cards/search, /cards/named = 2/sec -> keep a margin
DEFAULT_INTERVAL = 0.15  # docs: other endpoints 10/sec
MAX_IMAGE_BYTES = 15 * 1024 * 1024


class ScryfallError(Exception):
    def __init__(self, kind: str, message: str, retry_after: Optional[int] = None):
        super().__init__(message)
        self.kind = kind  # not_found | ambiguous | rate_limited | network | http | malformed
        self.retry_after = retry_after


class ScryfallClient:
    def __init__(self, timeout: float = 20.0):
        self.timeout = timeout
        self._lock = threading.Lock()
        self._last = 0.0
        self._cache: dict = {}

    # -- plumbing ---------------------------------------------------------
    def _wait(self, interval: float) -> None:
        with self._lock:  # serialises all API calls: simple and safe
            delta = time.monotonic() - self._last
            if delta < interval:
                time.sleep(interval - delta)
            self._last = time.monotonic()

    def _get_json(self, url: str, interval: float = DEFAULT_INTERVAL) -> dict:
        if url in self._cache:
            return self._cache[url]
        self._wait(interval)
        req = urllib.request.Request(url, headers={
            "User-Agent": USER_AGENT, "Accept": "application/json;q=0.9,*/*;q=0.8"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                data = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            body = {}
            try:
                body = json.loads(e.read().decode("utf-8"))
            except Exception:
                pass
            if e.code == 429:
                ra = e.headers.get("Retry-After")
                raise ScryfallError("rate_limited", "Scryfall rate limit hit (HTTP 429). Please wait a moment.",
                                    int(ra) if ra and ra.isdigit() else 30)
            if e.code == 404 or body.get("code") == "not_found":
                raise ScryfallError("not_found", body.get("details", "Not found."))
            if body.get("code") == "ambiguous":
                raise ScryfallError("ambiguous", body.get("details", "Ambiguous name."))
            raise ScryfallError("http", f"Scryfall returned HTTP {e.code}: {body.get('details', e.reason)}")
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise ScryfallError("network", f"Could not reach Scryfall: {getattr(e, 'reason', e)}")
        except ValueError:
            raise ScryfallError("malformed", "Scryfall sent a malformed response.")
        if not isinstance(data, dict):
            raise ScryfallError("malformed", "Unexpected Scryfall response.")
        if data.get("object") == "error":
            code = data.get("code", "")
            kind = code if code in ("not_found", "ambiguous") else "http"
            raise ScryfallError(kind, data.get("details", "Scryfall error"))
        if len(self._cache) > 300:
            self._cache.clear()
        self._cache[url] = data
        return data

    # -- endpoints --------------------------------------------------------
    def card_by_set_number(self, set_code: str, number: str) -> dict:
        q = f"{API}/cards/{urllib.parse.quote(set_code.lower(), safe='')}/{urllib.parse.quote(number, safe='')}"
        return self._get_json(q)

    def card_by_cardmarket(self, product_id: str) -> dict:
        return self._get_json(f"{API}/cards/cardmarket/{urllib.parse.quote(str(product_id), safe='')}")

    def card_named(self, name: str, fuzzy: bool = False) -> dict:
        q = f"{API}/cards/named?{'fuzzy' if fuzzy else 'exact'}={urllib.parse.quote(name)}"
        return self._get_json(q, SEARCH_INTERVAL)

    def search_cards(self, query: str, max_pages: int = 1) -> list:
        url = f"{API}/cards/search?" + urllib.parse.urlencode({"q": query, "unique": "cards", "order": "name"})
        return self._paged(url, max_pages)

    def prints(self, prints_search_uri: str, max_pages: int = 10) -> list:
        return self._paged(prints_search_uri, max_pages)

    def _paged(self, url: str, max_pages: int) -> list:
        out = []
        for _ in range(max_pages):
            page = self._get_json(url, SEARCH_INTERVAL)
            out.extend(page.get("data", []))
            if not page.get("has_more") or not page.get("next_page"):
                break
            url = page["next_page"]
        return out

    def collection(self, identifiers: list) -> tuple:
        """POST /cards/collection in chunks of 75. Returns (cards, not_found identifiers)."""
        cards, missing = [], []
        for i in range(0, len(identifiers), 75):
            chunk = identifiers[i:i + 75]
            data = self._post_json(f"{API}/cards/collection", {"identifiers": chunk})
            cards.extend(data.get("data", []))
            missing.extend(data.get("not_found", []))
        return cards, missing

    def _post_json(self, url: str, payload: dict) -> dict:
        self._wait(SEARCH_INTERVAL)
        req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), method="POST", headers={
            "User-Agent": USER_AGENT, "Accept": "application/json;q=0.9,*/*;q=0.8",
            "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 429:
                raise ScryfallError("rate_limited", "Scryfall rate limit hit (HTTP 429). Please wait a moment.", 30)
            try:
                detail = json.loads(e.read().decode("utf-8")).get("details", "")
            except Exception:
                detail = ""
            raise ScryfallError("http", f"Scryfall returned HTTP {e.code}: {detail}")
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise ScryfallError("network", f"Could not reach Scryfall: {getattr(e, 'reason', e)}")
        except ValueError:
            raise ScryfallError("malformed", "Scryfall sent a malformed response.")

    def download_image(self, url: str, progress=None) -> bytes:
        """Fetch an image from the Scryfall CDN (no API rate limit applies there)."""
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme != "https" or not (parsed.hostname or "").endswith("scryfall.io"):
            raise ScryfallError("malformed", f"Refusing to download from unexpected host: {parsed.hostname}")
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "image/jpeg,image/*;q=0.8"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                ctype = r.headers.get("Content-Type", "")
                if not ctype.lower().startswith("image/"):
                    raise ScryfallError("malformed", f"Server sent '{ctype}' instead of an image.")
                total = int(r.headers.get("Content-Length") or 0)
                buf = bytearray()
                while True:
                    chunk = r.read(64 * 1024)
                    if not chunk:
                        break
                    buf += chunk
                    if len(buf) > MAX_IMAGE_BYTES:
                        raise ScryfallError("malformed", "Image is unreasonably large; aborted.")
                    if progress and total:
                        progress(len(buf), total)
                return bytes(buf)
        except urllib.error.HTTPError as e:
            if e.code == 429:
                raise ScryfallError("rate_limited", "Image server rate limit (HTTP 429).", 30)
            raise ScryfallError("http", f"Image download failed: HTTP {e.code}")
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise ScryfallError("network", f"Image download failed: {getattr(e, 'reason', e)}")
