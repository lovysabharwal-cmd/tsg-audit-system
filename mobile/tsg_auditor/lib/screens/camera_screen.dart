import 'dart:async';

import 'package:camera/camera.dart';
import 'package:flutter/material.dart';
import 'package:intl/intl.dart';

import '../services/location_service.dart';
import '../theme.dart';
import '../widgets/fx.dart';

class CapturedPhoto {
  final String path;
  final GpsFix? fix;
  CapturedPhoto(this.path, this.fix);
}

/// Full-screen evidence camera: live GPS status, time stamp, flash and lens switch.
/// Returns a [CapturedPhoto], or null if cancelled. Throws [CameraException] if no camera is usable
/// so the caller can fall back to the system camera.
class CameraScreen extends StatefulWidget {
  final String? hint;
  const CameraScreen({super.key, this.hint});
  @override
  State<CameraScreen> createState() => _CameraScreenState();
}

class _CameraScreenState extends State<CameraScreen> with WidgetsBindingObserver {
  List<CameraDescription> _cams = [];
  CameraController? _ctl;
  int _camIndex = 0;
  FlashMode _flash = FlashMode.auto;
  GpsFix? _fix;
  bool _locating = true, _shooting = false, _flashAnim = false;
  String? _error;
  late Timer _clock;
  DateTime _now = DateTime.now();

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _clock = Timer.periodic(const Duration(seconds: 1), (_) => setState(() => _now = DateTime.now()));
    _init();
    _locate();
  }

  Future<void> _locate() async {
    setState(() => _locating = true);
    final f = await LocationService.current();
    if (mounted) setState(() { _fix = f.ok ? f : null; _locating = false; });
  }

  Future<void> _init() async {
    try {
      _cams = await availableCameras();
      if (_cams.isEmpty) throw CameraException('none', 'No camera found');
      _camIndex = _cams.indexWhere((c) => c.lensDirection == CameraLensDirection.back).clamp(0, _cams.length - 1);
      await _open();
    } catch (e) {
      if (mounted) setState(() => _error = e is CameraException ? (e.description ?? e.code) : '$e');
    }
  }

  Future<void> _open() async {
    final old = _ctl;
    _ctl = null;
    if (mounted) setState(() {});
    await old?.dispose();
    final c = CameraController(_cams[_camIndex], ResolutionPreset.veryHigh, enableAudio: false, imageFormatGroup: ImageFormatGroup.jpeg);
    await c.initialize();
    try { await c.setFlashMode(_flash); } catch (_) {}
    if (!mounted) { await c.dispose(); return; }
    setState(() => _ctl = c);
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    final c = _ctl;
    if (c == null || !c.value.isInitialized) return;
    if (state == AppLifecycleState.inactive) {
      c.dispose();
      _ctl = null;
    } else if (state == AppLifecycleState.resumed) {
      _open();
    }
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _clock.cancel();
    _ctl?.dispose();
    super.dispose();
  }

  Future<void> _shoot() async {
    final c = _ctl;
    if (c == null || _shooting) return;
    setState(() { _shooting = true; _flashAnim = true; });
    Future.delayed(const Duration(milliseconds: 120), () => mounted ? setState(() => _flashAnim = false) : null);
    try {
      final x = await c.takePicture();
      if (mounted) Navigator.pop(context, CapturedPhoto(x.path, _fix));
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('Could not take the photo: $e')));
        setState(() => _shooting = false);
      }
    }
  }

  Future<void> _cycleFlash() async {
    const order = [FlashMode.auto, FlashMode.always, FlashMode.off];
    _flash = order[(order.indexOf(_flash) + 1) % order.length];
    try { await _ctl?.setFlashMode(_flash); } catch (_) {}
    setState(() {});
  }

  @override
  Widget build(BuildContext context) {
    final c = _ctl;
    return Scaffold(
      backgroundColor: Colors.black,
      body: Stack(fit: StackFit.expand, children: [
        if (_error != null)
          Center(child: Padding(padding: const EdgeInsets.all(24), child: Column(mainAxisSize: MainAxisSize.min, children: [
            const Icon(Icons.no_photography_outlined, color: Colors.white70, size: 48),
            const SizedBox(height: 12),
            Text('Camera unavailable: $_error', style: const TextStyle(color: Colors.white), textAlign: TextAlign.center),
            const SizedBox(height: 16),
            FilledButton(onPressed: () => Navigator.pop(context, 'system'), child: const Text('Use phone camera instead')),
          ])))
        else if (c == null || !c.value.isInitialized)
          const Center(child: CircularProgressIndicator())
        else
          Center(child: AspectRatio(aspectRatio: 1 / c.value.aspectRatio, child: CameraPreview(c))),
        // rule-of-thirds grid
        if (c != null) IgnorePointer(child: CustomPaint(painter: _GridPainter())),
        AnimatedOpacity(opacity: _flashAnim ? .7 : 0, duration: const Duration(milliseconds: 100), child: const ColoredBox(color: Colors.white)),
        // top bar
        SafeArea(child: Padding(padding: const EdgeInsets.all(12), child: Row(children: [
          _Glass(child: IconButton(icon: const Icon(Icons.close, color: Colors.white), onPressed: () => Navigator.pop(context))),
          const Spacer(),
          GestureDetector(onTap: _locate, child: GpsBadge(accuracy: _fix?.accuracy, searching: _locating)),
          const Spacer(),
          _Glass(child: IconButton(onPressed: _cycleFlash, icon: Icon(switch (_flash) { FlashMode.always => Icons.flash_on, FlashMode.off => Icons.flash_off, _ => Icons.flash_auto }, color: Colors.white))),
        ]))),
        // bottom controls
        Align(alignment: Alignment.bottomCenter, child: SafeArea(child: Padding(padding: const EdgeInsets.fromLTRB(20, 0, 20, 20), child: Column(mainAxisSize: MainAxisSize.min, children: [
          if (widget.hint != null) Padding(padding: const EdgeInsets.only(bottom: 12), child: _Glass(child: Padding(padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
              child: Text(widget.hint!, style: const TextStyle(color: Colors.white, fontSize: 13), maxLines: 2, overflow: TextOverflow.ellipsis, textAlign: TextAlign.center)))),
          Text('${DateFormat('d MMM yyyy, h:mm:ss a').format(_now)}${_fix != null ? '  ·  ${_fix!.latitude!.toStringAsFixed(5)}, ${_fix!.longitude!.toStringAsFixed(5)}' : ''}',
              style: const TextStyle(color: Colors.white70, fontSize: 12, fontFeatures: [FontFeature.tabularFigures()])),
          const SizedBox(height: 16),
          Row(mainAxisAlignment: MainAxisAlignment.spaceEvenly, children: [
            const SizedBox(width: 52),
            GestureDetector(
              onTap: _shoot,
              child: AnimatedScale(scale: _shooting ? .88 : 1, duration: const Duration(milliseconds: 120), child: Container(
                width: 78, height: 78, padding: const EdgeInsets.all(5),
                decoration: BoxDecoration(shape: BoxShape.circle, gradient: TsgColors.gradient,
                    boxShadow: [BoxShadow(color: TsgColors.cyan.withValues(alpha: .55), blurRadius: 22)]),
                child: Container(decoration: BoxDecoration(shape: BoxShape.circle, color: Colors.white, border: Border.all(color: Colors.black26, width: 2)),
                    child: _shooting ? const Padding(padding: EdgeInsets.all(22), child: CircularProgressIndicator(strokeWidth: 3)) : null),
              )),
            ),
            _Glass(child: IconButton(icon: const Icon(Icons.cameraswitch_outlined, color: Colors.white), tooltip: 'Switch camera',
                onPressed: _cams.length < 2 ? null : () { _camIndex = (_camIndex + 1) % _cams.length; _open(); })),
          ]),
        ]))))
      ]),
    );
  }
}

class _Glass extends StatelessWidget {
  final Widget child;
  const _Glass({required this.child});
  @override
  Widget build(BuildContext context) => Container(
      decoration: BoxDecoration(color: Colors.black.withValues(alpha: .45), borderRadius: BorderRadius.circular(30), border: Border.all(color: Colors.white24)),
      child: child);
}

class _GridPainter extends CustomPainter {
  @override
  void paint(Canvas canvas, Size s) {
    final p = Paint()..color = Colors.white.withValues(alpha: .18)..strokeWidth = 1;
    for (var i = 1; i < 3; i++) {
      canvas.drawLine(Offset(s.width * i / 3, 0), Offset(s.width * i / 3, s.height), p);
      canvas.drawLine(Offset(0, s.height * i / 3), Offset(s.width, s.height * i / 3), p);
    }
  }
  @override
  bool shouldRepaint(_) => false;
}
