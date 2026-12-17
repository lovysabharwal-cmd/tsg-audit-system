import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import 'screens/dashboard_screen.dart';
import 'screens/login_screen.dart';
import 'services/sync_service.dart';
import 'state/app_state.dart';
import 'theme.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  final state = AppState()..boot();
  runApp(MultiProvider(providers: [
    ChangeNotifierProvider.value(value: state),
    ChangeNotifierProvider.value(value: SyncService.instance),
  ], child: const TsgAuditorApp()));
}

class TsgAuditorApp extends StatelessWidget {
  const TsgAuditorApp({super.key});
  @override
  Widget build(BuildContext context) {
    final loggedIn = context.select<AppState, bool>((s) => s.loggedIn);
    return MaterialApp(
      title: 'TSG Auditor',
      debugShowCheckedModeBanner: false,
      theme: buildTheme(),
      home: loggedIn ? const DashboardScreen() : const LoginScreen(),
    );
  }
}
