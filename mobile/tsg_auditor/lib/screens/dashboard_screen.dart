import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../state/app_state.dart';
import '../theme.dart';
import '../widgets/common.dart';
import 'audit_detail_screen.dart';
import 'profile_screen.dart';

class DashboardScreen extends StatefulWidget {
  const DashboardScreen({super.key});
  @override
  State<DashboardScreen> createState() => _DashboardScreenState();
}

class _DashboardScreenState extends State<DashboardScreen> {
  String _filter = 'open';
  static const _filters = {
    'open': ('To do', ['assigned', 'in_progress', 'returned']),
    'submitted': ('Submitted', ['submitted', 'under_review']),
    'approved': ('Completed', ['approved']),
    'rejected': ('Rejected', ['rejected']),
    'all': ('All', <String>[]),
  };

  @override
  Widget build(BuildContext context) {
    final s = context.watch<AppState>();
    final counts = Map<String, dynamic>.from(s.dashboard?['counts'] ?? {});
    // Local counts are always available, even offline.
    int c(List<String> st) => s.audits.where((a) => st.contains(a['status'])).length;
    final now = DateTime.now();
    final f = _filters[_filter]!;
    final list = s.audits.where((a) => f.$2.isEmpty || f.$2.contains(a['status'])).toList();
    final overdue = s.audits.where((a) => ['assigned', 'in_progress', 'returned'].contains(a['status']) && DateTime.parse(a['due_at']).isBefore(now)).length;

    return Scaffold(
      appBar: AppBar(
        title: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          const Text('My audits', style: TextStyle(fontWeight: FontWeight.w700)),
          Text('${s.user?['full_name'] ?? ''} · ${s.user?['user_code'] ?? ''}', style: const TextStyle(fontSize: 12, color: Colors.white70)),
        ]),
        actions: [
          IconButton(icon: const Icon(Icons.person_outline), tooltip: 'Profile',
              onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const ProfileScreen()))),
        ],
      ),
      body: Column(children: [
        const SyncBanner(),
        Expanded(
          child: RefreshIndicator(
            onRefresh: s.refresh,
            child: ListView(padding: const EdgeInsets.all(14), children: [
              if (s.error != null) Padding(padding: const EdgeInsets.only(bottom: 10), child: Text(s.error!, style: const TextStyle(color: TsgColors.warn))),
              GridView.count(
                crossAxisCount: 3, shrinkWrap: true, physics: const NeverScrollableScrollPhysics(),
                mainAxisSpacing: 8, crossAxisSpacing: 8, childAspectRatio: 1.35,
                children: [
                  _Stat('Assigned', s.audits.length, TsgColors.brand),
                  _Stat('Pending', c(['assigned']), TsgColors.muted),
                  _Stat('In progress', c(['in_progress']), TsgColors.info),
                  _Stat('Submitted', c(['submitted', 'under_review']), TsgColors.warn),
                  _Stat('Completed', c(['approved']), TsgColors.good),
                  _Stat('Returned / rejected', c(['returned', 'rejected']), TsgColors.bad),
                ],
              ),
              if (overdue > 0) Padding(padding: const EdgeInsets.only(top: 10),
                  child: Card(color: TsgColors.bad.withValues(alpha: .08), child: ListTile(leading: const Icon(Icons.alarm, color: TsgColors.bad),
                      title: Text('$overdue audit(s) past the deadline', style: const TextStyle(color: TsgColors.bad, fontWeight: FontWeight.w600))))),
              if (counts['unread'] != null) const SizedBox.shrink(),
              const SizedBox(height: 14),
              SingleChildScrollView(scrollDirection: Axis.horizontal, child: Row(children: [
                for (final e in _filters.entries)
                  Padding(padding: const EdgeInsets.only(right: 8), child: ChoiceChip(label: Text(e.value.$1), selected: _filter == e.key,
                      onSelected: (_) => setState(() => _filter = e.key))),
              ])),
              const SizedBox(height: 10),
              if (s.loading && s.audits.isEmpty) const Padding(padding: EdgeInsets.all(40), child: Center(child: CircularProgressIndicator())),
              if (!s.loading && list.isEmpty) const Padding(padding: EdgeInsets.all(40), child: Center(child: Text('No audits here'))),
              for (final a in list) _AuditCard(a),
            ]),
          ),
        ),
      ]),
    );
  }
}

class _Stat extends StatelessWidget {
  final String label;
  final int value;
  final Color color;
  const _Stat(this.label, this.value, this.color);
  @override
  Widget build(BuildContext context) => Card(child: Padding(padding: const EdgeInsets.all(10), child: Column(
      crossAxisAlignment: CrossAxisAlignment.start, mainAxisAlignment: MainAxisAlignment.spaceBetween, children: [
        Text(label, style: const TextStyle(fontSize: 12, color: TsgColors.muted), maxLines: 2),
        Text('$value', style: TextStyle(fontSize: 24, fontWeight: FontWeight.w800, color: color)),
      ])));
}

class _AuditCard extends StatelessWidget {
  final Map<String, dynamic> a;
  const _AuditCard(this.a);
  @override
  Widget build(BuildContext context) {
    final due = DateTime.parse(a['due_at']);
    final open = ['assigned', 'in_progress', 'returned'].contains(a['status']);
    final overdue = open && due.isBefore(DateTime.now());
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: Card(
        child: InkWell(
          borderRadius: BorderRadius.circular(12),
          onTap: () => Navigator.push(context, MaterialPageRoute(builder: (_) => AuditDetailScreen(auditId: a['id']))),
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Row(children: [
                Expanded(child: Text(a['audit_code'], style: const TextStyle(fontWeight: FontWeight.w700, color: TsgColors.muted, fontSize: 12))),
                StatusChip(a['status'], pending: a['_submit_pending'] == true),
              ]),
              const SizedBox(height: 6),
              Text(a['location_name'], style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w700)),
              Text('${a['client_name']}${a['brand_name'] != null ? ' · ${a['brand_name']}' : ''}', style: const TextStyle(color: TsgColors.muted)),
              const SizedBox(height: 8),
              Wrap(spacing: 14, runSpacing: 4, children: [
                _Info(Icons.place_outlined, a['city'] ?? ''),
                _Info(Icons.assignment_outlined, a['audit_type']),
                _Info(Icons.event_outlined, 'Scheduled ${fmtDate(a['scheduled_date'])}'),
                _Info(Icons.alarm, 'Due ${fmtDateTime(a['due_at'])}', color: overdue ? TsgColors.bad : null),
              ]),
              if (a['_downloaded'] == true && open) const Padding(padding: EdgeInsets.only(top: 6),
                  child: Row(children: [Icon(Icons.offline_pin, size: 14, color: TsgColors.good), SizedBox(width: 4),
                    Text('Available offline', style: TextStyle(fontSize: 12, color: TsgColors.good))])),
            ]),
          ),
        ),
      ),
    );
  }
}

class _Info extends StatelessWidget {
  final IconData icon;
  final String text;
  final Color? color;
  const _Info(this.icon, this.text, {this.color});
  @override
  Widget build(BuildContext context) => Row(mainAxisSize: MainAxisSize.min, children: [
        Icon(icon, size: 15, color: color ?? TsgColors.muted), const SizedBox(width: 4),
        Text(text, style: TextStyle(fontSize: 13, color: color ?? TsgColors.muted, fontWeight: color != null ? FontWeight.w700 : null)),
      ]);
}
