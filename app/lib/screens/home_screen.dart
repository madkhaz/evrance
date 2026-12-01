import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../models/models.dart';
import '../services/api_service.dart';
import '../services/app_state.dart';
import '../theme/app_theme.dart';
import '../widgets/status_pill.dart';
import 'map_screen.dart';
import 'reservations_screen.dart';
import 'list_charger_screen.dart';
import 'my_chargers_screen.dart';
import 'my_vehicles_screen.dart';
import 'best_station_screen.dart';

class HomeScreen extends StatelessWidget {
  const HomeScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final appState = Provider.of<AppState>(context);
    final user = appState.currentUser;

    return Scaffold(
      backgroundColor: AppColors.surface,
      body: CustomScrollView(
        slivers: [
          SliverToBoxAdapter(child: _HeroCard(user: user, appState: appState)),
          SliverPadding(
            padding: const EdgeInsets.fromLTRB(
                AppSpacing.md, AppSpacing.lg, AppSpacing.md, AppSpacing.md),
            sliver: SliverList(
              delegate: SliverChildListDelegate([
                Text('Get around',
                    style: Theme.of(context)
                        .textTheme
                        .titleMedium
                        ?.copyWith(color: AppColors.textMuted)),
                const SizedBox(height: AppSpacing.sm),
                GridView.count(
                  crossAxisCount: 2,
                  shrinkWrap: true,
                  physics: const NeverScrollableScrollPhysics(),
                  crossAxisSpacing: AppSpacing.sm,
                  mainAxisSpacing: AppSpacing.sm,
                  childAspectRatio: 1.05,
                  children: [
                    _ActionTile(
                      icon: Icons.map_rounded,
                      title: 'Find a station',
                      tone: StatusTone.volt,
                      onTap: () => Navigator.of(context)
                          .push(MaterialPageRoute(builder: (_) => const MapScreen())),
                    ),
                    _ActionTile(
                      icon: Icons.event_available_rounded,
                      title: 'My reservations',
                      tone: StatusTone.ink,
                      onTap: () => Navigator.of(context).push(
                          MaterialPageRoute(builder: (_) => const ReservationsScreen())),
                    ),
                    _ActionTile(
                      icon: Icons.add_home_rounded,
                      title: 'Offer my charger',
                      tone: StatusTone.amber,
                      onTap: () => Navigator.of(context).push(
                          MaterialPageRoute(builder: (_) => const ListChargerScreen())),
                    ),
                    _ActionTile(
                      icon: Icons.house_rounded,
                      title: 'My chargers',
                      tone: StatusTone.coral,
                      onTap: () => Navigator.of(context).push(
                          MaterialPageRoute(builder: (_) => const MyChargersScreen())),
                    ),
                    _ActionTile(
                      icon: Icons.directions_car_filled_rounded,
                      title: 'My vehicles',
                      tone: StatusTone.neutral,
                      onTap: () => Navigator.of(context).push(
                          MaterialPageRoute(builder: (_) => const MyVehiclesScreen())),
                    ),
                    _ActionTile(
                      icon: Icons.recommend_rounded,
                      title: 'Best station for me',
                      tone: StatusTone.volt,
                      onTap: () => Navigator.of(context).push(
                          MaterialPageRoute(builder: (_) => const BestStationScreen())),
                    ),
                  ],
                ),
                if (user != null && (user.gender != null || user.ageBand != null)) ...[
                  const SizedBox(height: AppSpacing.md),
                  TextButton.icon(
                    onPressed: () => _removePersonalDetails(context, appState),
                    icon: const Icon(Icons.privacy_tip_outlined, size: 18),
                    label: const Text('Remove my date of birth and gender'),
                  ),
                ],
              ]),
            ),
          ),
        ],
      ),
    );
  }
}

Future<void> _removePersonalDetails(BuildContext context, AppState appState) async {
  final user = appState.currentUser;
  if (user == null) return;
  final messenger = ScaffoldMessenger.of(context);
  try {
    final updated = await ApiService.instance.deletePersonalData(user.id);
    appState.setUser(updated);
    messenger.showSnackBar(const SnackBar(content: Text('Date of birth and gender removed.')));
  } catch (e) {
    messenger.showSnackBar(SnackBar(content: Text('Could not remove them: $e')));
  }
}

class _HeroCard extends StatelessWidget {
  final AppUser? user;
  final AppState appState;
  const _HeroCard({required this.user, required this.appState});

  @override
  Widget build(BuildContext context) {
    final u = user;
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.fromLTRB(
          AppSpacing.md, 56, AppSpacing.md, AppSpacing.lg),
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
                decoration: const BoxDecoration(
                  color: AppColors.volt,
                  shape: BoxShape.circle,
                ),
                child: const Icon(Icons.bolt_rounded, color: Colors.white, size: 20),
              ),
              const SizedBox(width: 10),
              Text('Evrance',
                  style: Theme.of(context)
                      .textTheme
                      .titleLarge
                      ?.copyWith(color: Colors.white, fontWeight: FontWeight.w700)),
            ],
          ),
          const SizedBox(height: AppSpacing.lg),
          if (u != null) ...[
            Text('Bonjour, ${u.fullName}',
                style: const TextStyle(
                    fontSize: 24, fontWeight: FontWeight.w700, color: Colors.white)),
            const SizedBox(height: 4),
            Text('${u.carMake} ${u.carModel} · ${u.carYear}',
                style: TextStyle(fontSize: 13, color: Colors.white.withOpacity(0.65))),
            const SizedBox(height: AppSpacing.lg),
            Row(
              children: [
                StatBlock(value: '${u.batteryCapacityKWh.toStringAsFixed(0)} kWh',
                    label: 'Battery capacity'),
                const SizedBox(width: AppSpacing.lg),
                StatBlock(value: appState.simulatedCityName, label: 'Current location',
                    valueColor: AppColors.volt),
              ],
            ),
          ],
        ],
      ),
    );
  }
}

class _ActionTile extends StatelessWidget {
  final IconData icon;
  final String title;
  final StatusTone tone;
  final VoidCallback onTap;

  const _ActionTile({
    required this.icon,
    required this.title,
    required this.tone,
    required this.onTap,
  });

  Color _tileColor() {
    switch (tone) {
      case StatusTone.volt:
        return AppColors.volt;
      case StatusTone.amber:
        return AppColors.amber;
      case StatusTone.coral:
        return AppColors.coral;
      case StatusTone.ink:
        return AppColors.ink;
      case StatusTone.neutral:
        return AppColors.textMuted;
    }
  }

  @override
  Widget build(BuildContext context) {
    final color = _tileColor();
    return Material(
      color: AppColors.surfaceCard,
      borderRadius: BorderRadius.circular(AppRadius.md),
      child: InkWell(
        borderRadius: BorderRadius.circular(AppRadius.md),
        onTap: onTap,
        child: Container(
          padding: const EdgeInsets.all(AppSpacing.md),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(AppRadius.md),
            border: Border.all(color: AppColors.divider),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Container(
                width: 42,
                height: 42,
                decoration: BoxDecoration(
                  color: color.withOpacity(0.12),
                  borderRadius: BorderRadius.circular(AppRadius.sm),
                ),
                child: Icon(icon, color: color, size: 22),
              ),
              const Spacer(),
              Text(title,
                  style: const TextStyle(fontSize: 14.5, fontWeight: FontWeight.w600)),
              const SizedBox(height: 2),
              Icon(Icons.arrow_forward_rounded, size: 16, color: AppColors.textMuted),
            ],
          ),
        ),
      ),
    );
  }
}
