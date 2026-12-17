import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import 'screens/dashboard_screen.dart';
import 'screens/login_screen.dart';
import 'services/sync_service.dart';
import 'state/app_state.dart';
import 'state/theme_controller.dart';
import 'theme.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  final state = AppState()..boot();
  final theme = ThemeController()..load();
  runApp(MultiProvider(providers: [
    ChangeNotifierProvider.value(value: state),
    ChangeNotifierProvider.value(value: SyncService.instance),
    ChangeNotifierProvider.value(value: theme),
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
      darkTheme: buildDarkTheme(),
      themeMode: context.watch<ThemeController>().mode,
      home: loggedIn ? const DashboardScreen() : const LoginScreen(),
    );
  }
}
