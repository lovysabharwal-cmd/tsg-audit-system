import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../state/app_state.dart';
import '../theme.dart';
import '../widgets/common.dart';
import '../widgets/fx.dart';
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
    // Local counts are always available, even offline.
    int c(List<String> st) => s.audits.where((a) => st.contains(a['status'])).length;
    final now = DateTime.now();
    final f = _filters[_filter]!;
    final list = s.audits.where((a) => f.$2.isEmpty || f.$2.contains(a['status'])).toList();
    final overdue = s.audits.where((a) => ['assigned', 'in_progress', 'returned'].contains(a['status']) && DateTime.parse(a['due_at']).isBefore(now)).length;

    final today = DateTime(now.year, now.month, now.day);
    bool isToday(String? d) {
      if (d == null) return false;
      final x = DateTime.parse(d);
      return x.year == today.year && x.month == today.month && x.day == today.day;
    }
    final open = s.audits.where((a) => ['assigned', 'in_progress', 'returned'].contains(a['status'])).toList();
    final todays = open.where((a) => isToday(a['scheduled_date'])).toList();
    final deadlines = [...open]..sort((a, b) => a['due_at'].compareTo(b['due_at']));
    final hour = now.hour;
    final greet = hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening';
    final first = (s.user?['full_name'] ?? '').toString().split(' ').first;

    return Scaffold(
      body: GlowBackground(child: SafeArea(bottom: false, child: Column(children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(18, 12, 8, 6),
          child: Row(children: [
            Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text('$greet${first.isEmpty ? '' : ', $first'}', style: const TextStyle(fontSize: 13, color: TsgColors.muted)),
              const SizedBox(height: 2),
              const GradientText('My audits', style: TextStyle(fontSize: 26, fontWeight: FontWeight.w800, letterSpacing: -.5)),
            ])),
            IconButton.filledTonal(icon: const Icon(Icons.person_outline), tooltip: 'Profile',
                onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const ProfileScreen()))),
          ]),
        ),
        const SyncBanner(),
        Expanded(
          child: RefreshIndicator(
            onRefresh: s.refresh,
            child: ListView(padding: const EdgeInsets.fromLTRB(14, 12, 14, 24), children: [
              if (s.error != null) Padding(padding: const EdgeInsets.only(bottom: 10), child: Text(s.error!, style: const TextStyle(color: TsgColors.warn))),
              GridView.count(
                crossAxisCount: 3, shrinkWrap: true, physics: const NeverScrollableScrollPhysics(),
                mainAxisSpacing: 10, crossAxisSpacing: 10, childAspectRatio: 1.0,
                children: [
                  MetricTile('Assigned', s.audits.length, Icons.assignment_outlined, TsgColors.brand, selected: _filter == 'all', onTap: () => setState(() => _filter = 'all')),
                  MetricTile('To do', open.length, Icons.pending_actions, TsgColors.cyan, selected: _filter == 'open', onTap: () => setState(() => _filter = 'open')),
                  MetricTile('In progress', c(['in_progress']), Icons.play_circle_outline, TsgColors.info),
                  MetricTile('Submitted', c(['submitted', 'under_review']), Icons.cloud_done_outlined, TsgColors.warn, selected: _filter == 'submitted', onTap: () => setState(() => _filter = 'submitted')),
                  MetricTile('Completed', c(['approved']), Icons.verified_outlined, TsgColors.good, selected: _filter == 'approved', onTap: () => setState(() => _filter = 'approved')),
                  MetricTile('Returned', c(['returned', 'rejected']), Icons.undo, TsgColors.bad, selected: _filter == 'rejected', onTap: () => setState(() => _filter = 'rejected')),
                ],
              ),
              if (overdue > 0) Padding(padding: const EdgeInsets.only(top: 12),
                  child: GlassCard(glow: TsgColors.bad, padding: const EdgeInsets.all(12), child: Row(children: [
                    const Icon(Icons.alarm, color: TsgColors.bad), const SizedBox(width: 10),
                    Expanded(child: Text('$overdue audit(s) past the deadline', style: const TextStyle(color: TsgColors.bad, fontWeight: FontWeight.w700))),
                  ]))),
              const _Section("Today's schedule", Icons.today_outlined),
              if (todays.isEmpty) const _Empty('Nothing scheduled for today')
              else for (final a in todays) _Mini(a),
              const _Section('Upcoming deadlines', Icons.alarm),
              if (deadlines.isEmpty) const _Empty('No open audits')
              else for (final a in deadlines.take(3)) _Mini(a, showDue: true),
              const _Section('All my audits', Icons.view_list_outlined),
              SingleChildScrollView(scrollDirection: Axis.horizontal, child: Row(children: [
                for (final e in _filters.entries)
                  Padding(padding: const EdgeInsets.only(right: 8), child: ChoiceChip(label: Text(e.value.$1), selected: _filter == e.key,
                      onSelected: (_) => setState(() => _filter = e.key))),
              ])),
              const SizedBox(height: 10),
              if (s.loading && s.audits.isEmpty) const Padding(padding: EdgeInsets.all(40), child: Center(child: CircularProgressIndicator())),
              if (!s.loading && list.isEmpty) const _Empty('No audits here'),
              for (final (i, a) in list.indexed) _Appear(index: i, child: _AuditCard(a)),
            ]),
          ),
        ),
      ]))),
    );
  }
}

class _Section extends StatelessWidget {
  final String title;
  final IconData icon;
  const _Section(this.title, this.icon);
  @override
  Widget build(BuildContext context) => Padding(padding: const EdgeInsets.fromLTRB(2, 22, 2, 10), child: Row(children: [
        Icon(icon, size: 18, color: TsgColors.cyan), const SizedBox(width: 8),
        Text(title, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
      ]));
}

class _Empty extends StatelessWidget {
  final String text;
  const _Empty(this.text);
  @override
  Widget build(BuildContext context) => Padding(padding: const EdgeInsets.symmetric(vertical: 14),
      child: Center(child: Text(text, style: const TextStyle(color: TsgColors.muted))));
}

class _Mini extends StatelessWidget {
  final Map<String, dynamic> a;
  final bool showDue;
  const _Mini(this.a, {this.showDue = false});
  @override
  Widget build(BuildContext context) {
    final due = DateTime.parse(a['due_at']).toLocal();
    final left = due.difference(DateTime.now());
    final overdue = left.isNegative;
    final dueText = overdue ? 'Overdue' : left.inHours < 24 ? 'Due in ${left.inHours} h' : 'Due in ${left.inDays} d';
    final color = overdue ? TsgColors.bad : left.inHours < 24 ? TsgColors.warn : TsgColors.muted;
    return Padding(padding: const EdgeInsets.only(bottom: 8), child: GlassCard(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
      onTap: () => Navigator.push(context, MaterialPageRoute(builder: (_) => AuditDetailScreen(auditId: a['id']))),
      child: Row(children: [
        Container(width: 4, height: 38, decoration: BoxDecoration(borderRadius: BorderRadius.circular(4), color: statusColor(a['status']))),
        const SizedBox(width: 12),
        Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(a['location_name'], style: const TextStyle(fontWeight: FontWeight.w700), maxLines: 1, overflow: TextOverflow.ellipsis),
          Text('${a['client_name']} · ${a['city'] ?? ''}', style: const TextStyle(fontSize: 12, color: TsgColors.muted), maxLines: 1),
        ])),
        if (showDue) Text(dueText, style: TextStyle(color: color, fontWeight: FontWeight.w700, fontSize: 12))
        else StatusChip(a['status'], pending: a['_submit_pending'] == true),
      ]),
    ));
  }
}

/// Staggered slide-and-fade for list items.
class _Appear extends StatelessWidget {
  final int index;
  final Widget child;
  const _Appear({required this.index, required this.child});
  @override
  Widget build(BuildContext context) => TweenAnimationBuilder<double>(
        tween: Tween(begin: 0, end: 1), duration: Duration(milliseconds: 300 + 60 * (index.clamp(0, 8))), curve: Curves.easeOutCubic,
        builder: (_, v, c) => Opacity(opacity: v, child: Transform.translate(offset: Offset(0, 16 * (1 - v)), child: c)),
        child: child);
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
      child: GlassCard(
          padding: EdgeInsets.zero,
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
