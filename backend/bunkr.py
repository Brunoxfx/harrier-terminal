from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urljoin, urlunparse

import httpx
from bs4 import BeautifulSoup


VIDEO_SUFFIXES = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
ITEM_RE = re.compile(r"^/(?:f|i|v)/[^/?#]+", re.IGNORECASE)
JS_CDN_RE = re.compile(r"var\s+jsCDN\s*=\s*([\"'].*?[\"'])", re.DOTALL)
SIGN_API = "https://glb-apisign.cdn.cr/sign"


class BunkrError(RuntimeError):
    pass


@dataclass(frozen=True)
class BunkrItem:
    item_id: str
    name: str
    media_type: str
    size_bytes: int
    download_url: str
    original_url: str


def is_bunkr_url(value: str) -> bool:
    parsed = urlparse(value if "://" in value else f"https://{value}")
    host = (parsed.hostname or "").lower()
    return bool(re.search(r"(?:^|\.)bunkr(?:r)?\.", host)) and bool(
        re.match(r"^/(?:a|f|i|v)/", parsed.path, re.IGNORECASE)
    )


class BunkrAdapter:
    def __init__(self, timeout: float = 30, max_retries: int = 3) -> None:
        self.timeout = timeout
        self.max_retries = max_retries
        self.headers = {"User-Agent": "Mozilla/5.0 Harrier/1.0"}

    async def list_items(self, url: str) -> list[BunkrItem]:
        normalized = self._normalize(url)
        async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=True, headers=self.headers) as client:
            if self._kind(normalized) != "a":
                return [await self._resolve_item(client, normalized)]
            pages = await self._album_pages(client, normalized)
            items: list[BunkrItem] = []
            for page in pages:
                try:
                    items.append(await self._resolve_item(client, page))
                except Exception:
                    continue
                await asyncio.sleep(0.15)
            if not items:
                raise BunkrError("Nenhum arquivo Bunkr foi encontrado")
            return items

    async def album_title(self, url: str) -> str | None:
        normalized = self._normalize(url)
        async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=True, headers=self.headers) as client:
            soup = await self._fetch(client, normalized)
        heading = soup.select_one("h1") or soup.select_one("title")
        if heading:
            text = heading.get_text(" ", strip=True)
            if text:
                return text
        parts = [part for part in urlparse(normalized).path.split("/") if part]
        return parts[-1] if parts else None

    async def resolve_item(self, url: str) -> BunkrItem:
        normalized = self._normalize(url)
        async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=True, headers=self.headers) as client:
            return await self._resolve_item(client, normalized)

    async def _album_pages(self, client: httpx.AsyncClient, url: str) -> list[str]:
        first = await self._fetch(client, url)
        page_numbers = {1}
        for anchor in first.select("a[href]"):
            href = str(anchor.get("href") or "")
            match = re.search(r"[?&]page=(\d+)", href)
            if match:
                page_numbers.add(int(match.group(1)))
        result = []
        for page in sorted(page_numbers):
            soup = first if page == 1 else await self._fetch(client, self._with_page(url, page))
            for anchor in soup.select("a[href]"):
                href = str(anchor.get("href") or "")
                if ITEM_RE.match(urlparse(href).path):
                    result.append(urljoin(url, href))
        return list(dict.fromkeys(result))

    async def _resolve_item(self, client: httpx.AsyncClient, url: str) -> BunkrItem:
        soup = await self._fetch(client, url)
        script_text = "\n".join(script.get_text() for script in soup.find_all("script"))
        match = JS_CDN_RE.search(script_text)
        base_url = self._decode_javascript_string(match.group(1)) if match else ""
        if not base_url:
            source = soup.select_one("a[href*='cdn'], video source[src], video[src]")
            base_url = str((source or {}).get("src") or (source or {}).get("href") or "")
        if not base_url:
            raise BunkrError(f"URL de mídia não encontrada: {url}")
        try:
            sign = await client.get(SIGN_API, params={"path": urlparse(base_url).path})
            sign.raise_for_status()
            signed = sign.json()
            token = str(signed.get("token") or "")
            expires = str(signed.get("ex") or "")
            if token and expires:
                parsed = urlparse(base_url)
                query = dict(parse_qsl(parsed.query, keep_blank_values=True))
                query.update({"token": token, "ex": expires})
                base_url = urlunparse(parsed._replace(query=urlencode(query)))
        except (ValueError, KeyError, TypeError, httpx.HTTPError):
            pass
        name_node = soup.select_one("h1.truncate") or soup.select_one("h1")
        name = name_node.get_text(strip=True) if name_node else PurePosixPath(urlparse(base_url).path).name
        name = name or "download.bin"
        size = 0
        try:
            response = await client.head(base_url)
            size = int(response.headers.get("content-length", "0"))
        except (ValueError, httpx.HTTPError):
            pass
        item_id = PurePosixPath(urlparse(url).path).name or name
        return BunkrItem(
            item_id=item_id,
            name=name,
            media_type="video" if PurePosixPath(name).suffix.lower() in VIDEO_SUFFIXES else "photo",
            size_bytes=size,
            download_url=base_url,
            original_url=url,
        )

    @staticmethod
    def _decode_javascript_string(value: str) -> str:
        """Decode quoted JavaScript URLs such as ``https:\/\/cdn.example``."""
        try:
            return str(json.loads(value))
        except (json.JSONDecodeError, TypeError):
            return value.strip("\"'").replace(r"\/", "/")

    async def _fetch(self, client: httpx.AsyncClient, url: str) -> BeautifulSoup:
        last: Exception | None = None
        for attempt in range(self.max_retries):
            try:
                response = await client.get(url)
                response.raise_for_status()
                return BeautifulSoup(response.content, "html.parser")
            except (httpx.HTTPError, httpx.TimeoutException) as exc:
                last = exc
                if attempt + 1 < self.max_retries:
                    await asyncio.sleep(2**attempt)
        raise BunkrError(f"Falha ao consultar Bunkr: {last}") from last

    @staticmethod
    def _normalize(value: str) -> str:
        value = value.strip()
        return value if "://" in value else f"https://{value}"

    @staticmethod
    def _kind(value: str) -> str:
        parts = [part for part in urlparse(value).path.split("/") if part]
        return parts[-2].lower() if len(parts) >= 2 else ""

    @staticmethod
    def _with_page(url: str, page: int) -> str:
        parsed = urlparse(url)
        query = dict(parse_qsl(parsed.query, keep_blank_values=True))
        query["page"] = str(page)
        return urlunparse(parsed._replace(query=urlencode(query)))
