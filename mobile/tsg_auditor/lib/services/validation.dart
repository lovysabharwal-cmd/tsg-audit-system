import '../data/models.dart';

/// Mirrors the server's submission rules (backend/app/services/scoring.py) so the auditor
/// sees problems offline, before trying to submit.
class Problem {
  final Question question;
  final String sectionTitle;
  final String message;
  Problem(this.question, this.sectionTitle, this.message);
}

bool isAnswered(Question q, Answer? a, {int photos = 0, int recordings = 0}) {
  if (q.isPhotoType) return photos > 0;
  if (q.isVoiceType) return recordings > 0;
  if (a == null) return false;
  if (a.na) return true;
  final v = a.v;
  if (v == null) return false;
  if (v is String) return v.trim().isNotEmpty;
  if (v is List) return v.isNotEmpty;
  return true;
}

/// null = no pass condition configured
bool? evaluatePass(Question q, dynamic v) {
  var cond = q.passCondition;
  if (cond.isEmpty && q.type == 'yes_no') cond = {'equals': 'yes'};
  if (cond.isEmpty) return null;
  final vals = v is List ? v : [v];
  String s(x) => x.toString().toLowerCase();
  if (cond.containsKey('equals') && !vals.every((x) => s(x) == s(cond['equals']))) return false;
  if (cond.containsKey('not_equals') && vals.any((x) => s(x) == s(cond['not_equals']))) return false;
  if (cond.containsKey('in')) {
    final allowed = (cond['in'] as List).map(s).toSet();
    if (!vals.every((x) => allowed.contains(s(x)))) return false;
  }
  if (cond.containsKey('not_in')) {
    final banned = (cond['not_in'] as List).map(s).toSet();
    if (vals.any((x) => banned.contains(s(x)))) return false;
  }
  if (cond.containsKey('min') || cond.containsKey('max')) {
    final n = num.tryParse(v.toString());
    if (n == null) return false;
    if (cond.containsKey('min') && n < (cond['min'] as num)) return false;
    if (cond.containsKey('max') && n > (cond['max'] as num)) return false;
  }
  return true;
}

class EvidenceCount {
  int photos = 0;
  int recordings = 0;
}

Map<String, EvidenceCount> countEvidence(List<LocalMedia> media) {
  final out = <String, EvidenceCount>{};
  for (final m in media.where((m) => !m.deleted && m.questionId != null)) {
    final c = out.putIfAbsent(m.questionId!, () => EvidenceCount());
    if (m.kind == 'photo') {
      c.photos++;
    } else {
      c.recordings++;
    }
  }
  return out;
}

List<String> questionProblems(Question q, Answer? a, EvidenceCount ev) {
  final answered = isAnswered(q, a, photos: ev.photos, recordings: ev.recordings);
  if (q.mandatory && !answered) return ['Answer required'];
  if (a != null && a.na && q.allowNa) return [];
  final out = <String>[];
  var needsPhoto = q.photoRequired;
  if (q.photoOnFail && answered && evaluatePass(q, a?.v) == false) needsPhoto = true;
  final minPhotos = q.minPhotos > 0 ? q.minPhotos : (needsPhoto ? 1 : 0);
  if ((q.mandatory || answered) && needsPhoto && ev.photos < minPhotos) {
    out.add('Needs at least $minPhotos photo(s)');
  }
  if ((q.mandatory || answered) && q.voiceRequired && ev.recordings < 1) out.add('Voice recording required');
  if (q.remarksRequired && answered && (a?.remarks ?? '').trim().isEmpty) out.add('Remarks required');
  return out;
}

List<Problem> validateAudit(AuditPackage pkg, Map<String, Answer> answers, List<LocalMedia> media) {
  final ev = countEvidence(media);
  final out = <Problem>[];
  for (final s in pkg.sections) {
    for (final q in s.questions) {
      for (final m in questionProblems(q, answers[q.id], ev[q.id] ?? EvidenceCount())) {
        out.add(Problem(q, s.title, m));
      }
    }
  }
  return out;
}

/// (answered, total) for progress bars.
(int, int) sectionProgress(Section s, Map<String, Answer> answers, Map<String, EvidenceCount> ev) {
  var done = 0;
  for (final q in s.questions) {
    final e = ev[q.id] ?? EvidenceCount();
    if (isAnswered(q, answers[q.id], photos: e.photos, recordings: e.recordings)) done++;
  }
  return (done, s.questions.length);
}
