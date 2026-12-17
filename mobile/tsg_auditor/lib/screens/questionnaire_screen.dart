import 'dart:io';

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../data/models.dart';
import '../services/validation.dart';
import '../state/app_state.dart';
import '../theme.dart';
import '../widgets/common.dart';
import '../widgets/question_card.dart';
import 'submit_screen.dart';

/// Loads the audit from the local database and keeps answers/evidence in memory for fast UI,
/// writing every change straight back to the database.
class AuditSession extends ChangeNotifier {
  final AppState app;
  final String auditId;
  AuditPackage? pkg;
  String status = 'in_progress';
  Map<String, Answer> answers = {};
  Map<String, String> notes = {};
  List<LocalMedia> media = [];
  AuditSession(this.app, this.auditId);

  bool get editable => ['in_progress', 'returned'].contains(status);

  Future<void> load() async {
    pkg = await app.db.package(auditId);
    final row = await app.db.auditRow(auditId);
    status = (row?['status'] as String?) ?? status;
    answers = await app.db.answers(auditId);
    notes = await app.db.notes(auditId);
    media = await app.db.media(auditId);
    notifyListeners();
  }

  Future<void> setAnswer(String qid, Answer? a) async {
    if (a == null) {
      answers.remove(qid);
      await app.db.clearAnswer(auditId, qid);
      // an empty answer still needs to reach the server to replace an older one
      await app.saveAnswer(auditId, Answer(qid, {'v': null}, null, DateTime.now()));
      answers.remove(qid);
    } else {
      answers[qid] = a;
      await app.saveAnswer(auditId, a);
    }
    notifyListeners();
  }

  Future<void> setNote(String sid, String text) async {
    notes[sid] = text;
    await app.saveNote(auditId, sid, text);
  }

  Future<void> addEvidence(Question q, String sectionId, {required String kind, required File file, required String mime,
      required String source, String? remarks, double? seconds, String? language, fix}) async {
    await app.addEvidence(auditId: auditId, questionId: q.id, sectionId: sectionId, kind: kind, source: file, mime: mime,
        sourceKind: source, remarks: remarks, durationSec: seconds, language: language, fix: fix);
    media = await app.db.media(auditId);
    notifyListeners();
  }

  Future<void> discard(LocalMedia m) async {
    await app.discardEvidence(m);
    media = await app.db.media(auditId);
    notifyListeners();
  }

  List<LocalMedia> mediaFor(String qid) => media.where((m) => m.questionId == qid).toList();
}

class QuestionnaireScreen extends StatelessWidget {
  final String auditId;
  const QuestionnaireScreen({super.key, required this.auditId});
  @override
  Widget build(BuildContext context) => ChangeNotifierProvider(
        create: (c) => AuditSession(c.read<AppState>(), auditId)..load(),
        child: const _SectionList(),
      );
}

class _SectionList extends StatelessWidget {
  const _SectionList();
  @override
  Widget build(BuildContext context) {
    final s = context.watch<AuditSession>();
    final pkg = s.pkg;
    if (pkg == null) return const Scaffold(body: Center(child: CircularProgressIndicator()));
    final ev = countEvidence(s.media);
    var done = 0, total = 0;
    for (final sec in pkg.sections) {
      final (d, t) = sectionProgress(sec, s.answers, ev);
      done += d;
      total += t;
    }
    return Scaffold(
      appBar: AppBar(title: Text(pkg.card['location_name'] ?? 'Audit'), bottom: PreferredSize(preferredSize: const Size.fromHeight(6),
          child: LinearProgressIndicator(value: total == 0 ? 0 : done / total, backgroundColor: Colors.white24, color: TsgColors.accent, minHeight: 6))),
      body: Column(children: [
        const SyncBanner(),
        if (!s.editable) Container(width: double.infinity, color: TsgColors.warn.withValues(alpha: .1), padding: const EdgeInsets.all(12),
            child: const Text('This audit has been submitted and is read-only.', style: TextStyle(color: TsgColors.warn, fontWeight: FontWeight.w600))),
        Expanded(child: ListView(padding: const EdgeInsets.all(14), children: [
          Text('$done of $total questions answered', style: const TextStyle(color: TsgColors.muted, fontWeight: FontWeight.w600)),
          const SizedBox(height: 10),
          for (final (i, sec) in pkg.sections.indexed) () {
            final (d, t) = sectionProgress(sec, s.answers, ev);
            final complete = d == t;
            return Padding(padding: const EdgeInsets.only(bottom: 10), child: Card(child: ListTile(
              contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
              leading: CircleAvatar(backgroundColor: complete ? TsgColors.good : TsgColors.brand.withValues(alpha: .1),
                  child: complete ? const Icon(Icons.check, color: Colors.white) : Text('${i + 1}', style: const TextStyle(color: TsgColors.brand, fontWeight: FontWeight.w700))),
              title: Text(sec.title, style: const TextStyle(fontWeight: FontWeight.w700)),
              subtitle: Padding(padding: const EdgeInsets.only(top: 6), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                LinearProgressIndicator(value: t == 0 ? 0 : d / t, minHeight: 5, borderRadius: BorderRadius.circular(3)),
                const SizedBox(height: 4), Text('$d / $t answered'),
              ])),
              trailing: const Icon(Icons.chevron_right),
              onTap: () => Navigator.push(context, MaterialPageRoute(builder: (_) => ChangeNotifierProvider.value(value: s, child: _SectionPager(index: i)))),
            )));
          }(),
        ])),
      ]),
      bottomNavigationBar: s.editable ? SafeArea(child: Padding(padding: const EdgeInsets.all(14), child: FilledButton.icon(
          icon: const Icon(Icons.fact_check_outlined), label: const Text('Review and submit'),
          onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => ChangeNotifierProvider.value(value: s, child: const SubmitScreen())))
              .then((_) => s.load())))) : null,
    );
  }
}

class _SectionPager extends StatefulWidget {
  final int index;
  final int initialQuestion;
  const _SectionPager({required this.index, this.initialQuestion = 0});
  @override
  State<_SectionPager> createState() => _SectionPagerState();
}

class _SectionPagerState extends State<_SectionPager> {
  late final _ctl = PageController(initialPage: widget.initialQuestion);
  late int _page = widget.initialQuestion;

  @override
  Widget build(BuildContext context) {
    final s = context.watch<AuditSession>();
    final sec = s.pkg!.sections[widget.index];
    final pages = sec.questions.length + 1; // last page: section observation
    final isLastSection = widget.index == s.pkg!.sections.length - 1;
    return Scaffold(
      appBar: AppBar(title: Text(sec.title), bottom: PreferredSize(preferredSize: const Size.fromHeight(24), child: Padding(
          padding: const EdgeInsets.only(bottom: 8), child: Text(_page < sec.questions.length ? 'Question ${_page + 1} of ${sec.questions.length}' : 'Section observations',
              style: const TextStyle(color: Colors.white70))))),
      body: PageView.builder(
        controller: _ctl,
        itemCount: pages,
        onPageChanged: (p) => setState(() => _page = p),
        itemBuilder: (_, i) {
          if (i == sec.questions.length) {
            return ListView(padding: const EdgeInsets.all(18), children: [
              const Text('Section observations', style: TextStyle(fontSize: 19, fontWeight: FontWeight.w700)),
              const SizedBox(height: 6),
              const Text('Anything else you noticed in this section (optional).', style: TextStyle(color: TsgColors.muted)),
              const SizedBox(height: 12),
              TextFormField(initialValue: s.notes[sec.id] ?? '', readOnly: !s.editable, maxLines: 6, onChanged: (t) => s.setNote(sec.id, t)),
            ]);
          }
          final q = sec.questions[i];
          return ListView(padding: const EdgeInsets.all(18), children: [
            QuestionCard(
              key: ValueKey(q.id), q: q, answer: s.answers[q.id], media: s.mediaFor(q.id), readOnly: !s.editable, cameraOnly: s.pkg!.cameraOnly,
              onAnswer: (a) => s.setAnswer(q.id, a),
              onAddEvidence: ({required kind, required file, required mime, required source, remarks, seconds, language, fix}) =>
                  s.addEvidence(q, sec.id, kind: kind, file: file, mime: mime, source: source, remarks: remarks, seconds: seconds, language: language, fix: fix),
              onDiscard: s.discard,
            ),
          ]);
        },
      ),
      bottomNavigationBar: SafeArea(child: Padding(padding: const EdgeInsets.all(12), child: Row(children: [
        Expanded(child: OutlinedButton.icon(icon: const Icon(Icons.chevron_left), label: const Text('Back'),
            onPressed: _page == 0 ? () => Navigator.pop(context) : () => _ctl.previousPage(duration: const Duration(milliseconds: 220), curve: Curves.easeOut))),
        const SizedBox(width: 12),
        Expanded(child: FilledButton.icon(icon: const Icon(Icons.chevron_right), label: Text(_page < pages - 1 ? 'Next' : isLastSection ? 'Done' : 'Next section'),
            onPressed: () {
              if (_page < pages - 1) {
                _ctl.nextPage(duration: const Duration(milliseconds: 220), curve: Curves.easeOut);
              } else if (!isLastSection) {
                Navigator.pushReplacement(context, MaterialPageRoute(builder: (_) => ChangeNotifierProvider.value(value: s, child: _SectionPager(index: widget.index + 1))));
              } else {
                Navigator.pop(context);
              }
            })),
      ]))),
    );
  }
}

/// Opens a specific question (used from the submission summary to fix a problem).
Route<void> questionRoute(AuditSession s, String questionId) {
  final secs = s.pkg!.sections;
  for (var i = 0; i < secs.length; i++) {
    final qi = secs[i].questions.indexWhere((q) => q.id == questionId);
    if (qi >= 0) {
      return MaterialPageRoute(builder: (_) => ChangeNotifierProvider.value(value: s, child: _SectionPager(index: i, initialQuestion: qi)));
    }
  }
  return MaterialPageRoute(builder: (_) => const SizedBox.shrink());
}
