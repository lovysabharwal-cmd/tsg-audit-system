import 'package:flutter/material.dart';

class TsgColors {
  static const brand = Color(0xFF0B3D91);
  static const brandDark = Color(0xFF0A2A63);
  static const accent = Color(0xFFF2A600);
  static const good = Color(0xFF0E7A2F);
  static const warn = Color(0xFF9A6300);
  static const bad = Color(0xFFB42318);
  static const info = Color(0xFF1D5FBF);
  static const muted = Color(0xFF5D6779);
  static const bg = Color(0xFFF4F6FA);
}

ThemeData buildTheme() {
  final base = ThemeData(useMaterial3: true, colorSchemeSeed: TsgColors.brand, brightness: Brightness.light);
  return base.copyWith(
    scaffoldBackgroundColor: TsgColors.bg,
    appBarTheme: const AppBarTheme(backgroundColor: TsgColors.brand, foregroundColor: Colors.white, elevation: 0),
    cardTheme: CardThemeData(elevation: 0, color: Colors.white, margin: EdgeInsets.zero,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12), side: const BorderSide(color: Color(0xFFE1E5EE)))),
    filledButtonTheme: FilledButtonThemeData(style: FilledButton.styleFrom(backgroundColor: TsgColors.brand,
        minimumSize: const Size(64, 50), shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
        textStyle: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600))),
    outlinedButtonTheme: OutlinedButtonThemeData(style: OutlinedButton.styleFrom(minimumSize: const Size(64, 48),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)))),
    inputDecorationTheme: InputDecorationTheme(filled: true, fillColor: Colors.white,
        border: OutlineInputBorder(borderRadius: BorderRadius.circular(10))),
  );
}

const statusLabels = {
  'assigned': 'Pending', 'in_progress': 'In progress', 'submitted': 'Submitted', 'under_review': 'Under review',
  'approved': 'Completed', 'rejected': 'Rejected', 'returned': 'Returned', 'cancelled': 'Cancelled',
};

Color statusColor(String s) => switch (s) {
      'in_progress' => TsgColors.info,
      'submitted' || 'under_review' => TsgColors.warn,
      'approved' => TsgColors.good,
      'rejected' || 'returned' => TsgColors.bad,
      _ => TsgColors.muted,
    };
