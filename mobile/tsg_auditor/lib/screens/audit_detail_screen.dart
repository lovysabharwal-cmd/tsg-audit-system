import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart';
import 'package:provider/provider.dart';
import 'package:url_launcher/url_launcher.dart';

import '../data/models.dart';
import '../services/location_service.dart';
import '../state/app_state.dart';
import '../theme.dart';
import '../widgets/common.dart';
import 'questionnaire_screen.dart';

class AuditDetailScreen extends StatefulWidget {
  final String auditId;
  const AuditDetailScreen({super.key, required this.auditId});
  @override
  State<AuditDetailScreen> createState() => _AuditDetailScreenState();
}

class _AuditDetailScreenState extends State<AuditDetailScreen> {
  AuditPackage? _pkg;
  String _status = 'assigned';
  bool _loading = true, _starting = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final s = context.read<AppState>();
    var pkg = await s.db.package(widget.auditId);
    if (pkg == null) {
      try {
        await s.downloadPackage(widget.auditId);
        pkg = await s.db.package(widget.auditId);
      } catch (e) {
        _error = 'This audit has not been downloaded yet. Connect to the internet once to download it. ($e)';
      }
    }
    final row = await s.db.auditRow(widget.auditId);
    if (!mounted) return;
    setState(() { _pkg = pkg; _status = (row?['status'] as String?) ?? 'assigned'; _loading = false; });
  }

  Future<void> _start() async {
    final pkg = _pkg!;
    final s = context.read<AppState>();
    setState(() => _starting = true);
    try {
      final loc = pkg.location;
      final geofenceOn = pkg.settings['geofence_enabled'] != false && loc['latitude'] != null;
      final fix = await LocationService.current();
      String? reason;
      if (geofenceOn) {
        final radius = (loc['geofence_radius_m'] as num?)?.toDouble() ?? 200;
        if (!fix.ok) {
          reason = await _askReason('Location unavailable', '${fix.error}. You can still start, and TSG will see that location could not be verified.');
          if (reason == null) return;
        } else {
          final d = LocationService.distanceM(fix.latitude!, fix.longitude!, (loc['latitude'] as num).toDouble(), (loc['longitude'] as num).toDouble());
          final tolerance = (fix.accuracy ?? 0).clamp(0, 100);
          if (d > radius + tolerance) {
            if (pkg.settings['geofence_block_start'] == true) {
              if (mounted) showError(context, 'You are ${d.round()} m from ${loc['name']}. Move within ${radius.round()} m to start.');
              return;
            }
            reason = await _askReason('You seem to be away from the store',
                'Your location is about ${d.round()} m from ${loc['name']} (allowed ${radius.round()} m). This will be recorded as a location exception.');
            if (reason == null) return;
          }
        }
      }
      await s.startAudit(widget.auditId, exceptionReason: reason);
      if (!mounted) return;
      setState(() => _status = 'in_progress');
      _open();
    } catch (e) {
      if (mounted) showError(context, e);
    } finally {
      if (mounted) setState(() => _starting = false);
    }
  }

  Future<String?> _askReason(String title, String body) {
    final c = TextEditingController();
    return showDialog<String>(context: context, builder: (ctx) => AlertDialog(
      title: Row(children: [const Icon(Icons.warning_amber, color: TsgColors.warn), const SizedBox(width: 8), Expanded(child: Text(title))]),
      content: Column(mainAxisSize: MainAxisSize.min, children: [
        Text(body), const SizedBox(height: 12),
        TextField(controller: c, decoration: const InputDecoration(labelText: 'Reason (required)'), maxLines: 2),
      ]),
      actions: [TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
        FilledButton(onPressed: () { if (c.text.trim().isNotEmpty) Navigator.pop(ctx, c.text.trim()); }, child: const Text('Start anyway'))],
    ));
  }

  void _open() => Navigator.push(context, MaterialPageRoute(builder: (_) => QuestionnaireScreen(auditId: widget.auditId)))
      .then((_) => _load());

  @override
  Widget build(BuildContext context) {
    if (_loading) return const Scaffold(body: Center(child: CircularProgressIndicator()));
    final pkg = _pkg;
    if (pkg == null) return Scaffold(appBar: AppBar(), body: Padding(padding: const EdgeInsets.all(24), child: Text(_error ?? 'Not available')));
    final a = pkg.card;
    final loc = pkg.location;
    final hasGps = loc['latitude'] != null;
    final qCount = pkg.allQuestions.length;
    final editable = ['in_progress', 'returned'].contains(_status);

    return Scaffold(
      appBar: AppBar(title: Text(a['audit_code'])),
      body: ListView(padding: const EdgeInsets.all(14), children: [
        Row(children: [Expanded(child: Text(loc['name'], style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w800))), StatusChip(_status)]),
        Text('${pkg.client['name']}${a['brand_name'] != null ? ' · ${a['brand_name']}' : ''}', style: const TextStyle(color: TsgColors.muted)),
        const SizedBox(height: 12),
        if (pkg.returnComment != null && _status == 'returned')
          Card(color: TsgColors.bad.withValues(alpha: .07), child: ListTile(leading: const Icon(Icons.reply, color: TsgColors.bad),
              title: const Text('Returned for correction', style: TextStyle(fontWeight: FontWeight.w700)), subtitle: Text(pkg.returnComment!))),
        if (hasGps) ...[
          const SizedBox(height: 8),
          ClipRRect(borderRadius: BorderRadius.circular(12), child: SizedBox(height: 170, child: FlutterMap(
            options: MapOptions(initialCenter: LatLng((loc['latitude'] as num).toDouble(), (loc['longitude'] as num).toDouble()), initialZoom: 15,
                interactionOptions: const InteractionOptions(flags: InteractiveFlag.pinchZoom | InteractiveFlag.drag)),
            children: [
              TileLayer(urlTemplate: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png', userAgentPackageName: 'com.tsg.auditor'),
              CircleLayer(circles: [CircleMarker(point: LatLng((loc['latitude'] as num).toDouble(), (loc['longitude'] as num).toDouble()),
                  radius: ((loc['geofence_radius_m'] as num?) ?? 200).toDouble(), useRadiusInMeter: true,
                  color: TsgColors.brand.withValues(alpha: .12), borderColor: TsgColors.brand, borderStrokeWidth: 1.5)]),
              MarkerLayer(markers: [Marker(point: LatLng((loc['latitude'] as num).toDouble(), (loc['longitude'] as num).toDouble()),
                  child: const Icon(Icons.location_on, color: TsgColors.bad, size: 36))]),
            ],
          ))),
        ],
        const SizedBox(height: 12),
        Card(child: Padding(padding: const EdgeInsets.all(14), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          _row('Audit type', a['audit_type']),
          _row('Address', [loc['address'], loc['city'], loc['state'], loc['pincode']].where((x) => x != null && '$x'.isNotEmpty).join(', ')),
          _row('Store code', loc['code']),
          _row('Scheduled', fmtDate(a['scheduled_date'])),
          _row('Deadline', fmtDateTime(a['due_at'])),
          if (loc['contact_name'] != null) _row('Contact', '${loc['contact_name']} ${loc['contact_phone'] ?? ''}'),
          _row('Questionnaire', '$qCount questions in ${pkg.sections.length} sections'),
          if (pkg.settings['expected_duration_min'] != null) _row('Expected time', '${pkg.settings['expected_duration_min']} minutes'),
          if (pkg.cameraOnly) _row('Photos', 'Camera only (gallery not allowed)'),
          if (hasGps) Align(alignment: Alignment.centerLeft, child: TextButton.icon(icon: const Icon(Icons.directions), label: const Text('Directions'),
              onPressed: () => launchUrl(Uri.parse('https://www.google.com/maps/dir/?api=1&destination=${loc['latitude']},${loc['longitude']}'),
                  mode: LaunchMode.externalApplication))),
        ]))),
        const SizedBox(height: 12),
        if (pkg.instructions.isNotEmpty) Card(child: Padding(padding: const EdgeInsets.all(14), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          const Text('Instructions', style: TextStyle(fontWeight: FontWeight.w700, fontSize: 16)), const SizedBox(height: 6), Text(pkg.instructions),
        ]))),
        const SizedBox(height: 12),
        Card(child: ExpansionTile(title: const Text('Questionnaire preview'), children: [
          for (final s in pkg.sections) ListTile(dense: true, title: Text(s.title), trailing: Text('${s.questions.length} questions')),
        ])),
        const SizedBox(height: 90),
      ]),
      bottomNavigationBar: SafeArea(child: Padding(padding: const EdgeInsets.all(14), child: switch (_status) {
        'assigned' => FilledButton.icon(icon: _starting ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white)) : const Icon(Icons.play_arrow),
            label: Text(_starting ? 'Getting your location…' : 'Start audit'), onPressed: _starting ? null : _start),
        _ when editable => FilledButton.icon(icon: const Icon(Icons.edit_note), label: Text(_status == 'returned' ? 'Correct and resubmit' : 'Continue audit'), onPressed: _open),
        _ => OutlinedButton.icon(icon: const Icon(Icons.visibility_outlined), label: const Text('View submitted answers'), onPressed: _open),
      })),
    );
  }

  Widget _row(String k, String? v) => Padding(padding: const EdgeInsets.symmetric(vertical: 4), child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
        SizedBox(width: 110, child: Text(k, style: const TextStyle(color: TsgColors.muted))), Expanded(child: Text(v ?? '—')),
      ]));
}
