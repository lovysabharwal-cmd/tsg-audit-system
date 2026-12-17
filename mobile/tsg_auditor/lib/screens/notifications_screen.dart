import 'package:flutter/material.dart';

import '../data/api_client.dart';
import '../widgets/common.dart';

class NotificationsScreen extends StatefulWidget {
  const NotificationsScreen({super.key});
  @override
  State<NotificationsScreen> createState() => _NotificationsScreenState();
}

class _NotificationsScreenState extends State<NotificationsScreen> {
  late Future<List> _f = _load();
  Future<List> _load() async {
    final l = await ApiClient.instance.get('/field/notifications') as List;
    ApiClient.instance.post('/field/notifications/read-all').catchError((_) => null);
    return l;
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Notifications')),
        body: FutureBuilder<List>(future: _f, builder: (c, snap) {
          if (snap.hasError) return Center(child: Text(snap.error.toString()));
          if (!snap.hasData) return const Center(child: CircularProgressIndicator());
          if (snap.data!.isEmpty) return const Center(child: Text('No notifications'));
          return RefreshIndicator(
            onRefresh: () async => setState(() => _f = _load()),
            child: ListView(children: [
              for (final n in snap.data!)
                ListTile(leading: Icon(n['read'] ? Icons.notifications_none : Icons.notifications_active),
                    title: Text(n['title'], style: TextStyle(fontWeight: n['read'] ? null : FontWeight.w700)),
                    subtitle: Text('${n['body'] ?? ''}\n${fmtDateTime(n['created_at'])}'), isThreeLine: true),
            ]),
          );
        }),
      );
}
