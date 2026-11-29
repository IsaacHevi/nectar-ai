from app.contracts import FilterOutcome, HardFilterResult
from app.filtering.run_filters import run_filters

P, F, U = FilterOutcome.PASS, FilterOutcome.FAIL, FilterOutcome.UNKNOWN


def by_name(results):
    return {r.filter_name: r for r in results}


def test_a_us_only_fails_overall(make_opp, profile, now):
    opp = make_opp("Acme | Senior Backend Engineer | REMOTE (US only) | $150k-$180k | Python, Postgres")
    results, overall = run_filters(opp, profile, now)
    r = by_name(results)
    assert r["paid"].outcome == P
    assert r["remote"].outcome == P
    assert r["ghana"].outcome == F
    assert overall == HardFilterResult.FAIL


def test_b_worldwide_contract_passes_overall(make_opp, profile, now):
    opp = make_opp("Foo | Full-stack Engineer | REMOTE (Worldwide) | $60-80/hr contract | React, Node")
    results, overall = run_filters(opp, profile, now)
    r = by_name(results)
    for name in ("paid", "remote", "ghana", "relevance", "pay_to_apply"):
        assert r[name].outcome == P, name
    assert overall == HardFilterResult.PASS


def test_c_plain_remote_needs_review(make_opp, profile, now):
    opp = make_opp("Bar | React Developer | REMOTE | competitive salary")
    results, overall = run_filters(opp, profile, now)
    assert by_name(results)["ghana"].outcome == U
    assert overall == HardFilterResult.REVIEW


def test_d_onsite_hardware_fails(make_opp, profile, now):
    opp = make_opp("Baz | Hardware Engineer | ONSITE San Jose")
    results, overall = run_filters(opp, profile, now)
    r = by_name(results)
    assert r["remote"].outcome == F
    assert r["relevance"].outcome == F
    assert overall == HardFilterResult.FAIL


def test_e_unpaid_internship_fails(make_opp, profile, now):
    opp = make_opp("Qux | Developer | Remote, anywhere in Africa | unpaid internship")
    results, overall = run_filters(opp, profile, now)
    assert by_name(results)["paid"].outcome == F
    assert overall == HardFilterResult.FAIL


def test_f_eu_only_fails_ghana(make_opp, profile, now):
    opp = make_opp("Zed | Backend Dev | REMOTE (EU)")
    results, overall = run_filters(opp, profile, now)
    assert by_name(results)["ghana"].outcome == F
    assert overall == HardFilterResult.FAIL


def test_g_missing_posted_at_does_not_affect_overall(make_opp, profile, now):
    text = "Foo | Full-stack Engineer | REMOTE (Worldwide) | $60-80/hr contract | React, Node"
    results, overall = run_filters(make_opp(text, posted_at=None), profile, now)
    assert by_name(results)["freshness"].outcome == U
    assert overall == HardFilterResult.PASS


def test_stale_post_is_advisory_only(make_opp, profile, now):
    from datetime import timedelta

    text = "Foo | Full-stack Engineer | REMOTE (Worldwide) | $60-80/hr contract | React, Node"
    results, overall = run_filters(make_opp(text, posted_at=now - timedelta(days=30)), profile, now)
    assert by_name(results)["freshness"].outcome == U
    assert overall == HardFilterResult.PASS


def test_closed_post_fails_overall(make_opp, profile, now):
    text = "Foo | Full-stack Engineer | REMOTE (Worldwide) | $60-80/hr contract | React, Node. EDIT: position filled"
    results, overall = run_filters(make_opp(text), profile, now)
    assert by_name(results)["open_status"].outcome == F
    assert overall == HardFilterResult.FAIL


def test_pay_to_apply_fails_overall(make_opp, profile, now):
    text = "Foo | Python Developer | REMOTE (Worldwide) | $60/hr | $50 application fee required"
    results, overall = run_filters(make_opp(text), profile, now)
    assert by_name(results)["pay_to_apply"].outcome == F
    assert overall == HardFilterResult.FAIL


def test_returns_seven_results_with_reasons(make_opp, profile, now):
    results, _ = run_filters(make_opp("Anything"), profile, now)
    assert [r.filter_name for r in results] == [
        "paid", "remote", "ghana", "relevance", "pay_to_apply", "open_status", "freshness",
    ]
    assert all(r.reason for r in results)
