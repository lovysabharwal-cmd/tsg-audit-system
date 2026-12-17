import uuid
from types import SimpleNamespace as NS

from app.services.scoring import score_audit, validate_submission


def q(code, type, max_score=10, **kw):
    d = dict(id=uuid.uuid4(), code=code, text=code, type=type, max_score=max_score, weight=1.0, config={},
             scoring={}, pass_condition={}, is_critical=False, negative_marks=0, is_mandatory=True, allow_na=False,
             evidence={})
    d.update(kw)
    return NS(**d)


def tpl(sections, **settings):
    return NS(settings={"pass_threshold_pct": 75, **settings},
              sections=[NS(id=uuid.uuid4(), title=f"S{i}", weight=w, questions=qs) for i, (w, qs) in enumerate(sections)])


def test_yes_no_and_rating_weighted_sections():
    a, b = q("A", "yes_no"), q("B", "rating", config={"min": 1, "max": 5})
    c = q("C", "yes_no")
    t = tpl([(1.0, [a, b]), (3.0, [c])])
    r = score_audit(t, {str(a.id): {"v": "yes"}, str(b.id): {"v": 3}, str(c.id): {"v": "no"}})
    # section 1: 10 + 5 of 20 = 75%; section 2: 0%; weighted (75*1 + 0*3)/4 = 18.75
    assert r.section_scores[0]["percentage"] == 75.0
    assert r.percentage == 18.75
    assert r.result == "fail"
    assert r.compliance_pct == 50.0  # A passed, C failed (B has no pass condition)


def test_critical_failure_fails_audit_even_with_high_score():
    qs = [q(f"Q{i}", "yes_no") for i in range(9)] + [q("CRIT", "yes_no", is_critical=True)]
    t = tpl([(1.0, qs)])
    resp = {str(x.id): {"v": "yes"} for x in qs[:9]}
    resp[str(qs[9].id)] = {"v": "no"}
    r = score_audit(t, resp)
    assert r.percentage == 90.0
    assert r.result == "fail"
    assert r.critical_failures[0]["code"] == "CRIT"


def test_negative_marking_and_na_and_numeric_ranges():
    neg = q("N", "yes_no", negative_marks=5)
    na = q("NA", "yes_no", allow_na=True)
    num = q("NUM", "numeric", scoring={"ranges": [{"max": 0, "score": 10}, {"min": 1, "max": 2, "score": 6}]})
    t = tpl([(1.0, [neg, na, num])])
    r = score_audit(t, {str(neg.id): {"v": "no"}, str(na.id): {"na": True}, str(num.id): {"v": 2}})
    assert r.total_score == 1.0  # -5 + 6, NA excluded
    assert r.max_score == 20.0
    assert r.percentage == 5.0


def test_multiple_choice_option_scores_capped():
    m = q("M", "multiple_choice", config={"multi": True, "options": [{"value": "a", "score": 6}, {"value": "b", "score": 7}]})
    r = score_audit(tpl([(1, [m])]), {str(m.id): {"v": ["a", "b"]}})
    assert r.total_score == 10.0


def test_deterministic():
    a = q("A", "rating", config={"min": 1, "max": 5})
    t = tpl([(1, [a])])
    assert score_audit(t, {str(a.id): {"v": 4}}) == score_audit(t, {str(a.id): {"v": 4}})


def test_validation_flags_missing_evidence():
    p = q("P", "photo", max_score=0, evidence={"photo_required": True, "min_photos": 2})
    v = q("V", "voice", max_score=0)
    y = q("Y", "yes_no", evidence={"photo_on_fail": True})
    t = tpl([(1, [p, v, y])])
    probs = validate_submission(t, {str(y.id): {"v": "no"}}, {str(p.id): {"photo": 1}})
    msgs = {x["code"]: x["problem"] for x in probs}
    assert "Mandatory" in msgs["P"] or "photo" in msgs["P"]
    assert "Mandatory" in msgs["V"]
    assert "photo" in msgs["Y"]
