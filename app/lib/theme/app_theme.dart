import 'package:flutter/material.dart';
import 'package:google_fonts/google_fonts.dart';

/// Design tokens for FYP595 — the French flag: bleu (#0055A4) is the
/// signature accent and primary action colour, blanc the surfaces, and
/// rouge (#EF4135) carries real meaning (high demand, occupied, errors).
/// A deep "bleu nuit" is used for structure (headers). Token names are
/// kept (ink, volt, coral) so every screen picks up the new colours.
class AppColors {
  AppColors._();

  static const bleu = Color(0xFF0055A4);      // French flag blue
  static const blanc = Color(0xFFFFFFFF);     // French flag white
  static const rouge = Color(0xFFEF4135);     // French flag red

  static const ink = Color(0xFF002654);       // bleu nuit — headers, structure
  static const inkLight = Color(0xFF0A3D7A);  // gradient partner of ink
  static const volt = bleu;                   // signature accent — available, low demand, primary actions
  static const voltDark = Color(0xFF003F7D);  // pressed/dark variant of bleu
  static const amber = Color(0xFFFF8A3D);     // peak-hour / reserved warning (kept: a warning needs its own colour)
  static const coral = rouge;                 // high demand / occupied / errors
  static const surface = Color(0xFFF5F7FB);   // app background (blanc, slightly cool)
  static const surfaceCard = Color(0xFFFFFFFF);
  static const textPrimary = Color(0xFF10192B);
  static const textMuted = Color(0xFF6B7280);
  static const divider = Color(0xFFE5E9F0);
}

class AppSpacing {
  AppSpacing._();
  static const xs = 4.0;
  static const sm = 8.0;
  static const md = 16.0;
  static const lg = 24.0;
  static const xl = 32.0;
}

class AppRadius {
  AppRadius._();
  static const sm = 10.0;
  static const md = 16.0;
  static const lg = 22.0;
  static const pill = 999.0;
}

ThemeData buildAppTheme() {
  final displayFont = GoogleFonts.spaceGroteskTextTheme();
  final bodyFont = GoogleFonts.interTextTheme();

  final textTheme = bodyFont.copyWith(
    headlineLarge: displayFont.headlineLarge?.copyWith(
        fontWeight: FontWeight.w700, color: AppColors.textPrimary, letterSpacing: -0.5),
    headlineMedium: displayFont.headlineMedium?.copyWith(
        fontWeight: FontWeight.w700, color: AppColors.textPrimary, letterSpacing: -0.5),
    titleLarge: displayFont.titleLarge?.copyWith(
        fontWeight: FontWeight.w600, color: AppColors.textPrimary),
    titleMedium: displayFont.titleMedium?.copyWith(
        fontWeight: FontWeight.w600, color: AppColors.textPrimary),
    bodyLarge: bodyFont.bodyLarge?.copyWith(color: AppColors.textPrimary),
    bodyMedium: bodyFont.bodyMedium?.copyWith(color: AppColors.textPrimary),
    bodySmall: bodyFont.bodySmall?.copyWith(color: AppColors.textMuted),
  );

  return ThemeData(
    useMaterial3: true,
    scaffoldBackgroundColor: AppColors.surface,
    colorScheme: ColorScheme.fromSeed(
      seedColor: AppColors.volt,
      brightness: Brightness.light,
      primary: AppColors.volt,
      onPrimary: Colors.white,
      secondary: AppColors.rouge,
      onSecondary: Colors.white,
      surface: AppColors.surfaceCard,
      error: AppColors.coral,
    ),
    textTheme: textTheme,
    appBarTheme: AppBarTheme(
      backgroundColor: AppColors.ink,
      foregroundColor: Colors.white,
      elevation: 0,
      centerTitle: false,
      titleTextStyle: displayFont.titleLarge?.copyWith(
          fontWeight: FontWeight.w600, color: Colors.white),
    ),
    cardTheme: CardThemeData(
      elevation: 0,
      color: AppColors.surfaceCard,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(AppRadius.md),
        side: const BorderSide(color: AppColors.divider),
      ),
      margin: EdgeInsets.zero,
    ),
    elevatedButtonTheme: ElevatedButtonThemeData(
      style: ElevatedButton.styleFrom(
        backgroundColor: AppColors.volt,
        foregroundColor: Colors.white,
        elevation: 0,
        padding: const EdgeInsets.symmetric(vertical: 16, horizontal: 24),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(AppRadius.sm)),
        textStyle: displayFont.titleMedium?.copyWith(fontWeight: FontWeight.w600),
      ),
    ),
    textButtonTheme: TextButtonThemeData(
      style: TextButton.styleFrom(
        foregroundColor: AppColors.bleu,
        textStyle: bodyFont.bodyMedium?.copyWith(fontWeight: FontWeight.w600),
      ),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: AppColors.surfaceCard,
      contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(AppRadius.sm),
        borderSide: const BorderSide(color: AppColors.divider),
      ),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(AppRadius.sm),
        borderSide: const BorderSide(color: AppColors.divider),
      ),
      focusedBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(AppRadius.sm),
        borderSide: const BorderSide(color: AppColors.volt, width: 2),
      ),
    ),
    chipTheme: ChipThemeData(
      backgroundColor: AppColors.surface,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(AppRadius.pill)),
      side: BorderSide.none,
      labelStyle: bodyFont.bodySmall?.copyWith(fontWeight: FontWeight.w600),
    ),
    dividerTheme: const DividerThemeData(color: AppColors.divider, thickness: 1),
    floatingActionButtonTheme: const FloatingActionButtonThemeData(
      backgroundColor: AppColors.bleu,
      foregroundColor: Colors.white,
    ),
  );
}
