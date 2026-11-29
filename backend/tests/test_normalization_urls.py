from app.normalization.urls import canonicalize_url


def test_utm_param_ignored():
    base = "https://acme.com/jobs/123"
    assert canonicalize_url(base + "?utm_source=x") == canonicalize_url(base)


def test_lowercase_scheme_host_drop_fragment_trailing_slash():
    assert canonicalize_url("HTTPS://Acme.COM/Jobs/123/#apply") == "https://acme.com/Jobs/123"


def test_tracking_params_dropped_and_rest_sorted():
    url = "https://a.com/p?z=1&ref=hn&b=2&fbclid=abc&gclid=d&utm_medium=m&a=3"
    assert canonicalize_url(url) == "https://a.com/p?a=3&b=2&z=1"


def test_root_keeps_slash():
    assert canonicalize_url("https://acme.com/") == "https://acme.com/"
    assert canonicalize_url("https://acme.com") == "https://acme.com/"


def test_hn_item_id_kept():
    url = "https://News.YCombinator.com/item?id=42&utm_source=x"
    assert canonicalize_url(url) == "https://news.ycombinator.com/item?id=42"
    assert canonicalize_url("https://news.ycombinator.com/item?id=1") != canonicalize_url(
        "https://news.ycombinator.com/item?id=2"
    )
