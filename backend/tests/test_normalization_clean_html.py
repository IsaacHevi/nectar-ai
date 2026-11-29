from app.normalization.clean_html import clean_html

HN_COMMENT = (
    'Acme | Senior Backend Engineer | REMOTE (US) | $150k<p>We build payments '
    'tools.<p>Apply: <a href="https:&#x2F;&#x2F;acme.com&#x2F;jobs&#x2F;123" '
    'rel="nofollow">https:&#x2F;&#x2F;acme.com&#x2F;jobs&#x2F;12...</a><p>'
    'Email: jobs at acme.com'
)


def test_realistic_hn_comment():
    assert clean_html(HN_COMMENT) == (
        "Acme | Senior Backend Engineer | REMOTE (US) | $150k\n\n"
        "We build payments tools.\n\n"
        "Apply: https://acme.com/jobs/123\n\n"
        "Email: jobs at acme.com"
    )


def test_link_uses_href_not_truncated_text():
    out = clean_html('See <a href="https://x.io/very/long/path">https://x.io/very...</a> now')
    assert "https://x.io/very/long/path" in out
    assert "..." not in out


def test_br_and_entities():
    assert clean_html("a &amp; b &gt; c<br>next line") == "a & b > c\nnext line"


def test_pre_code_keeps_line_breaks():
    out = clean_html("Stack:<pre><code>line1\nline2\nline3</code></pre>done")
    assert "line1\nline2\nline3" in out


def test_inline_tags_stripped():
    assert clean_html("<i>Hello</i> <b>big</b> <em>world</em>") == "Hello big world"


def test_whitespace_collapsed_and_single_blank_lines():
    out = clean_html("  a    b  <p><p><p>  c  <br><br><br><br>d ")
    assert out == "a b\n\nc\n\nd"
    assert "\n\n\n" not in out


def test_empty():
    assert clean_html("") == ""
