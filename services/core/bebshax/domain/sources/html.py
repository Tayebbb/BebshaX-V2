"""Extract visible text from HTML without accessing document resources."""

from html.parser import HTMLParser

_BLOCK_TAGS = frozenset(
    "address article aside blockquote br dd div dl dt footer h1 h2 h3 h4 h5 h6 "
    "header hr li main nav ol p pre section table td th tr ul".split(),
)
_INERT_TAGS = frozenset({"head", "script", "style", "noscript", "template"})
_VOID_TAGS = frozenset(
    "area base br col embed hr img input link meta param source track wbr".split(),
)


class _Document(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[str] = []
        self._parts: list[str] = []
        self._ignored_tag: str | None = None
        self._ignored_depth = 0

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in _VOID_TAGS:
            self.handle_endtag(tag)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self._ignored_tag:
            if tag == self._ignored_tag:
                self._ignored_depth += 1
        elif tag in _INERT_TAGS or any(name == "hidden" for name, _value in attrs):
            if tag not in _VOID_TAGS:
                self._ignored_tag, self._ignored_depth = tag, 1
        elif tag in _BLOCK_TAGS:
            self.finish_block()

    def handle_endtag(self, tag: str) -> None:
        if self._ignored_tag:
            if tag == self._ignored_tag:
                self._ignored_depth -= 1
                if self._ignored_depth == 0:
                    self._ignored_tag = None
        elif tag in _BLOCK_TAGS:
            self.finish_block()

    def handle_data(self, data: str) -> None:
        if not self._ignored_tag:
            self._parts.append(data)


    def finish_block(self) -> None:
        block = " ".join("".join(self._parts).split())
        if block:
            self.blocks.append(block)
        self._parts.clear()


def readable_html(document: str) -> str:
    parser = _Document()
    parser.feed(document)
    parser.close()
    parser.finish_block()
    return "\n\n".join(parser.blocks)
