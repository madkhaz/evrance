import 'package:flutter/material.dart';
import '../theme/app_theme.dart';
import 'status_pill.dart';

/// Branded header used on both login and signup — the same visual
/// identity as the home screen's hero card, so the app introduces
/// itself consistently from the very first screen.
class AuthHeader extends StatelessWidget {
  final String title;
  final String subtitle;

  const AuthHeader({super.key, required this.title, required this.subtitle});

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.fromLTRB(AppSpacing.md, 64, AppSpacing.md, AppSpacing.xl),
      decoration: const BoxDecoration(
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [AppColors.ink, AppColors.inkLight],
        ),
        borderRadius: BorderRadius.only(
          bottomLeft: Radius.circular(AppRadius.lg),
          bottomRight: Radius.circular(AppRadius.lg),
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                width: 34,
                height: 34,
                decoration: const BoxDecoration(color: AppColors.volt, shape: BoxShape.circle),
                child: const Icon(Icons.bolt_rounded, color: Colors.white, size: 20),
              ),
              const SizedBox(width: 10),
              const Text('Evrance',
                  style: TextStyle(
                      fontSize: 20, fontWeight: FontWeight.w700, color: Colors.white)),
            ],
          ),
          const SizedBox(height: AppSpacing.lg),
          Text(title,
              style: const TextStyle(
                  fontSize: 26, fontWeight: FontWeight.w700, color: Colors.white)),
          const SizedBox(height: 4),
          Text(subtitle, style: TextStyle(fontSize: 13.5, color: Colors.white.withOpacity(0.65))),
          const SizedBox(height: AppSpacing.md),
          const ClipRRect(borderRadius: BorderRadius.all(Radius.circular(2)), child: SizedBox(width: 72, child: TricoloreBar())),
        ],
      ),
    );
  }
}
