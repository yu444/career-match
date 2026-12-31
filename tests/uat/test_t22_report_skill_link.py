"""UAT for UC-21 feedback link. TC-217 (390 px layout, light and dark) is MANUAL."""

from __future__ import annotations

from html.parser import HTMLParser

import test_t12_match_page as t12

URL = "https://github.com/yu444/career-match/issues"


class LinkParser(HTMLParser):
    """Collect every <a> tag's attributes and the text of the paragraph that holds it."""

    def __init__(self) -> None:
        super().__init__()
        self.links: list[dict[str, str | None]] = []
        self.paragraphs: list[tuple[str, bool]] = []
        self._inside = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "p":
            self._inside = True
            self.paragraphs.append(("", False))
        elif tag == "a":
            self.links.append(dict(attrs))
            if self._inside:
                self.paragraphs[-1] = (self.paragraphs[-1][0], True)

    def handle_data(self, data: str) -> None:
        if self._inside:
            text, linked = self.paragraphs[-1]
            self.paragraphs[-1] = (text + data, linked)

    def handle_endtag(self, tag: str) -> None:
        if tag == "p":
            self._inside = False


def test_tc216_one_feedback_link_with_a_warning() -> None:
    """TC-216 one link to the issues page, a warning beside it, and the TC-196 checks still hold."""
    page = t12.PAGE.read_text(encoding="utf-8")
    parser = LinkParser()
    parser.feed(page)
    parser.close()

    assert parser.links == [{"href": URL}]
    linked = [text for text, has_link in parser.paragraphs if has_link]
    assert len(linked) == 1
    assert "do not paste your resume" in linked[0]

    core = page.split('<script id="core">', 1)[1].split("</script>", 1)[0]
    assert "github.com" not in core.lower()
    assert "href" not in core

    t12.test_tc196_page_content_and_no_network_or_storage()
