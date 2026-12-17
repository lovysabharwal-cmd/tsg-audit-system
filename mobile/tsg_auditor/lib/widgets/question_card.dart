import 'dart:io';

import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';
import 'package:intl/intl.dart';

import '../config.dart';
import '../screens/camera_screen.dart';
import '../data/models.dart';
import '../services/location_service.dart';
import '../services/validation.dart';
import '../theme.dart';
import 'voice_recorder.dart';

typedef AddEvidence = Future<void> Function({required String kind, required File file, required String mime,
    required String source, String? remarks, double? seconds, String? language, GpsFix? fix});

/// Renders one question with its answer input, N/A, remarks, photos and recordings.
class QuestionCard extends StatefulWidget {
  final Question q;
  final Answer? answer;
  final List<LocalMedia> media;
  final bool readOnly;
  final bool cameraOnly;
  final ValueChanged<Answer?> onAnswer;
  final AddEvidence onAddEvidence;
  final ValueChanged<LocalMedia> onDiscard;
  const QuestionCard({super.key, required this.q, required this.answer, required this.media, required this.readOnly,
      required this.cameraOnly, required this.onAnswer, required this.onAddEvidence, required this.onDiscard});
  @override
  State<QuestionCard> createState() => _QuestionCardState();
}

class _QuestionCardState extends State<QuestionCard> {
  late final _text = TextEditingController(text: _initialText());
  late final _remarks = TextEditingController(text: widget.answer?.remarks ?? '');
  bool _busy = false;

  String _initialText() {
    final v = widget.answer?.v;
    return v == null || v is List ? '' : '$v';
  }

  Question get q => widget.q;

  void _set(dynamic v) => widget.onAnswer(Answer(q.id, {'v': v}, _remarks.text.trim().isEmpty ? null : _remarks.text.trim(), DateTime.now()));

  void _setRemarks() {
    final a = widget.answer;
    if (a == null) {
      if (_remarks.text.trim().isNotEmpty) widget.onAnswer(Answer(q.id, {'v': null}, _remarks.text.trim(), DateTime.now()));
      return;
    }
    widget.onAnswer(Answer(q.id, a.value, _remarks.text.trim().isEmpty ? null : _remarks.text.trim(), DateTime.now()));
  }

  Future<void> _photo(ImageSource src) async {
    final max = q.maxPhotos;
    final count = widget.media.where((m) => m.kind == 'photo').length;
    if (max != null && count >= max) {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('Maximum $max photos for this question')));
      return;
    }
    String? path;
    Future<GpsFix> fixFuture;
    var source = src == ImageSource.camera ? 'camera' : 'gallery';
    if (src == ImageSource.camera) {
      final r = await Navigator.push<Object?>(context, MaterialPageRoute(fullscreenDialog: true, builder: (_) => CameraScreen(hint: q.text)));
      if (!mounted) return;
      if (r is CapturedPhoto) {
        path = r.path;
        fixFuture = r.fix != null ? Future.value(r.fix!) : LocationService.current();
      } else if (r == 'system') {
        final x = await ImagePicker().pickImage(source: ImageSource.camera, maxWidth: AppConfig.maxPhotoDimension.toDouble(),
            maxHeight: AppConfig.maxPhotoDimension.toDouble(), imageQuality: AppConfig.photoQuality, requestFullMetadata: true);
        if (x == null || !mounted) return;
        path = x.path;
        fixFuture = LocationService.current();
      } else {
        return;
      }
    } else {
      final x = await ImagePicker().pickImage(source: src, maxWidth: AppConfig.maxPhotoDimension.toDouble(),
          maxHeight: AppConfig.maxPhotoDimension.toDouble(), imageQuality: AppConfig.photoQuality, requestFullMetadata: true);
      if (x == null || !mounted) return;
      path = x.path;
      fixFuture = LocationService.current();
      source = 'gallery';
    }
    final x = XFile(path);
    final remarks = await showDialog<String>(context: context, barrierDismissible: false, builder: (c) {
      final ctl = TextEditingController();
      return AlertDialog(
        contentPadding: const EdgeInsets.all(12),
        content: Column(mainAxisSize: MainAxisSize.min, children: [
          ClipRRect(borderRadius: BorderRadius.circular(8), child: Image.file(File(x.path), height: 280, fit: BoxFit.contain)),
          const SizedBox(height: 10),
          TextField(controller: ctl, decoration: const InputDecoration(labelText: 'Remark for this photo (optional)')),
        ]),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c), child: const Text('Retake / cancel')),
          FilledButton(onPressed: () => Navigator.pop(c, ctl.text.trim()), child: const Text('Use photo')),
        ],
      );
    });
    if (remarks == null) return;
    setState(() => _busy = true);
    try {
      final lower = x.path.toLowerCase();
      final mime = lower.endsWith('.png') ? 'image/png' : lower.endsWith('.webp') ? 'image/webp' : 'image/jpeg';
      await widget.onAddEvidence(kind: 'photo', file: File(x.path), mime: mime, source: source,
          remarks: remarks.isEmpty ? null : remarks, fix: await fixFuture);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _record() async {
    await showModalBottomSheet(context: context, isScrollControlled: true, isDismissible: false, enableDrag: false,
        builder: (_) => VoiceRecorderSheet(onSaved: (file, secs, lang) =>
            widget.onAddEvidence(kind: 'audio', file: file, mime: 'audio/mp4', source: 'recorder', seconds: secs, language: lang)));
  }

  @override
  Widget build(BuildContext context) {
    final a = widget.answer;
    final ro = widget.readOnly;
    final photos = widget.media.where((m) => m.kind == 'photo').toList();
    final recs = widget.media.where((m) => m.kind == 'audio').toList();
    final ev = EvidenceCount()..photos = photos.length..recordings = recs.length;
    final problems = questionProblems(q, a, ev);
    final passed = a == null || a.na ? null : evaluatePass(q, a.v);
    final wantsPhoto = q.photoRequired || (q.photoOnFail && passed == false) || photos.isNotEmpty;
    final allowGallery = !widget.cameraOnly && !q.cameraOnly;

    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Row(children: [
        Text(q.code, style: const TextStyle(color: TsgColors.muted, fontWeight: FontWeight.w600)),
        const SizedBox(width: 8),
        if (q.mandatory) const Text('Required', style: TextStyle(color: TsgColors.bad, fontSize: 12)),
        if (q.critical) ...[const SizedBox(width: 8), const Icon(Icons.priority_high, size: 16, color: TsgColors.bad), const Text('Critical', style: TextStyle(color: TsgColors.bad, fontSize: 12))],
      ]),
      const SizedBox(height: 6),
      Text(q.text, style: const TextStyle(fontSize: 19, fontWeight: FontWeight.w700, height: 1.3)),
      if (q.helpText != null) Padding(padding: const EdgeInsets.only(top: 4), child: Text(q.helpText!, style: const TextStyle(color: TsgColors.muted))),
      const SizedBox(height: 16),
      if (a?.na == true) const Card(child: ListTile(leading: Icon(Icons.block), title: Text('Marked not applicable')))
      else _input(a, ro),
      if (q.allowNa && !ro) Align(alignment: Alignment.centerLeft, child: TextButton.icon(
          icon: Icon(a?.na == true ? Icons.undo : Icons.block),
          label: Text(a?.na == true ? 'Undo not applicable' : 'Not applicable'),
          onPressed: () => a?.na == true ? widget.onAnswer(null) : widget.onAnswer(Answer(q.id, {'na': true}, null, DateTime.now())))),
      if (wantsPhoto || q.isPhotoType) ...[
        const SizedBox(height: 16),
        Text('Photos${q.minPhotos > 0 ? ' (at least ${q.minPhotos})' : ''}', style: const TextStyle(fontWeight: FontWeight.w700)),
        const SizedBox(height: 8),
        SizedBox(height: 110, child: ListView(scrollDirection: Axis.horizontal, children: [
          for (final m in photos) Padding(padding: const EdgeInsets.only(right: 8), child: _Thumb(m, ro ? null : () => widget.onDiscard(m))),
          if (!ro) _CaptureButton(busy: _busy, onCamera: () => _photo(ImageSource.camera), onGallery: allowGallery ? () => _photo(ImageSource.gallery) : null),
        ])),
      ],
      if (q.voiceRequired || recs.isNotEmpty || (!ro && q.type != 'photo' && q.type != 'multi_photo')) ...[
        const SizedBox(height: 12),
        for (final r in recs) RecordingTile(path: r.path, seconds: r.duration,
            subtitle: r.uploaded ? 'Uploaded' : 'Saved on phone · will upload', onDelete: ro ? null : () => widget.onDiscard(r)),
        if (!ro && (q.voiceRequired || recs.isEmpty))
          OutlinedButton.icon(icon: const Icon(Icons.mic, size: 26), label: Text(q.voiceRequired ? 'Record voice observation (required)' : 'Add voice note'),
              style: OutlinedButton.styleFrom(minimumSize: const Size.fromHeight(54)), onPressed: _record),
      ],
      if (!q.isEvidenceOnly) ...[
        const SizedBox(height: 12),
        TextField(controller: _remarks, readOnly: ro, maxLines: 2, onChanged: (_) => _setRemarks(),
            decoration: InputDecoration(labelText: q.remarksRequired ? 'Remarks (required)' : 'Remarks (optional)')),
      ],
      if (problems.isNotEmpty && !ro) Padding(padding: const EdgeInsets.only(top: 12),
          child: Text(problems.join(' · '), style: const TextStyle(color: TsgColors.warn, fontWeight: FontWeight.w600))),
    ]);
  }

  Widget _input(Answer? a, bool ro) {
    final v = a?.v;
    switch (q.type) {
      case 'yes_no':
        return Row(children: [
          for (final (val, label, color) in [('yes', 'Yes', TsgColors.good), ('no', 'No', TsgColors.bad)])
            Expanded(child: Padding(padding: const EdgeInsets.symmetric(horizontal: 4), child: _BigChoice(
                label: label, selected: v == val, color: color, onTap: ro ? null : () => _set(val)))),
        ]);
      case 'multiple_choice':
      case 'dropdown':
        final multi = q.config['multi'] == true;
        final selected = multi ? ((v as List?) ?? []).map((e) => '$e').toSet() : {if (v != null) '$v'};
        if (q.type == 'dropdown' && q.options.length > 6) {
          return DropdownButtonFormField<String>(initialValue: v?.toString(), isExpanded: true,
              items: [for (final o in q.options) DropdownMenuItem(value: '${o['value']}', child: Text('${o['label']}'))],
              onChanged: ro ? null : (x) => _set(x), decoration: const InputDecoration(labelText: 'Select'));
        }
        return Column(children: [
          for (final o in q.options)
            Padding(padding: const EdgeInsets.only(bottom: 8), child: _BigChoice(label: '${o['label']}', selected: selected.contains('${o['value']}'),
                color: TsgColors.brand, check: multi, onTap: ro ? null : () {
                  if (multi) {
                    final s = {...selected};
                    s.contains('${o['value']}') ? s.remove('${o['value']}') : s.add('${o['value']}');
                    _set(s.toList());
                  } else {
                    _set(o['value']);
                  }
                })),
        ]);
      case 'rating':
        final lo = (q.config['min'] as num?)?.toInt() ?? 1, hi = (q.config['max'] as num?)?.toInt() ?? 5;
        return Wrap(spacing: 8, runSpacing: 8, children: [
          for (var i = lo; i <= hi; i++)
            SizedBox(width: 56, height: 56, child: _BigChoice(label: '$i', selected: v == i, color: TsgColors.brand, onTap: ro ? null : () => _set(i))),
        ]);
      case 'numeric':
        return TextField(controller: _text, readOnly: ro, keyboardType: const TextInputType.numberWithOptions(decimal: true, signed: true),
            style: const TextStyle(fontSize: 20), decoration: InputDecoration(labelText: 'Enter a number', suffixText: q.config['unit']),
            onChanged: (s) => _set(num.tryParse(s.trim())));
      case 'text':
      case 'observation':
        return TextField(controller: _text, readOnly: ro, maxLines: q.type == 'observation' ? 5 : 2, textCapitalization: TextCapitalization.sentences,
            decoration: const InputDecoration(hintText: 'Type your answer'), onChanged: (s) => _set(s));
      case 'datetime':
        final dt = v == null ? null : DateTime.tryParse('$v')?.toLocal();
        return OutlinedButton.icon(icon: const Icon(Icons.event), label: Text(dt == null ? 'Pick date and time' : DateFormat('d MMM yyyy, h:mm a').format(dt)),
            onPressed: ro ? null : () async {
              final now = DateTime.now();
              final d = await showDatePicker(context: context, firstDate: DateTime(now.year - 2), lastDate: DateTime(now.year + 2), initialDate: dt ?? now);
              if (d == null || !mounted) return;
              final t = await showTimePicker(context: context, initialTime: TimeOfDay.fromDateTime(dt ?? now));
              if (t == null) return;
              _set(DateTime(d.year, d.month, d.day, t.hour, t.minute).toUtc().toIso8601String());
            });
      default:
        return const SizedBox.shrink(); // photo / voice: the evidence is the answer
    }
  }
}

class _BigChoice extends StatelessWidget {
  final String label;
  final bool selected;
  final Color color;
  final bool check;
  final VoidCallback? onTap;
  const _BigChoice({required this.label, required this.selected, required this.color, this.onTap, this.check = false});
  @override
  Widget build(BuildContext context) => AnimatedContainer(
        duration: const Duration(milliseconds: 220), curve: Curves.easeOut,
        decoration: BoxDecoration(borderRadius: BorderRadius.circular(12),
            boxShadow: selected ? [BoxShadow(color: color.withValues(alpha: .45), blurRadius: 16, spreadRadius: -4)] : null),
        child: Material(
        color: selected ? color : Theme.of(context).colorScheme.surface,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12), side: BorderSide(color: selected ? color : context.borderColor, width: 1.5)),
        child: InkWell(borderRadius: BorderRadius.circular(12), onTap: onTap, child: Container(
          constraints: const BoxConstraints(minHeight: 52), alignment: Alignment.center, padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
          child: Row(mainAxisAlignment: MainAxisAlignment.center, children: [
            if (check) Padding(padding: const EdgeInsets.only(right: 8), child: Icon(selected ? Icons.check_box : Icons.check_box_outline_blank, color: selected ? Colors.white : TsgColors.muted)),
            Flexible(child: Text(label, textAlign: TextAlign.center, style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600, color: selected ? Colors.white : context.textColor))),
          ]),
        ))),
      );
}

class _Thumb extends StatelessWidget {
  final LocalMedia m;
  final VoidCallback? onDelete;
  const _Thumb(this.m, this.onDelete);
  @override
  Widget build(BuildContext context) {
    final local = m.path.isNotEmpty && File(m.path).existsSync();
    return Stack(children: [
      ClipRRect(borderRadius: BorderRadius.circular(8), child: Container(width: 110, height: 110, color: context.surface2,
          child: local ? GestureDetector(onTap: () => showDialog(context: context, builder: (_) => Dialog(child: Column(mainAxisSize: MainAxisSize.min, children: [
                Image.file(File(m.path)), if (m.remarks != null) Padding(padding: const EdgeInsets.all(10), child: Text(m.remarks!))]))),
              child: Image.file(File(m.path), fit: BoxFit.cover, cacheWidth: 300))
              : const Icon(Icons.cloud_done_outlined, color: TsgColors.muted))),
      Positioned(left: 4, bottom: 4, child: Icon(m.uploaded ? Icons.cloud_done : Icons.cloud_upload_outlined, size: 18,
          color: m.uploaded ? Colors.white : TsgColors.accent, shadows: const [Shadow(blurRadius: 3)])),
      if (onDelete != null) Positioned(right: 0, top: 0, child: IconButton(icon: const Icon(Icons.close, color: Colors.white, shadows: [Shadow(blurRadius: 4)]),
          onPressed: () async {
            final ok = await showDialog<bool>(context: context, builder: (c) => AlertDialog(title: const Text('Remove this photo?'), actions: [
              TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Keep')), FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Remove'))]));
            if (ok == true) onDelete!();
          })),
    ]);
  }
}

class _CaptureButton extends StatelessWidget {
  final bool busy;
  final VoidCallback onCamera;
  final VoidCallback? onGallery;
  const _CaptureButton({required this.busy, required this.onCamera, this.onGallery});
  @override
  Widget build(BuildContext context) => Row(children: [
        _box(context, busy ? null : onCamera, Icons.photo_camera, 'Camera'),
        if (onGallery != null) ...[const SizedBox(width: 8), _box(context, busy ? null : onGallery, Icons.photo_library_outlined, 'Gallery')],
      ]);
  Widget _box(BuildContext c, VoidCallback? f, IconData i, String l) => Material(color: TsgColors.brand.withValues(alpha: .08), borderRadius: BorderRadius.circular(8),
      child: InkWell(onTap: f, borderRadius: BorderRadius.circular(8), child: SizedBox(width: 110, height: 110, child: Column(mainAxisAlignment: MainAxisAlignment.center, children: [
        busy ? const CircularProgressIndicator() : Icon(i, size: 38, color: TsgColors.brand), const SizedBox(height: 6), Text(l, style: const TextStyle(color: TsgColors.brand, fontWeight: FontWeight.w600))]))));
}
