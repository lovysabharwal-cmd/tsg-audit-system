"""Deterministic, rule-based audit scoring.

Inputs are the published template and the auditor's own responses. Nothing produced by AI is
an input, so the official score can only change when responses or configured rules change.

Response value convention: {"v": <answer>} for an answer, {"na": true} for Not Applicable.
"""
from dataclasses import dataclass, field

ENGINE_VERSION = "1.0"
EVIDENCE_TYPES = {"photo", "multi_photo", "voice"}


@dataclass
class QuestionResult:
    question_id: str
    code: str
    section_id: str
    answered: bool
    na: bool
    score: float  # weighted
    max_score: float  # weighted
    passed: bool | None
    is_critical: bool
    note: str = ""

    def as_dict(self):
        return self.__dict__.copy()


@dataclass
class ScoreResult:
    total_score: float
    max_score: float
    percentage: float
    compliance_pct: float | None
    result: str
    critical_failures: list = field(default_factory=list)
    section_scores: list = field(default_factory=list)
    question_scores: list = field(default_factory=list)


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def is_answered(q, value: dict | None, evidence_count: int = 0) -> bool:
    if q.type in EVIDENCE_TYPES:
        return evidence_count > 0
    if not value:
        return False
    if value.get("na"):
        return True
    v = value.get("v")
    if v is None:
        return False
    if isinstance(v, str):
        return v.strip() != ""
    if isinstance(v, list):
        return len(v) > 0
    return True


def evaluate_pass(q, v) -> bool | None:
    cond = dict(q.pass_condition or {})
    if not cond and q.type == "yes_no":
        cond = {"equals": "yes"}
    if not cond:
        return None
    vals = v if isinstance(v, list) else [v]
    if "equals" in cond and not all(str(x).lower() == str(cond["equals"]).lower() for x in vals):
        return False
    if "not_equals" in cond and any(str(x).lower() == str(cond["not_equals"]).lower() for x in vals):
        return False
    if "in" in cond:
        allowed = {str(a).lower() for a in cond["in"]}
        if not all(str(x).lower() in allowed for x in vals):
            return False
    if "not_in" in cond:
        banned = {str(a).lower() for a in cond["not_in"]}
        if any(str(x).lower() in banned for x in vals):
            return False
    if "min" in cond or "max" in cond:
        n = _num(v)
        if n is None:
            return False
        if "min" in cond and n < float(cond["min"]):
            return False
        if "max" in cond and n > float(cond["max"]):
            return False
    return True


def raw_score(q, v, passed: bool | None) -> float:
    """Unweighted score in [0, max_score] before negative marking."""
    m = q.max_score or 0
    sc = q.scoring or {}
    cfg = q.config or {}
    if m <= 0:
        return 0.0
    if q.type == "yes_no":
        yes = float(sc.get("yes_score", m))
        no = float(sc.get("no_score", 0))
        return yes if str(v).lower() == "yes" else no
    if q.type in ("multiple_choice", "dropdown"):
        options = {str(o.get("value")): o for o in cfg.get("options", [])}
        picked = v if isinstance(v, list) else [v]
        if any("score" in o for o in options.values()):
            total = sum(float(options.get(str(p), {}).get("score", 0)) for p in picked)
            return max(0.0, min(total, m))
        return m if passed else 0.0
    if q.type == "rating":
        n = _num(v)
        if n is None:
            return 0.0
        if "map" in sc:
            return min(float(sc["map"].get(str(int(n)), 0)), m)
        lo, hi = float(cfg.get("min", 1)), float(cfg.get("max", 5))
        if hi <= lo:
            return 0.0
        return round(max(0.0, min(1.0, (n - lo) / (hi - lo))) * m, 4)
    if q.type == "numeric":
        n = _num(v)
        if n is None:
            return 0.0
        for r in sc.get("ranges", []):
            if ("min" not in r or n >= float(r["min"])) and ("max" not in r or n <= float(r["max"])):
                return min(float(r["score"]), m)
        if sc.get("ranges"):
            return 0.0
        return m if passed else 0.0
    # text, datetime, photo, voice, observation: score for providing it, or by pass condition
    if passed is not None:
        return m if passed else 0.0
    return float(sc.get("answered_score", m))


def score_audit(template, responses: dict, evidence_counts: dict | None = None) -> ScoreResult:
    """template: AuditTemplate with sections/questions loaded.
    responses: {question_id(str): {"v":..}|{"na":True}}
    evidence_counts: {question_id(str): number of photos/recordings}"""
    evidence_counts = evidence_counts or {}
    settings = template.settings or {}
    q_results: list[QuestionResult] = []
    section_rows = []
    weighted_pct_sum = 0.0
    weight_sum = 0.0
    total = possible = 0.0
    evaluated = passed_count = 0
    critical = []

    for sec in template.sections:
        s_earned = s_possible = 0.0
        for q in sec.questions:
            qid = str(q.id)
            val = responses.get(qid)
            ev = evidence_counts.get(qid, 0)
            answered = is_answered(q, val, ev)
            na = bool(val and val.get("na")) and q.allow_na
            v = (val or {}).get("v")
            if q.type in EVIDENCE_TYPES and v is None:
                v = ev
            passed = None
            score = mx = 0.0
            note = ""
            if na:
                note = "Not applicable"
            elif not answered:
                if q.is_mandatory and q.max_score > 0:
                    mx = q.max_score * q.weight
                    passed = False if (q.pass_condition or q.type == "yes_no" or q.is_critical) else None
                    note = "Unanswered"
                else:
                    note = "Optional, unanswered"
            else:
                passed = evaluate_pass(q, v)
                score = raw_score(q, v, passed)
                if passed is False and q.negative_marks:
                    score = -abs(q.negative_marks)
                    note = f"Negative marking (-{abs(q.negative_marks)})"
                score *= q.weight
                mx = (q.max_score or 0) * q.weight
            if passed is not None:
                evaluated += 1
                passed_count += int(passed)
            if q.is_critical and passed is False:
                critical.append({"question_id": qid, "code": q.code, "text": q.text, "section": sec.title})
            s_earned += score
            s_possible += mx
            q_results.append(QuestionResult(qid, q.code, str(sec.id), answered, na, round(score, 2), round(mx, 2),
                                            passed, q.is_critical, note))
        pct = round(max(0.0, s_earned / s_possible * 100), 2) if s_possible > 0 else None
        section_rows.append({"section_id": str(sec.id), "title": sec.title, "score": round(s_earned, 2),
                             "max_score": round(s_possible, 2), "percentage": pct, "weight": sec.weight})
        if pct is not None and sec.weight > 0:
            weighted_pct_sum += pct * sec.weight
            weight_sum += sec.weight
        total += s_earned
        possible += s_possible

    overall = round(weighted_pct_sum / weight_sum, 2) if weight_sum else 0.0
    compliance = round(passed_count / evaluated * 100, 2) if evaluated else None
    threshold = float(settings.get("pass_threshold_pct", 0))
    fail = overall < threshold or (critical and settings.get("critical_failure_fails_audit", True))
    return ScoreResult(
        total_score=round(total, 2), max_score=round(possible, 2), percentage=overall, compliance_pct=compliance,
        result="fail" if fail else "pass", critical_failures=critical, section_scores=section_rows,
        question_scores=[r.as_dict() for r in q_results],
    )


def validate_submission(template, responses: dict, evidence: dict, section_notes: set[str] | None = None) -> list[dict]:
    """Returns a list of problems that block submission. evidence: {qid: {"photo": n, "audio": n}}"""
    problems = []
    for sec in template.sections:
        for q in sec.questions:
            qid = str(q.id)
            val = responses.get(qid)
            ev = evidence.get(qid, {})
            photos, audio = ev.get("photo", 0), ev.get("audio", 0)
            evr = q.evidence or {}
            na = bool(val and val.get("na")) and q.allow_na
            base = {"question_id": qid, "code": q.code, "section": sec.title, "text": q.text}
            count = audio if q.type == "voice" else photos
            if q.is_mandatory and not is_answered(q, val, count):
                problems.append({**base, "problem": "Mandatory question not answered"})
                continue
            if na:
                continue
            answered = is_answered(q, val, count)
            needs_photo = evr.get("photo_required") or q.type in ("photo", "multi_photo")
            if evr.get("photo_on_fail") and answered and evaluate_pass(q, (val or {}).get("v")) is False:
                needs_photo = True
            min_photos = int(evr.get("min_photos") or (1 if needs_photo else 0))
            if (q.is_mandatory or answered) and needs_photo and photos < min_photos:
                problems.append({**base, "problem": f"Needs at least {min_photos} photo(s), has {photos}"})
            if (q.is_mandatory or answered) and (evr.get("voice_required") or q.type == "voice") and audio < 1:
                problems.append({**base, "problem": "Voice recording required"})
            if evr.get("remarks_required") and answered and not (val or {}).get("remarks"):
                problems.append({**base, "problem": "Remarks required"})
    return problems
