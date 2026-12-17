import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../config.dart';
import '../state/app_state.dart';
import '../state/theme_controller.dart';
import '../widgets/common.dart';
import 'notifications_screen.dart';

class ProfileScreen extends StatelessWidget {
  const ProfileScreen({super.key});
  @override
  Widget build(BuildContext context) {
    final s = context.watch<AppState>();
    final u = s.user ?? {};
    return Scaffold(
      appBar: AppBar(title: const Text('Profile')),
      body: ListView(padding: const EdgeInsets.all(16), children: [
        Card(child: Column(children: [
          ListTile(leading: const CircleAvatar(child: Icon(Icons.person)), title: Text(u['full_name'] ?? ''), subtitle: Text('Auditor ID ${u['user_code'] ?? ''}')),
          ListTile(leading: const Icon(Icons.phone_outlined), title: Text(u['phone'] ?? '—')),
          ListTile(leading: const Icon(Icons.email_outlined), title: Text(u['email'] ?? '')),
          ListTile(leading: const Icon(Icons.map_outlined), title: Text(u['region_name'] ?? 'No region'), subtitle: const Text('Region')),
        ])),
        const SizedBox(height: 12),
        Card(child: Padding(padding: const EdgeInsets.all(14), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          const Text('Appearance', style: TextStyle(fontWeight: FontWeight.w700)),
          const SizedBox(height: 10),
          SizedBox(width: double.infinity, child: SegmentedButton<ThemeMode>(
            segments: const [
              ButtonSegment(value: ThemeMode.dark, label: Text('Dark'), icon: Icon(Icons.dark_mode_outlined)),
              ButtonSegment(value: ThemeMode.light, label: Text('Light'), icon: Icon(Icons.light_mode_outlined)),
              ButtonSegment(value: ThemeMode.system, label: Text('Phone'), icon: Icon(Icons.phone_android)),
            ],
            selected: {context.watch<ThemeController>().mode},
            onSelectionChanged: (v) => context.read<ThemeController>().set(v.first),
          )),
        ]))),
        const SizedBox(height: 12),
        Card(child: ListTile(leading: const Icon(Icons.notifications_outlined), title: const Text('Notifications'), trailing: const Icon(Icons.chevron_right),
            onTap: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const NotificationsScreen())))),
        const SizedBox(height: 12),
        Card(child: ListTile(leading: const Icon(Icons.info_outline), title: const Text('App version'), subtitle: Text('${AppConfig.appVersion} (built ${AppConfig.buildDate}) · ${s.api.server}'))),
        const SizedBox(height: 24),
        OutlinedButton.icon(icon: const Icon(Icons.logout), label: const Text('Log out'), onPressed: () async {
          final pending = await s.db.auditsWithPendingWork();
          if (!context.mounted) return;
          final ok = await showDialog<bool>(context: context, builder: (c) => AlertDialog(
            title: const Text('Log out?'),
            content: Text(pending.isEmpty ? 'You will need your password to log in again.'
                : '${pending.length} audit(s) have not finished uploading. They stay on this phone and upload after you log in again.'),
            actions: [TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
              FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Log out'))],
          ));
          if (ok == true) {
            await s.logout();
            if (context.mounted) Navigator.popUntil(context, (r) => r.isFirst);
          }
        }),
        const SizedBox(height: 8),
        Text('Location is recorded only when you start an audit, capture evidence and submit.', style: Theme.of(context).textTheme.bodySmall, textAlign: TextAlign.center),
        if (s.error != null) Text(s.error!),
        const SizedBox(height: 4),
        Center(child: TextButton(onPressed: s.sync.syncAll, child: const Text('Sync now'))),
        const SyncBanner(),
      ]),
    );
  }
}
