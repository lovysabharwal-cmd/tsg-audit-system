import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../services/sync_service.dart';
import '../services/validation.dart';
import '../theme.dart';
import '../widgets/common.dart';
import '../widgets/fx.dart';
import 'evidence_screen.dart';
import 'questionnaire_screen.dart';

class SubmitScreen extends StatefulWidget {
  const SubmitScreen({super.key});
  @override
  State<SubmitScreen> createState() => _SubmitScreenState();
}

class _SubmitScreenState extends State<SubmitScreen> {
  bool _submitting = false;

  @override
  Widget build(BuildContext context) {
    final s = context.watch<AuditSession>();
    final pkg = s.pkg!;
    final problems = validateAudit(pkg, s.answers, s.media);
    final photos = s.media.where((m) => m.kind == 'photo').length;
    final recs = s.media.where((m) => m.kind == 'audio').length;
    final notUploaded = s.media.where((m) => !m.uploaded).length;
    final answered = pkg.allQuestions.where((q) {
      final ev = countEvidence(s.media)[q.id] ?? EvidenceCount();
      return isAnswered(q, s.answers[q.id], photos: ev.photos, recordings: ev.recordings);
    }).length;
    final emptySections = pkg.sections.where((sec) => sectionProgress(sec, s.answers, countEvidence(s.media)).$1 == 0).map((e) => e.title).toList();

    return Scaffold(
      appBar: AppBar(title: const Text('Review and submit'), bottom: PreferredSize(preferredSize: const Size.fromHeight(64),
          child: ExecutionSteps(_submitting ? AuditStep.submit : AuditStep.review))),
      body: ListView(padding: const EdgeInsets.all(14), children: [
        GlassCard(glow: problems.isEmpty ? TsgColors.good : null, padding: EdgeInsets.zero, child: Padding(padding: const EdgeInsets.all(16), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(pkg.card['location_name'], style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
          Text(pkg.card['audit_code'], style: const TextStyle(color: TsgColors.muted)),
          const Divider(height: 24),
          _line(Icons.checklist, 'Questions answered', '$answered of ${pkg.allQuestions.length}'),
          InkWell(onTap: () => Navigator.push(context, MaterialPageRoute(builder: (_) => ChangeNotifierProvider.value(value: s, child: const EvidenceScreen()))),
              child: _line(Icons.photo_camera_outlined, 'Photos', '$photos  ›')),
          InkWell(onTap: () => Navigator.push(context, MaterialPageRoute(builder: (_) => ChangeNotifierProvider.value(value: s, child: const EvidenceScreen(initialTab: 1)))),
              child: _line(Icons.mic_none, 'Voice recordings', '$recs  ›')),
          _line(Icons.cloud_upload_outlined, 'Waiting to upload', notUploaded == 0 ? 'None' : '$notUploaded file(s)'),
        ]))),
        const SizedBox(height: 12),
        if (emptySections.isNotEmpty) Card(color: TsgColors.warn.withValues(alpha: .08), child: ListTile(leading: const Icon(Icons.info_outline, color: TsgColors.warn),
            title: const Text('Sections with no answers'), subtitle: Text(emptySections.join(', ')))),
        if (problems.isEmpty)
          const Card(child: ListTile(leading: Icon(Icons.check_circle, color: TsgColors.good, size: 32),
              title: Text('Everything required is complete', style: TextStyle(fontWeight: FontWeight.w700))))
        else ...[
          Text('${problems.length} item(s) to fix before submitting', style: const TextStyle(color: TsgColors.bad, fontWeight: FontWeight.w700, fontSize: 16)),
          const SizedBox(height: 8),
          for (final p in problems) Card(margin: const EdgeInsets.only(bottom: 8), child: ListTile(
            leading: const Icon(Icons.error_outline, color: TsgColors.bad),
            title: Text('${p.question.code} · ${p.question.text}', maxLines: 2, overflow: TextOverflow.ellipsis),
            subtitle: Text('${p.sectionTitle} · ${p.message}'),
            trailing: const Icon(Icons.chevron_right),
            onTap: () => Navigator.push(context, questionRoute(s, p.question.id)).then((_) => s.load()),
          )),
        ],
        const SizedBox(height: 12),
        const Text('After you submit, your answers are locked. TSG can return the audit to you if anything needs correcting.',
            style: TextStyle(color: TsgColors.muted)),
      ]),
      bottomNavigationBar: SafeArea(child: Padding(padding: const EdgeInsets.all(14), child: FilledButton.icon(
        icon: _submitting ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white)) : const Icon(Icons.send),
        label: Text(_submitting ? 'Submitting…' : 'Submit audit'),
        onPressed: problems.isNotEmpty || _submitting ? null : () async {
          final ok = await showDialog<bool>(context: context, builder: (c) => AlertDialog(
            title: const Text('Submit this audit?'),
            content: const Text('You will not be able to change answers after submitting.'),
            actions: [TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
              FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Submit'))],
          ));
          if (ok != true || !context.mounted) return;
          setState(() => _submitting = true);
          final sync = context.read<SyncService>();
          await s.app.submit(s.auditId);
          final row = await s.app.db.auditRow(s.auditId);
          if (!context.mounted) return;
          setState(() => _submitting = false);
          final code = row?['submission_code'];
          final pending = row?['submit_pending'] == 1;
          if (!pending && row?['status'] == 'in_progress') {
            showError(context, sync.lastError ?? 'Submission was not accepted');
            await s.load();
            return;
          }
          await showDialog(context: context, builder: (c) => AlertDialog(
            icon: Icon(pending ? Icons.cloud_upload_outlined : Icons.check_circle, color: pending ? TsgColors.warn : TsgColors.good, size: 48),
            title: Text(pending ? 'Saved, will submit when online' : 'Audit submitted'),
            content: Text(pending
                ? 'Your audit is complete and stored on this phone. It will be uploaded and submitted automatically when you are back online.'
                : 'Submission ID: $code'),
            actions: [FilledButton(onPressed: () => Navigator.pop(c), child: const Text('OK'))],
          ));
          if (context.mounted) Navigator.popUntil(context, (r) => r.isFirst);
        },
      ))),
    );
  }

  Widget _line(IconData i, String k, String v) => Padding(padding: const EdgeInsets.symmetric(vertical: 4), child: Row(children: [
        Icon(i, size: 20, color: TsgColors.muted), const SizedBox(width: 10), Expanded(child: Text(k)), Text(v, style: const TextStyle(fontWeight: FontWeight.w700)),
      ]));
}
