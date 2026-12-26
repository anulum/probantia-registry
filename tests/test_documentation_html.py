# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — HTML documentation inspection tests
"""Exercise the real structural parser and genuine native output."""

import fcntl
from pathlib import Path

from documentation_html import inspect_html


def test_links_anchors_headings_entities_comments_and_preformatted_text() -> None:
    """Retain structural facts while excluding comments and unevaluated script/style bodies."""
    document = inspect_html(
        '<!-- hidden note --><h1 id="heading">Hello &amp; world</h1>'
        '<a name="legacy" href="#heading">jump</a><img src="image.png" disabled>'
        '<span id="plain">ordinary</span><a href>empty</a>'
        "<pre>first<pre>nested</pre>last</pre></pre>"
        '<script src="bundle.js">ignored script</script><style>ignored style</style>'
        "<p>ending</p><br/>"
    )
    assert document.links == ("#heading", "image.png", "bundle.js")
    assert document.anchors == frozenset({"heading", "legacy", "plain"})
    assert document.headings == frozenset({"heading"})
    assert document.visible_text == "Hello & world jump ordinary empty first nested last ending"
    assert document.visible_text is document.visible_text, "the text is composed again at every use"
    assert [text for text, pre in document.text if pre] == ["first", "nested", "last"]
    lines = inspect_html("<p>one\ntwo</p><pre><b>a</b>  <i>b</i>\n<b>c</b></pre>")
    assert (lines.visible_text, lines.command_text) == ("one two a b c", "one two a b \n c")


def test_actual_native_page_exposes_real_api_anchors_and_no_source_header() -> None:
    """Inspect the genuine current MkDocs page instead of a fabricated successful renderer."""
    source = Path(__file__).resolve().parents[1]
    # Read under the shared lock that tests/test_documentation.py holds while it rebuilds the site.
    (source / ".tool-cache").mkdir(exist_ok=True)
    with (source / ".tool-cache/site.lock").open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_SH)
        text = (source / ".tool-cache/site/validation-tooling/index.html").read_text()
    actual = inspect_html(text)
    assert "check_documentation" in actual.anchors
    assert "documentation_policy.validate_documentation_configuration" in actual.anchors
    assert "builder_execution_attested" in actual.visible_text
    assert "SPDX" + "-License-Identifier:" not in actual.visible_text


def test_the_article_is_the_page_without_its_frame_and_heading_links() -> None:
    """Take the text inside the article, without what the theme and the table of contents add."""
    document = inspect_html(
        "<nav>Menu</nav><article><h1>One<a class='headerlink' href='#one'>¶</a></h1>"
        "<p>two <a href='x'>three</a></p><script>four</script></article></article><p>five</p>"
    )
    assert document.article_text == "Onetwothree"
    assert inspect_html("<p>no article</p>").article_text == ""


def test_empty_and_whitespace_documents_have_no_invented_content() -> None:
    """Keep an empty artifact distinguishable from a populated native page."""
    empty = inspect_html(" \n\t<!-- only a comment -->")
    assert empty.links == ()
    assert empty.anchors == empty.headings == frozenset()
    assert empty.text == () and empty.visible_text == ""
