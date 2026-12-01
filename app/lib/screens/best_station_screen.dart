import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../models/models.dart';
import '../services/api_service.dart';
import '../services/app_state.dart';
import '../theme/app_theme.dart';
import '../widgets/status_pill.dart';
import 'reserve_screen.dart';

class BestStationScreen extends StatefulWidget {
  const BestStationScreen({super.key});

  @override
  State<BestStationScreen> createState() => _BestStationScreenState();
}

class _BestStationScreenState extends State<BestStationScreen> {
  double _batteryPct = 50;
  bool _loading = true;
  String? _error;
  SuggestionResult? _result;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final appState = Provider.of<AppState>(context, listen: false);
    final user = appState.currentUser;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final result = await ApiService.instance.getSuggestedStations(
        lat: appState.simulatedLat,
        lon: appState.simulatedLon,
        userId: user?.id,
        currentBatteryPct: _batteryPct,
        limit: 5,
      );
      setState(() {
        _result = result;
        _loading = false;
      });
    } catch (e) {
      setState(() {
        _error = '$e';
        _loading = false;
      });
    }
  }

  Future<void> _reserveAt(StationSuggestion s) async {
    // Build a minimal MapStation to hand off to the existing reserve
    // flow — the reserve screen re-fetches live connector details
    // itself, this just needs id/name/location/type to get there.
    final appState = Provider.of<AppState>(context, listen: false);
    final station = MapStation(
      id: s.stationId,
      nomStation: s.stationName,
      stationType: s.stationType,
      latitude: appState.simulatedLat, // placeholder — real coords not
      longitude: appState.simulatedLon, // needed by reserve_screen's logic
      gratuit: s.pricePerKwh == 0,
      pricePerKwh: s.pricePerKwh,
      demandWeight: s.demandWeight,
      demandLevel: s.demandLevel,
      conditionAcces: null,
      connectors: [
        MapConnector(
          id: s.connectorId,
          chargerType: 'type_2',
          puissanceNominale: 0,
          currentOccupation: 'libre',
        ),
      ],
    );
    Navigator.of(context).push(
      MaterialPageRoute(builder: (_) => ReserveScreen(station: station)),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.surface,
      appBar: AppBar(title: const Text('Best station for me')),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.all(AppSpacing.md),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('Your current battery level', style: Theme.of(context).textTheme.titleMedium),
                SliderTheme(
                  data: SliderTheme.of(context).copyWith(
                    activeTrackColor: AppColors.volt,
                    thumbColor: AppColors.volt,
                    inactiveTrackColor: AppColors.divider,
                  ),
                  child: Slider(
                    value: _batteryPct,
                    min: 0,
                    max: 100,
                    divisions: 20,
                    label: '${_batteryPct.round()}%',
                    onChanged: (v) => setState(() => _batteryPct = v),
                    onChangeEnd: (_) => _load(),
                  ),
                ),
                Text('${_batteryPct.round()}%',
                    style: const TextStyle(fontWeight: FontWeight.w600, color: AppColors.textMuted)),
                if (_result != null) ...[
                  const SizedBox(height: AppSpacing.sm),
                  StatusPill(
                    label: _result!.isReliabilityMode
                        ? 'Reliability mode'
                        : _result!.isPriceMode
                            ? 'Price mode'
                            : 'Balanced mode',
                    icon: _result!.isReliabilityMode
                        ? Icons.bolt_rounded
                        : _result!.isPriceMode
                            ? Icons.euro_rounded
                            : Icons.tune_rounded,
                    tone: _result!.isReliabilityMode
                        ? StatusTone.amber
                        : _result!.isPriceMode
                            ? StatusTone.volt
                            : StatusTone.neutral,
                    filled: false,
                  ),
                  const SizedBox(height: 4),
                  // The backend's actual reason — always shown, so it's
                  // clear WHY this mode fired (self-declared priority
                  // status vs. battery threshold vs. balanced default)
                  // rather than just a generic label with no explanation.
                  Text(
                    _result!.reason,
                    style: const TextStyle(fontSize: 12, color: AppColors.textMuted),
                  ),
                ],
              ],
            ),
          ),
          const Divider(height: 1),
          Expanded(
            child: _loading
                ? const Center(child: CircularProgressIndicator(color: AppColors.volt))
                : _error != null
                    ? Center(child: Text(_error!))
                    : (_result == null || _result!.suggestions.isEmpty)
                        ? const Center(child: Text('No available stations found nearby.'))
                        : ListView.separated(
                            padding: const EdgeInsets.all(AppSpacing.md),
                            itemCount: _result!.suggestions.length,
                            separatorBuilder: (_, __) => const SizedBox(height: AppSpacing.sm),
                            itemBuilder: (_, i) {
                              final s = _result!.suggestions[i];
                              final isBest = i == 0;
                              return Container(
                                padding: const EdgeInsets.all(AppSpacing.md),
                                decoration: BoxDecoration(
                                  color: AppColors.surfaceCard,
                                  borderRadius: BorderRadius.circular(AppRadius.md),
                                  border: Border.all(
                                    color: isBest ? AppColors.volt : AppColors.divider,
                                    width: isBest ? 2 : 1,
                                  ),
                                ),
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Row(
                                      children: [
                                        if (isBest)
                                          const Padding(
                                            padding: EdgeInsets.only(right: 6),
                                            child: Icon(Icons.star_rounded, color: AppColors.volt, size: 18),
                                          ),
                                        Expanded(
                                          child: Text(s.stationName,
                                              style: const TextStyle(fontWeight: FontWeight.w700)),
                                        ),
                                      ],
                                    ),
                                    const SizedBox(height: 8),
                                    Wrap(
                                      spacing: 8,
                                      runSpacing: 6,
                                      children: [
                                        StatusPill(
                                          label: '${s.distanceKm.toStringAsFixed(1)} km',
                                          icon: Icons.directions_car_rounded,
                                          tone: StatusTone.neutral,
                                          filled: false,
                                        ),
                                        StatusPill(
                                          label: s.pricePerKwh == 0
                                              ? 'Free'
                                              : '€${s.pricePerKwh.toStringAsFixed(3)}/kWh',
                                          icon: Icons.euro_rounded,
                                          tone: s.isPeakHour ? StatusTone.amber : StatusTone.volt,
                                          filled: false,
                                        ),
                                        DemandPill(level: s.demandLevel),
                                        if (!s.isAvailableNow)
                                          StatusPill(
                                            label: s.availableAt != null
                                                ? 'Busy till ${s.availableAt!.toLocal().hour.toString().padLeft(2, '0')}:'
                                                    '${s.availableAt!.toLocal().minute.toString().padLeft(2, '0')}'
                                                : 'Busy ~${s.waitMinutes.round()} min',
                                            icon: Icons.schedule_rounded,
                                            tone: StatusTone.coral,
                                            filled: false,
                                          ),
                                      ],
                                    ),
                                    const SizedBox(height: 10),
                                    SizedBox(
                                      width: double.infinity,
                                      child: OutlinedButton(
                                        onPressed: () => _reserveAt(s),
                                        child: Text(s.isAvailableNow
                                            ? 'Reserve'
                                            : 'Reserve (free in ~${s.waitMinutes.round()} min)'),
                                      ),
                                    ),
                                  ],
                                ),
                              );
                            },
                          ),
          ),
        ],
      ),
    );
  }
}
