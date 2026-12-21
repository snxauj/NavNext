"""Website metadata auto-detection.

Fetching policy:
  - only http/https allowed
  - all hosts are allowed, including private/LAN/loopback addresses (e.g.
    self-hosted sites on an intranet); there is no SSRF address blocking
  - redirects followed manually (every target normalized with validate_url)
  - response body size capped and read in bounded chunks
  - strict timeouts on connect/read

Icon detection mimics a browser: collect every favicon/apple-touch-icon
candidate from the page, rank by type/size, and actually verify each one
returns an image before using it. If the site has no usable icon, fall back
to public favicon cache services (Google S2, DuckDuckGo) — the same cached
"tab icon" a browser would show.
"""
from __future__ import annotations

import html
import logging
import re
import ssl
from dataclasses import dataclass, field
from functools import lru_cache
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpx

from app.config import AIConfig
from app.services import ai_service

logger = logging.getLogger("navnext.identify")


class IdentifyError(ValueError):
    pass


MAX_REDIRECTS = 5
MAX_BYTES = 2 * 1024 * 1024  # 2 MB
TIMEOUT = httpx.Timeout(connect=4.0, read=6.0, write=4.0, pool=4.0)
ICON_TIMEOUT = httpx.Timeout(connect=3.0, read=5.0, write=3.0, pool=3.0)
MAX_ICON_CANDIDATES = 8
MAX_DATA_ICON_CHARS = 200_000

_BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
_PAGE_HEADERS = {
    "User-Agent": _BROWSER_UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}
_ICON_HEADERS = {
    "User-Agent": _BROWSER_UA,
    "Accept": "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8",
}


class _NoAlpnSSLContext(ssl.SSLContext):
    """SSLContext without ALPN advertisement.

    httpcore always offers ALPN ``http/1.1`` for HTTP/1.1-only clients. Some
    CDNs / WAFs (e.g. Pantheon/Fastly in front of pytorch.org) answer such
    handshakes with HTTP 403 while requests without ALPN succeed. Omitting the
    ALPN extension keeps standard HTTPS working everywhere.
    """

    def set_alpn_protocols(self, alpn_protocols: list[str]) -> None:
        return None


@lru_cache(maxsize=1)
def _ssl_context() -> ssl.SSLContext:
    context = _NoAlpnSSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_default_certs()
    context.verify_mode = ssl.CERT_REQUIRED
    context.check_hostname = True
    return context

MAX_DESC_CHARS = 200
MAX_TEXT_DESC_CHARS = 160
MAX_AI_DESC_CHARS = 300
MAX_AI_PAGE_TEXT = 3000

# Link-tag parsing: attribute order independent, single/double quotes and
# unquoted values all supported. This fixes the old regex which only matched
# <link rel="icon" href="..."> with rel before href.
_LINK_RE = re.compile(r"<link\b[^>]*>", re.IGNORECASE)
_REL_RE = re.compile(r"\brel\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s>]+))", re.IGNORECASE)
_HREF_RE = re.compile(r"\bhref\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s>]+))", re.IGNORECASE)
_TYPE_RE = re.compile(r"\btype\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s>]+))", re.IGNORECASE)
_SIZES_RE = re.compile(r"\bsizes\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s>]+))", re.IGNORECASE)


def validate_url(url: str) -> str:
    """Validate and normalize a URL for fetching. Any host is accepted."""
    parts = urlsplit(url.strip())
    scheme = parts.scheme.lower()
    if scheme not in {"http", "https"}:
        raise IdentifyError("仅支持 http/https 协议")
    host = (parts.hostname or "").lower()
    if not host:
        raise IdentifyError("URL 缺少主机名")
    try:
        port = parts.port
    except ValueError:
        raise IdentifyError("URL 端口无效")

    # Reconstruct without credentials; keep path/query. IPv6 literals need brackets.
    host_part = f"[{host}]" if ":" in host else host
    netloc = f"{host_part}:{port}" if port else host_part
    return urlunsplit((scheme, netloc, parts.path or "/", parts.query, ""))


@dataclass
class IdentifyResult:
    title: str = ""
    description: str = ""
    icon_url: str = ""
    description_source: str = ""  # "ai" | "meta" | "text" | ""
    notice: str = ""  # user-facing warning when only partial info was found
    tags: list[str] = field(default_factory=list)


def _safe_chars(text: str, limit: int = 500) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit]


_CODE_MARKERS = (
    "<!--",
    "-->",
    "<meta",
    "<script",
    "<link",
    "<style",
    "<div",
    "<span",
    "<!doctype",
    "http-equiv",
    "javascript:",
    "function(",
    "document.",
    "window.",
    "emulateie",
    "chrome=1",
    "xmlns",
    "=>",
)


def looks_like_code(text: str) -> bool:
    """Heuristic: detect raw HTML/JS/CSS snippets that must not be shown as a description."""
    if not text:
        return False
    s = text.strip()
    if len(s) < 2:
        return False
    lower = s.lower()
    if any(marker in lower for marker in _CODE_MARKERS):
        return True
    if any(ord(ch) < 9 or 13 < ord(ch) < 32 for ch in s):
        return True
    if re.search(r"</?[a-z][a-z0-9-]*(?:\s[^<>]*)?>", lower):
        return True
    if re.search(r"\{[^{}]{0,80}[:;][^{}]{0,80}\}", s):
        return True
    if re.search(r'["\'][^"\']{1,40}["\']\s*:', s):
        return True
    if re.search(r"\b(?:var|let|const)\s+[A-Za-z_$][\w$]*\s*=", s):
        return True
    if len(s) >= 10:
        code_chars = sum(1 for ch in s if ch in "{}<>;=\\`|")
        if code_chars / len(s) > 0.08:
            return True
    if len(s) >= 16:
        quotes = s.count('"') + s.count("'")
        if quotes / len(s) > 0.15:
            return True
    meaningful = sum(1 for ch in s if ch.isalnum() or "\u4e00" <= ch <= "\u9fff")
    if meaningful < max(2, int(len(s) * 0.35)):
        return True
    return False


def _clean_inline_text(text: str) -> str:
    """Strip stray tags/entities/zero-width chars and collapse whitespace."""
    s = html.unescape(text or "")
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"[\u200b-\u200f\ufeff]", "", s)
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def _summarize_text(text: str, limit: int) -> str:
    """Return a clean single-paragraph summary capped at ``limit`` characters."""
    text = _clean_inline_text(text)
    if not text or looks_like_code(text):
        return ""
    if len(text) <= limit:
        return text
    window = text[: limit + 24]
    cut = -1
    for mark in "。！？!?；;.":
        cut = max(cut, window.rfind(mark, 0, limit + 1))
    if cut >= int(limit * 0.4):
        return window[: cut + 1].strip()
    return text[:limit].rstrip() + "…"


_SKIP_TAGS = {
    "script", "style", "noscript", "svg", "template", "iframe", "canvas",
    "object", "embed", "nav", "footer", "aside", "form", "button",
}
_BLOCK_TAGS = {
    "p", "div", "br", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6",
    "tr", "td", "th", "section", "article", "main", "blockquote", "pre", "table",
}


class _PageParser(HTMLParser):
    """Collect title, meta descriptions and visible text without third-party deps."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title_parts: list[str] = []
        self.text_parts: list[str] = []
        self.meta: dict[str, list[str]] = {
            "description": [],
            "og:description": [],
            "twitter:description": [],
            "og:title": [],
        }
        self._title_depth = 0
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag == "title":
            self._title_depth += 1
            return
        if tag == "meta":
            data = {str(k).lower(): (v or "") for k, v in attrs}
            name = data.get("name", "").strip().lower()
            prop = data.get("property", "").strip().lower()
            content = data.get("content", "")
            key = ""
            if name == "description":
                key = "description"
            elif prop == "og:description":
                key = "og:description"
            elif prop == "twitter:description" or name == "twitter:description":
                key = "twitter:description"
            elif prop == "og:title":
                key = "og:title"
            if key and content:
                self.meta.setdefault(key, []).append(content)
            return
        if tag in _SKIP_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth == 0 and tag in _BLOCK_TAGS:
            self.text_parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag == "title":
            if self._title_depth > 0:
                self._title_depth -= 1
            return
        if tag in _SKIP_TAGS:
            if self._skip_depth > 0:
                self._skip_depth -= 1
            return
        if self._skip_depth == 0 and tag in _BLOCK_TAGS:
            self.text_parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._title_depth > 0:
            self.title_parts.append(data)
        elif self._skip_depth == 0:
            self.text_parts.append(data)


def _extract_title(parser: _PageParser) -> str:
    candidates = ["".join(parser.title_parts), *parser.meta.get("og:title", [])]
    for raw in candidates:
        title = _clean_inline_text(raw)
        if title and not looks_like_code(title):
            return _safe_chars(title, 255)
    return ""


def _extract_meta_description(parser: _PageParser) -> str:
    for key in ("description", "og:description", "twitter:description"):
        for raw in parser.meta.get(key, []):
            summary = _summarize_text(raw, MAX_DESC_CHARS)
            if summary:
                return summary
    return ""


def _extract_visible(parser: _PageParser) -> tuple[str, str]:
    """Return (cleaned body text for summaries, excerpt for the AI prompt)."""
    raw = "".join(parser.text_parts)
    lines: list[str] = []
    for part in raw.split("\n"):
        line = _clean_inline_text(part)
        if len(line) >= 6 and not looks_like_code(line):
            lines.append(line)
    if not lines:
        fallback = _clean_inline_text(raw)
        if fallback and not looks_like_code(fallback) and len(fallback) >= 2:
            lines = [fallback]
    deduped: list[str] = []
    for line in lines:
        if not deduped or deduped[-1] != line:
            deduped.append(line)
    joined = " ".join(deduped)
    return joined, joined[:MAX_AI_PAGE_TEXT]


def _decode_html(raw: bytes, content_type: str = "") -> str:
    encodings: list[str] = []
    match = re.search(rb"<meta[^>]+charset\s*=\s*[\"']?\s*([\w-]+)", raw[:8192], re.IGNORECASE)
    if match:
        encodings.append(match.group(1).decode("ascii", "ignore"))
    match = re.search(r"charset\s*=\s*[\"']?([\w-]+)", content_type or "", re.IGNORECASE)
    if match:
        encodings.append(match.group(1))
    for encoding in encodings + ["utf-8", "gb18030"]:
        try:
            return raw.decode(encoding)
        except (LookupError, UnicodeDecodeError):
            continue
    return raw.decode("utf-8", errors="ignore")


def _attr(pattern: re.Pattern[str], tag: str) -> str:
    match = pattern.search(tag)
    if not match:
        return ""
    return next((group for group in match.groups() if group is not None), "")


def _icon_score(rel: str, typ: str, sizes: str) -> int:
    """Rank icon candidates the way a browser prefers them."""
    rel = rel.lower()
    typ = typ.lower()
    sizes = sizes.lower()

    # rel preference: real icons outrank Apple touch icons (home-screen art).
    if "apple-touch" in rel:
        score = 0
    elif "shortcut" in rel:
        score = 1
    elif "icon" in rel:
        score = 2
    else:
        return -1

    # Format preference: vector/PNG are crisp; ICO is the classic fallback.
    if "svg" in typ:
        score += 4
    elif "png" in typ:
        score += 3
    elif "icon" in typ or "ico" in typ:
        score += 1

    # Larger declared sizes win; "any" usually accompanies an SVG.
    dims = [int(n) for n in re.findall(r"(\d+)", sizes)]
    if dims:
        biggest = max(dims)
        if biggest >= 180:
            score += 3
        elif biggest >= 64:
            score += 2
        elif biggest >= 32:
            score += 1
    elif "any" in sizes:
        score += 2
    return score


def _extract_icon_candidates(html: str, base_url: str) -> list[str]:
    """Collect all favicon candidates from link tags, ranked best-first."""
    scored: list[tuple[int, str]] = []
    for tag in _LINK_RE.findall(html):
        rel = _attr(_REL_RE, tag)
        if "icon" not in rel.lower():
            continue
        href = _attr(_HREF_RE, tag).strip()
        if not href or href.lower().startswith("javascript:"):
            continue

        icon = urljoin(base_url, href)
        lowered = icon.lower()
        # data:image icons are inline and safe to use directly (no fetch).
        if not (lowered.startswith("http://") or lowered.startswith("https://")
                or lowered.startswith("data:image/")):
            continue
        score = _icon_score(rel, _attr(_TYPE_RE, tag), _attr(_SIZES_RE, tag))
        scored.append((score, icon))

    scored.sort(key=lambda pair: -pair[0])
    result: list[str] = []
    seen: set[str] = set()
    for _, icon in scored:
        if icon not in seen:
            seen.add(icon)
            result.append(icon)
    return result[:MAX_ICON_CANDIDATES]


def _looks_like_image(content_type: str, head: bytes) -> bool:
    ctype = content_type.lower()
    if ctype.startswith("image/"):
        return True
    magic = (
        head.startswith(b"\x89PNG")
        or head.startswith(b"\xff\xd8\xff")            # JPEG
        or head.startswith(b"GIF8")
        or head[:4] == b"\x00\x00\x01\x00"             # ICO
        or head.lstrip().startswith(b"<svg")
        or (head[:4] == b"RIFF" and head[8:12] == b"WEBP")
    )
    return magic


_FOREIGN_REFERER = "https://navnext.example/"


def _same_host(a: str, b: str) -> bool:
    return (urlsplit(a).hostname or "").lower() == (urlsplit(b).hostname or "").lower()


def _validate_icon(client: httpx.Client, icon: str, *, referer: str = "") -> bool:
    """Return True only if the icon is usable (inline data URI or a fetched image)."""
    if icon.lower().startswith("data:image/"):
        return len(icon) <= MAX_DATA_ICON_CHARS
    try:
        safe = validate_url(icon)
    except IdentifyError:
        return False
    headers = dict(_ICON_HEADERS)
    if referer:
        headers["Referer"] = referer
    try:
        with client.stream("GET", safe, headers=headers) as response:
            if response.status_code != 200:
                return False
            content_type = response.headers.get("content-type", "")
            head = b""
            for chunk in response.iter_bytes(chunk_size=8192):
                head += chunk
                if len(head) >= 512:
                    break
            if not head:
                return False
            return _looks_like_image(content_type, head)
    except Exception:
        return False


def _cache_icons(page_url: str) -> list[str]:
    """Public favicon-cache URLs for the page host (the browser 'tab icon')."""
    host = (urlsplit(page_url).hostname or "").lower()
    if not host:
        return []
    return [
        f"https://www.google.com/s2/favicons?domain={host}&sz=64",
        f"https://icons.duckduckgo.com/ip3/{host}.ico",
    ]


def _pick_icon(html: str, page_url: str) -> str:
    """Pick the first usable icon: page candidates -> /favicon.ico -> caches."""
    parts = urlsplit(page_url)

    # 1. Icons declared by the page itself, ranked best-first. Verify by
    #    actually fetching so we never store a dead link.
    candidates = _extract_icon_candidates(html, page_url)
    if candidates:
        hotlink_fallback = ""
        with httpx.Client(follow_redirects=True, timeout=ICON_TIMEOUT, verify=_ssl_context()) as client:
            for icon in candidates:
                if _same_host(icon, page_url):
                    if _validate_icon(client, icon):
                        return icon
                    continue
                # Cross-origin icons may be hotlink-protected (403 when the
                # browser sends our app's Referer, e.g. runoob.com's CDN).
                # Prefer icons that load with a foreign Referer; keep a
                # hotlink-protected one as last resort (frontend <img> uses
                # referrerpolicy="no-referrer" so it still renders).
                if _validate_icon(client, icon, referer=_FOREIGN_REFERER):
                    return icon
                if not hotlink_fallback and _validate_icon(client, icon):
                    hotlink_fallback = icon
        if hotlink_fallback:
            return hotlink_fallback

    # 2. Classic /favicon.ico at the site root (also verified).
    fallback = urlunsplit((parts.scheme, parts.netloc, "/favicon.ico", "", ""))
    with httpx.Client(follow_redirects=True, timeout=ICON_TIMEOUT, verify=_ssl_context()) as client:
        if _validate_icon(client, fallback):
            return fallback

    # 3. Public favicon caches — the same icon a browser tab shows. These URLs
    #    are loaded by the browser (client-side <img src>), not by the server.
    #    Return the first one directly: both services serve an image for any
    #    real domain, and the frontend already falls back to a letter on error.
    caches = _cache_icons(page_url)
    return caches[0] if caches else ""


def identify(
    url: str,
    ai_config: AIConfig | None = None,
    tag_config: AIConfig | None = None,
) -> IdentifyResult:
    """Fetch title, description and favicon URL from a public web page.

    Descriptions are extracted from clean meta tags or visible body text; raw
    HTML/code snippets are rejected. When ``ai_config`` is enabled and valid, an
    AI-written summary replaces the extracted description (falling back to the
    cleaned extraction if the AI call fails). When ``tag_config`` is enabled,
    the AI also suggests a few tags stored in ``result.tags``.
    """
    current = validate_url(url)
    html_text = ""
    content_type = ""

    # Keep one client across the whole redirect chain so cookies set by each
    # hop are sent to the next one (Google login flows loop without them).
    with httpx.Client(
        follow_redirects=False,
        timeout=TIMEOUT,
        headers=_PAGE_HEADERS,
        verify=_ssl_context(),
    ) as client:
        for _ in range(MAX_REDIRECTS + 1):
            with client.stream("GET", current) as response:
                if response.status_code in {301, 302, 303, 307, 308}:
                    location = response.headers.get("location")
                    if not location:
                        raise IdentifyError("重定向缺少目标地址")
                    current = validate_url(urljoin(current, location))
                    continue
                if response.status_code == 412:
                    # Anti-bot challenges (e.g. RiverSecurity-style JS
                    # protection) answer automated requests with 412 and a
                    # challenge page. Page info cannot be read reliably, so
                    # fall back to icon sources and tell the user to fill the
                    # rest manually.
                    result = IdentifyResult()
                    result.icon_url = _pick_icon("", current)
                    result.notice = (
                        "目标站点启用了访问保护（HTTP 412），无法自动获取标题和描述，请手动填写"
                    )
                    return result
                if response.status_code >= 400:
                    raise IdentifyError(f"目标返回 HTTP {response.status_code}")

                chunks: list[bytes] = []
                total = 0
                for chunk in response.iter_bytes(chunk_size=8192):
                    total += len(chunk)
                    if total > MAX_BYTES:
                        raise IdentifyError("响应内容超过 2MB 限制")
                    chunks.append(chunk)
                content_type = response.headers.get("content-type", "")
                html_text = _decode_html(b"".join(chunks), content_type)
                break
        else:
            raise IdentifyError("重定向次数过多")

    parser = _PageParser()
    try:
        parser.feed(html_text)
        parser.close()
    except Exception:
        # Malformed markup: keep whatever was parsed before the error.
        pass

    result = IdentifyResult()
    # JSON/API responses are data, not web page descriptions.
    if "json" not in content_type.lower():
        result.title = _extract_title(parser)
        meta_description = _extract_meta_description(parser)
        visible_body, page_excerpt = _extract_visible(parser)

        if meta_description:
            result.description = meta_description
            result.description_source = "meta"
        else:
            body_summary = _summarize_text(visible_body[:600], MAX_TEXT_DESC_CHARS)
            if body_summary:
                result.description = body_summary
                result.description_source = "text"

        if ai_config is not None and ai_config.enabled:
            try:
                summary = ai_service.summarize_description(
                    ai_config,
                    title=result.title,
                    url=current,
                    meta_description=meta_description,
                    page_text=page_excerpt,
                )
                summary = _clean_inline_text(summary)
                if not summary or looks_like_code(summary):
                    raise ai_service.AIError("AI 返回的描述为空或包含代码")
                if len(summary) > MAX_AI_DESC_CHARS:
                    summary = _summarize_text(summary, MAX_AI_DESC_CHARS)
                result.description = summary
                result.description_source = "ai"
            except Exception as exc:
                logger.warning("AI description failed for %s: %s", current, exc)

        if tag_config is not None and tag_config.enabled:
            try:
                result.tags = ai_service.suggest_tags(
                    tag_config,
                    title=result.title,
                    url=current,
                    meta_description=meta_description,
                    page_text=page_excerpt,
                    description=result.description,
                )
            except Exception as exc:
                logger.warning("AI tags failed for %s: %s", current, exc)

    result.icon_url = _pick_icon(html_text, current)
    return result
