import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';

import '../services/sync_service.dart';
import '../theme.dart';

final _d = DateFormat('d MMM yyyy');
final _dt = DateFormat('d MMM, h:mm a');
String fmtDate(String? s) => s == null ? '—' : _d.format(DateTime.parse(s).toLocal());
String fmtDateTime(String? s) => s == null ? '—' : _dt.format(DateTime.parse(s).toLocal());

class StatusChip extends StatelessWidget {
  final String status;
  final bool pending;
  const StatusChip(this.status, {super.key, this.pending = false});
  @override
  Widget build(BuildContext context) {
    final c = statusColor(status);
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
      decoration: BoxDecoration(color: c.withValues(alpha: .12), borderRadius: BorderRadius.circular(20)),
      child: Text(pending ? 'Waiting to upload' : (statusLabels[status] ?? status),
          style: TextStyle(color: c, fontWeight: FontWeight.w700, fontSize: 12)),
    );
  }
}

/// Always-visible sync status so auditors know whether their work has reached TSG.
class SyncBanner extends StatelessWidget {
  const SyncBanner({super.key});
  @override
  Widget build(BuildContext context) {
    final s = context.watch<SyncService>();
    final (IconData icon, Color color, String text) = switch (s.phase) {
      SyncPhase.syncing => (Icons.sync, TsgColors.info, 'Syncing…'),
      SyncPhase.offline => (Icons.cloud_off, TsgColors.warn,
          s.pendingAudits > 0 ? 'Offline · ${s.pendingAudits} audit(s) saved on phone, will upload automatically' : 'Offline · work is saved on this phone'),
      SyncPhase.error => (Icons.error_outline, TsgColors.bad, s.lastError ?? 'Sync problem'),
      SyncPhase.idle => s.pendingAudits > 0
          ? (Icons.cloud_upload_outlined, TsgColors.warn, '${s.pendingAudits} audit(s) waiting to upload')
          : (Icons.cloud_done_outlined, TsgColors.good, s.lastSyncedAt == null ? 'Ready' : 'All work uploaded'),
    };
    return Material(
      color: color.withValues(alpha: .1),
      child: InkWell(
        onTap: s.syncAll,
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
          child: Row(children: [
            Icon(icon, size: 18, color: color),
            const SizedBox(width: 8),
            Expanded(child: Text(text, style: TextStyle(color: color, fontWeight: FontWeight.w600, fontSize: 13))),
            Text('Sync now', style: TextStyle(color: color, fontSize: 12)),
          ]),
        ),
      ),
    );
  }
}

void showError(BuildContext context, Object e) {
  ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.toString()), backgroundColor: TsgColors.bad));
}

void showInfo(BuildContext context, String msg) {
  ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(msg)));
}
