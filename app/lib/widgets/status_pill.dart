import 'package:flutter/material.dart';
import '../theme/app_theme.dart';

enum StatusTone { volt, amber, coral, ink, neutral }

/// The app's signature state indicator — a compact icon+label pill used
/// everywhere something has a live status: connector availability, peak
/// vs off-peak pricing, demand level, reservation status. One visual
/// language for "state" across every screen instead of ad-hoc chips.
class StatusPill extends StatelessWidget {
  final String label;
  final IconData icon;
  final StatusTone tone;
  final bool filled;

  const StatusPill({
    super.key,
    required this.label,
    required this.icon,
    this.tone = StatusTone.neutral,
    this.filled = true,
  });

  Color _bg() {
    switch (tone) {
      case StatusTone.volt:
        return filled ? AppColors.volt : AppColors.volt.withOpacity(0.12);
      case StatusTone.amber:
        return filled ? AppColors.amber : AppColors.amber.withOpacity(0.12);
      case StatusTone.coral:
        return filled ? AppColors.coral : AppColors.coral.withOpacity(0.12);
      case StatusTone.ink:
        return filled ? AppColors.ink : AppColors.ink.withOpacity(0.08);
      case StatusTone.neutral:
        return filled ? AppColors.textMuted : AppColors.divider;
    }
  }

  Color _fg() {
    if (!filled) {
      switch (tone) {
        case StatusTone.volt:
          return AppColors.voltDark;
        case StatusTone.amber:
          return const Color(0xFFB8541F);
        case StatusTone.coral:
          return AppColors.coral;
        case StatusTone.ink:
          return AppColors.ink;
        case StatusTone.neutral:
          return AppColors.textMuted;
      }
    }
    switch (tone) {
      case StatusTone.volt:
        return Colors.white;
      case StatusTone.amber:
      case StatusTone.coral:
      case StatusTone.ink:
        return Colors.white;
      case StatusTone.neutral:
        return Colors.white;
    }
  }

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
      decoration: BoxDecoration(
        color: _bg(),
        borderRadius: BorderRadius.circular(AppRadius.pill),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 14, color: _fg()),
          const SizedBox(width: 6),
          Text(label,
              style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600, color: _fg())),
        ],
      ),
    );
  }
}

/// Small reusable stat block (a number + label) — used on the home
/// screen hero card and reservation summaries.
class StatBlock extends StatelessWidget {
  final String value;
  final String label;
  final Color valueColor;

  const StatBlock({super.key, required this.value, required this.label, this.valueColor = Colors.white});

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(value,
            style: TextStyle(
                fontSize: 22, fontWeight: FontWeight.w700, color: valueColor, letterSpacing: -0.5)),
        const SizedBox(height: 2),
        Text(label,
            style: TextStyle(fontSize: 12, color: valueColor.withOpacity(0.7))),
      ],
    );
  }
}


/// Forecast demand of a station (per-station attention LSTM): low / mid / high,
/// in the flag colours — bleu = low, blanc = mid, rouge = high.
Color demandColor(String? level) {
  switch (level) {
    case 'high':
      return AppColors.rouge;
    case 'mid':
      return AppColors.blanc;
    case 'low':
      return AppColors.bleu;
    default:
      return AppColors.ink;
  }
}

class DemandPill extends StatelessWidget {
  final String? level;
  const DemandPill({super.key, required this.level});

  @override
  Widget build(BuildContext context) {
    switch (level) {
      case 'high':
        return const StatusPill(label: 'High demand', icon: Icons.trending_up_rounded, tone: StatusTone.coral);
      case 'mid':
        return const StatusPill(label: 'Mid demand', icon: Icons.trending_flat_rounded, tone: StatusTone.ink, filled: false);
      case 'low':
        return const StatusPill(label: 'Low demand', icon: Icons.trending_down_rounded, tone: StatusTone.volt);
      default:
        return const SizedBox.shrink();
    }
  }
}

/// Thin blue-white-red stripe.
class TricoloreBar extends StatelessWidget {
  final double height;
  const TricoloreBar({super.key, this.height = 4});

  @override
  Widget build(BuildContext context) => SizedBox(
        height: height,
        child: const Row(children: [
          Expanded(child: ColoredBox(color: AppColors.bleu)),
          Expanded(child: ColoredBox(color: AppColors.blanc)),
          Expanded(child: ColoredBox(color: AppColors.rouge)),
        ]),
      );
}

/// Legend for the map pins: demand level in the flag colours.
class DemandLegend extends StatelessWidget {
  const DemandLegend({super.key});

  Widget _dot(Color c, String label) => Row(mainAxisSize: MainAxisSize.min, children: [
        Container(width: 12, height: 12, decoration: BoxDecoration(color: c, shape: BoxShape.circle, border: Border.all(color: AppColors.bleu, width: 1.5))),
        const SizedBox(width: 5),
        Text(label, style: const TextStyle(color: Colors.white, fontSize: 12, fontWeight: FontWeight.w600)),
      ]);

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.fromLTRB(16, 0, 16, 10),
        child: Row(children: [
          const Text('Demand:', style: TextStyle(color: Colors.white70, fontSize: 12)),
          const SizedBox(width: 10),
          _dot(AppColors.bleu, 'Low'),
          const SizedBox(width: 12),
          _dot(AppColors.blanc, 'Mid'),
          const SizedBox(width: 12),
          _dot(AppColors.rouge, 'High'),
        ]),
      );
}
