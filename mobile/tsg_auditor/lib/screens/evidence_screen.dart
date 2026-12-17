import 'dart:io';

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../theme.dart';
import '../widgets/common.dart';
import '../widgets/fx.dart';
import '../widgets/voice_recorder.dart';
import 'questionnaire_screen.dart';

/// All photos and voice notes captured in this audit, with their upload state.
class EvidenceScreen extends StatelessWidget {
  final int initialTab;
  const EvidenceScreen({super.key, this.initialTab = 0});
  @override
  Widget build(BuildContext context) {
    final s = context.watch<AuditSession>();
    final photos = s.media.where((m) => m.kind == 'photo' && !m.deleted).toList();
    final recs = s.media.where((m) => m.kind == 'audio' && !m.deleted).toList();
    final qText = {for (final q in s.pkg!.allQuestions) q.id: '${q.code} · ${q.text}'};
    return DefaultTabController(
      length: 2, initialIndex: initialTab,
      child: Builder(builder: (context) {
        final tab = DefaultTabController.of(context);
        return Scaffold(
          appBar: AppBar(title: const Text('Evidence'), bottom: PreferredSize(preferredSize: const Size.fromHeight(112), child: Column(children: [
            AnimatedBuilder(animation: tab, builder: (_, __) => ExecutionSteps(tab.index == 0 ? AuditStep.photos : AuditStep.voice)),
            TabBar(indicatorColor: TsgColors.cyan, tabs: [Tab(text: 'Photos (${photos.length})'), Tab(text: 'Voice notes (${recs.length})')]),
          ]))),
          body: Column(children: [
            const SyncBanner(),
            Expanded(child: TabBarView(children: [
              photos.isEmpty ? const _Empty(Icons.photo_camera_outlined, 'No photos yet. Add them from the questions that ask for evidence.')
                  : GridView.builder(
                      padding: const EdgeInsets.all(12),
                      gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(crossAxisCount: 3, mainAxisSpacing: 8, crossAxisSpacing: 8),
                      itemCount: photos.length,
                      itemBuilder: (_, i) {
                        final m = photos[i];
                        final local = m.path.isNotEmpty && File(m.path).existsSync();
                        return GestureDetector(
                          onTap: !local ? null : () => showDialog(context: context, builder: (_) => Dialog(child: Column(mainAxisSize: MainAxisSize.min, children: [
                            Image.file(File(m.path)),
                            Padding(padding: const EdgeInsets.all(12), child: Text([qText[m.questionId] ?? 'General', if (m.remarks != null) m.remarks!].join('\n'))),
                          ]))),
                          child: ClipRRect(borderRadius: BorderRadius.circular(12), child: Stack(fit: StackFit.expand, children: [
                            Container(color: context.surface2, child: local ? Image.file(File(m.path), fit: BoxFit.cover, cacheWidth: 300)
                                : const Icon(Icons.cloud_done_outlined, color: TsgColors.muted)),
                            Positioned(left: 6, bottom: 6, child: Container(
                              padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                              decoration: BoxDecoration(color: Colors.black54, borderRadius: BorderRadius.circular(10)),
                              child: Row(mainAxisSize: MainAxisSize.min, children: [
                                Icon(m.uploaded ? Icons.cloud_done : Icons.cloud_upload_outlined, size: 13, color: m.uploaded ? TsgColors.good : TsgColors.warn),
                                const SizedBox(width: 3),
                                Text(m.uploaded ? 'Uploaded' : 'Waiting', style: const TextStyle(color: Colors.white, fontSize: 10)),
                              ]))),
                          ])),
                        );
                      }),
              recs.isEmpty ? const _Empty(Icons.mic_none, 'No voice notes yet. Record them from any question.')
                  : ListView(padding: const EdgeInsets.all(12), children: [
                      for (final m in recs) Padding(padding: const EdgeInsets.only(bottom: 8), child: GlassCard(padding: const EdgeInsets.symmetric(horizontal: 12),
                          child: RecordingTile(path: m.path, seconds: m.duration,
                              subtitle: '${qText[m.questionId] ?? 'General'}${m.uploaded ? '' : ' · waiting to upload'}'))),
                    ]),
            ])),
          ]),
        );
      }),
    );
  }
}

class _Empty extends StatelessWidget {
  final IconData icon;
  final String text;
  const _Empty(this.icon, this.text);
  @override
  Widget build(BuildContext context) => Center(child: Padding(padding: const EdgeInsets.all(32), child: Column(mainAxisSize: MainAxisSize.min, children: [
        Icon(icon, size: 44, color: TsgColors.muted), const SizedBox(height: 12),
        Text(text, textAlign: TextAlign.center, style: const TextStyle(color: TsgColors.muted)),
      ])));
}
