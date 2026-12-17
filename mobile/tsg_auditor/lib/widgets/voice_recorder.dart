import 'dart:async';
import 'dart:io';

import 'package:audioplayers/audioplayers.dart';
import 'package:flutter/material.dart';
import 'package:path/path.dart' as p;
import 'package:path_provider/path_provider.dart';
import 'package:record/record.dart';
import 'package:uuid/uuid.dart';

import '../theme.dart';

/// Record → pause/resume → stop → play back → keep or discard. Calls [onSaved] with the file when kept.
class VoiceRecorderSheet extends StatefulWidget {
  final Future<void> Function(File file, double seconds, String language) onSaved;
  const VoiceRecorderSheet({super.key, required this.onSaved});
  @override
  State<VoiceRecorderSheet> createState() => _VoiceRecorderSheetState();
}

enum _St { ready, recording, paused, stopped }

class _VoiceRecorderSheetState extends State<VoiceRecorderSheet> {
  final _rec = AudioRecorder();
  final _player = AudioPlayer();
  _St _st = _St.ready;
  String? _path;
  Duration _elapsed = Duration.zero;
  Timer? _timer;
  bool _playing = false, _saving = false;
  String _lang = 'en';
  StreamSubscription<Amplitude>? _ampSub;
  final List<double> _levels = List.filled(36, 0.0, growable: true);

  @override
  void initState() {
    super.initState();
    _player.onPlayerComplete.listen((_) => mounted ? setState(() => _playing = false) : null);
  }

  @override
  void dispose() {
    _timer?.cancel();
    _ampSub?.cancel();
    _rec.dispose();
    _player.dispose();
    super.dispose();
  }

  void _tick() => _timer = Timer.periodic(const Duration(seconds: 1), (_) => setState(() => _elapsed += const Duration(seconds: 1)));

  Future<void> _start() async {
    if (!await _rec.hasPermission()) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Microphone permission is needed to record')));
      return;
    }
    final dir = await getTemporaryDirectory();
    _path = p.join(dir.path, '${const Uuid().v4()}.m4a');
    // AAC mono at 64 kbps: clear speech at roughly 0.5 MB per minute.
    await _rec.start(const RecordConfig(encoder: AudioEncoder.aacLc, bitRate: 64000, sampleRate: 22050, numChannels: 1), path: _path!);
    _elapsed = Duration.zero;
    _tick();
    _ampSub?.cancel();
    _ampSub = _rec.onAmplitudeChanged(const Duration(milliseconds: 90)).listen((a) {
      if (!mounted || _st != _St.recording) return;
      // dBFS (-60..0) -> 0..1
      final v = ((a.current + 60) / 60).clamp(0.0, 1.0);
      setState(() { _levels.removeAt(0); _levels.add(v); });
    });
    setState(() => _st = _St.recording);
  }

  Future<void> _pause() async { await _rec.pause(); _timer?.cancel(); setState(() => _st = _St.paused); }
  Future<void> _resume() async { await _rec.resume(); _tick(); setState(() => _st = _St.recording); }
  Future<void> _stop() async { _path = await _rec.stop() ?? _path; _timer?.cancel(); setState(() => _st = _St.stopped); }

  Future<void> _togglePlay() async {
    if (_playing) {
      await _player.stop();
      setState(() => _playing = false);
    } else {
      await _player.play(DeviceFileSource(_path!));
      setState(() => _playing = true);
    }
  }

  Future<void> _discard() async {
    await _player.stop();
    if (_path != null) { try { await File(_path!).delete(); } catch (_) {} }
    setState(() { _st = _St.ready; _path = null; _elapsed = Duration.zero; _playing = false; });
  }

  String get _time => '${_elapsed.inMinutes.toString().padLeft(2, '0')}:${(_elapsed.inSeconds % 60).toString().padLeft(2, '0')}';

  @override
  Widget build(BuildContext context) {
    final recording = _st == _St.recording;
    return SafeArea(child: Padding(padding: const EdgeInsets.fromLTRB(20, 16, 20, 20), child: Column(mainAxisSize: MainAxisSize.min, children: [
      const Text('Voice observation', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
      const SizedBox(height: 8),
      SegmentedButton<String>(segments: const [ButtonSegment(value: 'en', label: Text('English')), ButtonSegment(value: 'hi', label: Text('हिन्दी'))],
          selected: {_lang}, onSelectionChanged: _st == _St.ready ? (v) => setState(() => _lang = v.first) : null),
      const SizedBox(height: 18),
      SizedBox(height: 64, width: double.infinity, child: CustomPaint(painter: _WavePainter(_levels, recording))),
      const SizedBox(height: 10),
      Text(_time, style: TextStyle(fontSize: 44, fontWeight: FontWeight.w300, color: recording ? TsgColors.cyan : null, fontFeatures: const [FontFeature.tabularFigures()])),
      Text(switch (_st) { _St.ready => 'Tap the microphone to start', _St.recording => 'Recording…', _St.paused => 'Paused', _St.stopped => 'Listen back, then keep or re-record' },
          style: const TextStyle(color: TsgColors.muted)),
      const SizedBox(height: 18),
      if (_st != _St.stopped) Row(mainAxisAlignment: MainAxisAlignment.center, children: [
        if (_st != _St.ready) _RoundBtn(icon: recording ? Icons.pause : Icons.play_arrow, label: recording ? 'Pause' : 'Resume', onTap: recording ? _pause : _resume),
        const SizedBox(width: 24),
        _RoundBtn(icon: _st == _St.ready ? Icons.mic : Icons.stop, label: _st == _St.ready ? 'Record' : 'Stop', big: true, color: TsgColors.bad,
            onTap: _st == _St.ready ? _start : _stop),
      ]),
      if (_st == _St.stopped) ...[
        Row(mainAxisAlignment: MainAxisAlignment.center, children: [
          _RoundBtn(icon: _playing ? Icons.stop : Icons.play_arrow, label: _playing ? 'Stop' : 'Play', onTap: _togglePlay),
          const SizedBox(width: 24),
          _RoundBtn(icon: Icons.delete_outline, label: 'Re-record', onTap: _discard),
        ]),
        const SizedBox(height: 16),
        SizedBox(width: double.infinity, child: FilledButton.icon(icon: const Icon(Icons.check), label: Text(_saving ? 'Saving…' : 'Keep recording'),
            onPressed: _saving ? null : () async {
              setState(() => _saving = true);
              await _player.stop();
              await widget.onSaved(File(_path!), _elapsed.inMilliseconds / 1000, _lang);
              if (context.mounted) Navigator.pop(context);
            })),
      ],
    ])));
  }
}

class _WavePainter extends CustomPainter {
  final List<double> levels;
  final bool live;
  _WavePainter(this.levels, this.live);
  @override
  void paint(Canvas canvas, Size size) {
    final n = levels.length;
    final w = size.width / n;
    final shader = const LinearGradient(colors: [TsgColors.brand, TsgColors.cyan, TsgColors.ai]).createShader(Offset.zero & size);
    final p = Paint()..shader = shader..strokeCap = StrokeCap.round..strokeWidth = (w * .55).clamp(2, 6);
    for (var i = 0; i < n; i++) {
      final h = 4 + levels[i] * (size.height - 4) * (live ? 1 : .5);
      final x = i * w + w / 2;
      canvas.drawLine(Offset(x, size.height / 2 - h / 2), Offset(x, size.height / 2 + h / 2), p);
    }
  }
  @override
  bool shouldRepaint(_WavePainter old) => true;
}

class _RoundBtn extends StatelessWidget {
  final IconData icon;
  final String label;
  final VoidCallback onTap;
  final bool big;
  final Color? color;
  const _RoundBtn({required this.icon, required this.label, required this.onTap, this.big = false, this.color});
  @override
  Widget build(BuildContext context) => Column(children: [
        Material(color: color ?? TsgColors.brand, shape: const CircleBorder(), elevation: big ? 8 : 0, shadowColor: (color ?? TsgColors.brand).withValues(alpha: .6), child: InkWell(customBorder: const CircleBorder(), onTap: onTap,
            child: Padding(padding: EdgeInsets.all(big ? 24 : 16), child: Icon(icon, color: Colors.white, size: big ? 40 : 28)))),
        const SizedBox(height: 6), Text(label),
      ]);
}

/// Inline player for a saved local recording.
class RecordingTile extends StatefulWidget {
  final String path;
  final double? seconds;
  final String? subtitle;
  final VoidCallback? onDelete;
  const RecordingTile({super.key, required this.path, this.seconds, this.subtitle, this.onDelete});
  @override
  State<RecordingTile> createState() => _RecordingTileState();
}

class _RecordingTileState extends State<RecordingTile> {
  final _p = AudioPlayer();
  bool _playing = false;
  @override
  void initState() {
    super.initState();
    _p.onPlayerComplete.listen((_) => mounted ? setState(() => _playing = false) : null);
  }
  @override
  void dispose() { _p.dispose(); super.dispose(); }

  @override
  Widget build(BuildContext context) {
    final local = widget.path.isNotEmpty && File(widget.path).existsSync();
    return ListTile(
      contentPadding: EdgeInsets.zero,
      leading: IconButton.filledTonal(icon: Icon(_playing ? Icons.stop : Icons.play_arrow), onPressed: !local ? null : () async {
        if (_playing) { await _p.stop(); } else { await _p.play(DeviceFileSource(widget.path)); }
        setState(() => _playing = !_playing);
      }),
      title: Text('Recording${widget.seconds != null ? ' · ${widget.seconds!.round()} s' : ''}'),
      subtitle: Text(widget.subtitle ?? (local ? '' : 'Stored on server')),
      trailing: widget.onDelete == null ? null : IconButton(icon: const Icon(Icons.delete_outline), onPressed: widget.onDelete),
    );
  }
}
