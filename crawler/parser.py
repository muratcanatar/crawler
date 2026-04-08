"""
HTML parser built on the stdlib html.parser — no third-party deps.
Extracts: page title, visible text content, and all href links.
"""
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse
from typing import List


# Tags whose text content we skip entirely
_SKIP_TAGS = {"script", "style", "noscript", "head", "meta", "link"}

# Max characters we store as page content (keeps memory bounded)
_MAX_CONTENT_CHARS = 8_000


class PageParser(HTMLParser):
    def __init__(self, base_url: str):
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.links: List[str] = []
        self.title: str = ""

        self._in_title: bool = False
        self._title_done: bool = False
        self._skip_depth: int = 0        # nesting depth inside skip tags
        self._text_parts: List[str] = []
        self._total_text_len: int = 0

    # ----------------------------------------------------------------- events

    def handle_starttag(self, tag: str, attrs) -> None:
        tag = tag.lower()

        if tag in _SKIP_TAGS:
            self._skip_depth += 1

        if tag == "title" and not self._title_done:
            self._in_title = True

        if tag == "a":
            attrs_dict = dict(attrs)
            href = attrs_dict.get("href", "").strip()
            if href:
                full = urljoin(self.base_url, href)
                parsed = urlparse(full)
                if parsed.scheme in ("http", "https"):
                    # Drop URL fragment; keep clean canonical URL
                    clean = parsed._replace(fragment="").geturl()
                    self.links.append(clean)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in _SKIP_TAGS:
            self._skip_depth = max(0, self._skip_depth - 1)
        if tag == "title":
            self._in_title = False
            self._title_done = True

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        text = data.strip()
        if not text:
            return
        if self._in_title:
            self.title += text
        elif self._total_text_len < _MAX_CONTENT_CHARS:
            self._text_parts.append(text)
            self._total_text_len += len(text)

    # ---------------------------------------------------------------- property

    @property
    def text(self) -> str:
        return " ".join(self._text_parts)
