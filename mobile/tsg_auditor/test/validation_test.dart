import 'package:flutter_test/flutter_test.dart';
import 'package:tsg_auditor/data/models.dart';
import 'package:tsg_auditor/services/validation.dart';

Question q(String type, {Map<String, dynamic> extra = const {}}) =>
    Question({'id': type, 'code': type.toUpperCase(), 'text': type, 'type': type, 'is_mandatory': true, 'config': {}, 'evidence': {}, 'pass_condition': {}, ...extra});

void main() {
  test('yes/no defaults to pass on yes', () {
    expect(evaluatePass(q('yes_no'), 'yes'), true);
    expect(evaluatePass(q('yes_no'), 'no'), false);
    expect(evaluatePass(q('text'), 'x'), null);
  });

  test('numeric min/max and in/not_in conditions', () {
    final n = q('numeric', extra: {'pass_condition': {'max': 2}});
    expect(evaluatePass(n, 2), true);
    expect(evaluatePass(n, 3), false);
    final d = q('dropdown', extra: {'pass_condition': {'not_in': ['none']}});
    expect(evaluatePass(d, 'full'), true);
    expect(evaluatePass(d, 'none'), false);
  });

  test('photo required when a yes/no fails with photo_on_fail', () {
    final y = q('yes_no', extra: {'evidence': {'photo_on_fail': true}});
    final ev = EvidenceCount();
    expect(questionProblems(y, Answer('yes_no', {'v': 'yes'}, null, DateTime.now()), ev), isEmpty);
    expect(questionProblems(y, Answer('yes_no', {'v': 'no'}, null, DateTime.now()), ev), ['Needs at least 1 photo(s)']);
    ev.photos = 1;
    expect(questionProblems(y, Answer('yes_no', {'v': 'no'}, null, DateTime.now()), ev), isEmpty);
  });

  test('mandatory voice and multi-photo minimums', () {
    expect(questionProblems(q('voice'), null, EvidenceCount()), ['Answer required']);
    final mp = q('multi_photo', extra: {'evidence': {'min_photos': 3}});
    expect(questionProblems(mp, null, EvidenceCount()..photos = 2), ['Needs at least 3 photo(s)']);
    expect(questionProblems(mp, null, EvidenceCount()..photos = 3), isEmpty);
  });

  test('not applicable satisfies a mandatory question only when allowed', () {
    final na = Answer('yes_no', {'na': true}, null, DateTime.now());
    expect(isAnswered(q('yes_no'), na), true);
    expect(questionProblems(q('yes_no', extra: {'allow_na': true}), na, EvidenceCount()), isEmpty);
  });
}
