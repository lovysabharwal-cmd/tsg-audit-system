import 'package:flutter/material.dart';

/// TSG futuristic palette. Status colours are mid-tones chosen to read on both the dark and light themes.
class TsgColors {
  static const brand = Color(0xFF2563EB); // primary electric blue
  static const cyan = Color(0xFF00C8E8);
  static const ai = Color(0xFF8B5CF6);
  static const accent = cyan;
  static const good = Color(0xFF22B573);
  static const warn = Color(0xFFE29A12);
  static const bad = Color(0xFFEF4F4F);
  static const info = Color(0xFF3B8CF6);
  static const muted = Color(0xFF8391A7);

  // dark surfaces
  static const darkBg = Color(0xFF0B1020);
  static const darkSurface = Color(0xFF151F35);
  static const darkSurface2 = Color(0xFF1B2742);
  static const darkBorder = Color(0x1FA9BEE8);
  static const darkText = Color(0xFFE9F0FF);
  // light surfaces
  static const lightBg = Color(0xFFF3F6FC);
  static const lightBorder = Color(0xFFDDE4F0);
  static const lightText = Color(0xFF111A2E);

  static const gradient = LinearGradient(colors: [brand, cyan], begin: Alignment.topLeft, end: Alignment.bottomRight);
}

extension TsgTheme on BuildContext {
  bool get isDark => Theme.of(this).brightness == Brightness.dark;
  Color get surface2 => isDark ? TsgColors.darkSurface2 : const Color(0xFFEDF2FA);
  Color get borderColor => isDark ? TsgColors.darkBorder : TsgColors.lightBorder;
  Color get textColor => isDark ? TsgColors.darkText : TsgColors.lightText;
}

ThemeData _build(Brightness b) {
  final dark = b == Brightness.dark;
  final bg = dark ? TsgColors.darkBg : TsgColors.lightBg;
  final surface = dark ? TsgColors.darkSurface : Colors.white;
  final border = dark ? TsgColors.darkBorder : TsgColors.lightBorder;
  final text = dark ? TsgColors.darkText : TsgColors.lightText;
  final scheme = ColorScheme.fromSeed(seedColor: TsgColors.brand, brightness: b).copyWith(
    primary: dark ? const Color(0xFF4F8BFF) : TsgColors.brand, onPrimary: Colors.white,
    secondary: TsgColors.cyan, tertiary: TsgColors.ai, surface: surface, onSurface: text, error: TsgColors.bad,
    surfaceContainerHighest: dark ? TsgColors.darkSurface2 : const Color(0xFFEDF2FA), outline: border,
  );
  final base = ThemeData(useMaterial3: true, colorScheme: scheme, brightness: b);
  final shape = RoundedRectangleBorder(borderRadius: BorderRadius.circular(14));
  return base.copyWith(
    scaffoldBackgroundColor: bg,
    textTheme: base.textTheme.apply(bodyColor: text, displayColor: text),
    appBarTheme: AppBarTheme(backgroundColor: bg, foregroundColor: text, elevation: 0, scrolledUnderElevation: 0, centerTitle: false,
        titleTextStyle: TextStyle(color: text, fontSize: 19, fontWeight: FontWeight.w700, letterSpacing: -.2)),
    cardTheme: CardThemeData(elevation: 0, color: surface, margin: EdgeInsets.zero,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16), side: BorderSide(color: border))),
    dividerTheme: DividerThemeData(color: border, space: 1),
    filledButtonTheme: FilledButtonThemeData(style: FilledButton.styleFrom(backgroundColor: TsgColors.brand, foregroundColor: Colors.white,
        disabledBackgroundColor: TsgColors.brand.withValues(alpha: .35),
        minimumSize: const Size(64, 52), shape: shape, textStyle: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700))),
    outlinedButtonTheme: OutlinedButtonThemeData(style: OutlinedButton.styleFrom(minimumSize: const Size(64, 48), shape: shape,
        foregroundColor: text, side: BorderSide(color: border))),
    chipTheme: base.chipTheme.copyWith(backgroundColor: surface, selectedColor: TsgColors.brand.withValues(alpha: .22),
        side: BorderSide(color: border), shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
        labelStyle: TextStyle(color: text, fontWeight: FontWeight.w600)),
    inputDecorationTheme: InputDecorationTheme(filled: true, fillColor: dark ? TsgColors.darkSurface2 : Colors.white,
        border: OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: BorderSide(color: border)),
        enabledBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: BorderSide(color: border)),
        focusedBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: const BorderSide(color: TsgColors.cyan, width: 1.6))),
    snackBarTheme: SnackBarThemeData(behavior: SnackBarBehavior.floating, backgroundColor: dark ? TsgColors.darkSurface2 : TsgColors.lightText,
        contentTextStyle: const TextStyle(color: Colors.white), shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12))),
    progressIndicatorTheme: const ProgressIndicatorThemeData(color: TsgColors.cyan),
    pageTransitionsTheme: const PageTransitionsTheme(builders: {TargetPlatform.android: ZoomPageTransitionsBuilder()}),
  );
}

ThemeData buildTheme() => _build(Brightness.light);
ThemeData buildDarkTheme() => _build(Brightness.dark);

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
