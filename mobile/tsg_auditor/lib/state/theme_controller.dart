import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

/// Dark by default (the TSG futuristic look); the auditor can switch to light or follow the phone.
class ThemeController extends ChangeNotifier {
  static const _key = 'theme_mode';
  final _store = const FlutterSecureStorage();
  ThemeMode mode = ThemeMode.dark;

  Future<void> load() async {
    final v = await _store.read(key: _key);
    mode = ThemeMode.values.firstWhere((m) => m.name == v, orElse: () => ThemeMode.dark);
    notifyListeners();
  }

  Future<void> set(ThemeMode m) async {
    mode = m;
    notifyListeners();
    await _store.write(key: _key, value: m.name);
  }
}
