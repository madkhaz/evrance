import 'dart:async';
import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart';
import 'package:provider/provider.dart';
import '../models/models.dart';
import '../services/api_service.dart';
import '../services/app_state.dart';
import '../theme/app_theme.dart';
import '../widgets/status_pill.dart';
import 'reserve_screen.dart';

class MapScreen extends StatefulWidget {
  const MapScreen({super.key});

  @override
  State<MapScreen> createState() => _MapScreenState();
}

class _MapScreenState extends State<MapScreen> {
  List<MapStation> _stations = [];
  bool _loading = true;
  String? _error;
  Timer? _autoRefreshTimer;

  @override
  void initState() {
    super.initState();
    _loadStations();
    // Auto-refresh so status changes made OUTSIDE the app (admin script,
    // Swagger, another simulated user reserving) show up without the
    // user needing to manually tap refresh — important for demoing
    // live changes.
    _autoRefreshTimer = Timer.periodic(
        const Duration(seconds: 8), (_) => _loadStations(silent: true));
  }

  @override
  void dispose() {
    _autoRefreshTimer?.cancel();
    super.dispose();
  }

  Future<void> _loadStations({bool silent = false}) async {
    if (!silent) {
      setState(() {
        _loading = true;
        _error = null;
      });
    }
    try {
      // No lat/lon/radius filter — shows every station regardless of
      // where it's located, so newly listed home chargers always
      // appear no matter what coordinates were entered.
      final stations = await ApiService.instance.getMapStations();
      setState(() {
        _stations = stations;
        _loading = false;
      });
    } catch (e) {
      if (!silent) {
        setState(() {
          _error = 'Could not load stations: $e';
          _loading = false;
        });
      }
      // silent refresh failures are ignored — the last good state stays
      // on screen rather than replacing it with an error every 8s
    }
  }

  bool _isBusy(MapStation s) => s.connectors.any(
      (c) => c.currentOccupation == 'occupe' || c.currentOccupation == 'reserve');

  /// Pin colour = forecast demand of the station at this hour (per-station
  /// attention LSTM): bleu = low, blanc = mid, rouge = high. Stations without
  /// a forecast (home chargers) stay bleu nuit. "Busy right now" is shown
  /// separately, as an orange ring around the pin.
  Color _pinColor(MapStation s) {
    if (s.isHomeCharger || s.demandLevel == null) return AppColors.ink;
    return demandColor(s.demandLevel);
  }

  IconData _pinIcon(MapStation s) =>
      s.isHomeCharger ? Icons.house_rounded : Icons.ev_station_rounded;

  @override
  Widget build(BuildContext context) {
    final appState = Provider.of<AppState>(context);
    final myLocation = LatLng(appState.simulatedLat, appState.simulatedLon);

    return Scaffold(
      appBar: AppBar(
        title: Text('Stations — ${appState.simulatedCityName}'),
        bottom: const PreferredSize(preferredSize: Size.fromHeight(32), child: DemandLegend()),
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator(color: AppColors.volt))
          : _error != null
              ? Center(
                  child: Padding(
                    padding: const EdgeInsets.all(24),
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Text(_error!, textAlign: TextAlign.center),
                        const SizedBox(height: 12),
                        ElevatedButton(
                          onPressed: _loadStations,
                          child: const Text('Retry'),
                        ),
                      ],
                    ),
                  ),
                )
              : FlutterMap(
                  options: MapOptions(
                    initialCenter: myLocation,
                    initialZoom: 12,
                  ),
                  children: [
                    // OpenStreetMap's own tiles: no API key and no "API KEY REQUIRED" watermark
                    TileLayer(
                      urlTemplate: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
                      userAgentPackageName: 'com.fyp595.app',
                    ),
                    MarkerLayer(
                      markers: [
                        // "You are here" — the simulated current location
                        Marker(
                          point: myLocation,
                          width: 46,
                          height: 46,
                          child: const _MyLocationDot(),
                        ),
                        ..._stations.map(
                          (s) => Marker(
                            point: LatLng(s.latitude, s.longitude),
                            width: 42,
                            height: 42,
                            child: GestureDetector(
                              onTap: () => _openStation(s),
                              child: _MapPin(color: _pinColor(s), icon: _pinIcon(s), busy: _isBusy(s)),
                            ),
                          ),
                        ),
                      ],
                    ),
                    RichAttributionWidget(
                      attributions: [
                        TextSourceAttribution('OpenStreetMap contributors'),
                        TextSourceAttribution('CARTO'),
                      ],
                    ),
                  ],
                ),
      floatingActionButton: FloatingActionButton(
        onPressed: _loadStations,
        child: const Icon(Icons.refresh_rounded),
      ),
    );
  }

  void _openStation(MapStation station) {
    final appState = Provider.of<AppState>(context, listen: false);
    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (_) => _StationSheet(
        station: station,
        pinColor: _pinColor(station),
        pinIcon: _pinIcon(station),
        isOwnStation: appState.currentUser != null &&
            station.ownerId == appState.currentUser!.id,
        distanceKm: appState.distanceKmTo(station.latitude, station.longitude),
        onReserve: () {
          Navigator.of(context).pop();
          Navigator.of(context).push(
            MaterialPageRoute(builder: (_) => ReserveScreen(station: station)),
          );
        },
      ),
    );
  }
}

/// Map pin with a solid color disc and a white ring — reads clearly
/// against the OSM tile colors, distinct from the default teardrop pin.
class _MapPin extends StatelessWidget {
  final Color color;
  final IconData icon;
  final bool busy;
  const _MapPin({required this.color, required this.icon, this.busy = false});

  @override
  Widget build(BuildContext context) {
    final isWhite = color == AppColors.blanc;            // mid demand: white pin, blue icon and border
    return Container(
      decoration: BoxDecoration(
        color: color,
        shape: BoxShape.circle,
        border: Border.all(color: busy ? AppColors.amber : (isWhite ? AppColors.bleu : Colors.white), width: busy ? 3.5 : 2.5),
        boxShadow: [BoxShadow(color: Colors.black.withOpacity(0.25), blurRadius: 6)],
      ),
      child: Icon(icon, color: isWhite ? AppColors.bleu : Colors.white, size: 20),
    );
  }
}

class _StationSheet extends StatelessWidget {
  final MapStation station;
  final Color pinColor;
  final IconData pinIcon;
  final bool isOwnStation;
  final double distanceKm;
  final VoidCallback onReserve;

  const _StationSheet({
    required this.station,
    required this.pinColor,
    required this.pinIcon,
    required this.isOwnStation,
    required this.distanceKm,
    required this.onReserve,
  });

  StatusTone _occupationTone(String? occ) {
    switch (occ) {
      case 'occupe':
        return StatusTone.coral;
      case 'reserve':
        return StatusTone.amber;
      case 'libre':
        return StatusTone.volt;
      default:
        return StatusTone.neutral;
    }
  }

  IconData _occupationIcon(String? occ) {
    switch (occ) {
      case 'occupe':
        return Icons.bolt_rounded;
      case 'reserve':
        return Icons.schedule_rounded;
      case 'libre':
        return Icons.check_circle_rounded;
      default:
        return Icons.help_outline_rounded;
    }
  }

  String _occupationLabel(MapConnector c) {
    String _until() {
      if (c.reservedUntil == null) return '';
      final t = c.reservedUntil!.toLocal();
      final h = t.hour.toString().padLeft(2, '0');
      final m = t.minute.toString().padLeft(2, '0');
      return ' till $h:$m';
    }

    switch (c.currentOccupation) {
      case 'occupe':
        return 'Busy${_until()}';
      case 'reserve':
        return 'Reserved${_until()}';
      case 'libre':
        return 'Available';
      default:
        return 'Unknown';
    }
  }

  @override
  Widget build(BuildContext context) {
    // "Accès réservé" public points (staff, residents, guests, fleets) can't be booked here.
    final restricted = station.stationType == 'public_irve' &&
        (station.conditionAcces ?? '').trim().toLowerCase() == 'accès réservé';
    final user = Provider.of<AppState>(context, listen: false).currentUser;
    final allBusy = station.connectors.isNotEmpty &&
        station.connectors.every((c) => c.currentOccupation == 'occupe' || c.currentOccupation == 'reserve');
    final canQueue = allBusy && user?.priorityCategory != null;
    return Container(
      decoration: const BoxDecoration(
        color: AppColors.surfaceCard,
        borderRadius: BorderRadius.only(
          topLeft: Radius.circular(AppRadius.lg),
          topRight: Radius.circular(AppRadius.lg),
        ),
      ),
      padding: const EdgeInsets.fromLTRB(AppSpacing.md, AppSpacing.sm, AppSpacing.md, AppSpacing.lg),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Center(
            child: Container(
              width: 40, height: 4,
              margin: const EdgeInsets.only(bottom: AppSpacing.md),
              decoration: BoxDecoration(color: AppColors.divider, borderRadius: BorderRadius.circular(2)),
            ),
          ),
          Row(
            children: [
              Container(
                width: 40, height: 40,
                decoration: BoxDecoration(color: (pinColor == AppColors.blanc ? AppColors.bleu : pinColor).withOpacity(0.12), shape: BoxShape.circle),
                child: Icon(pinIcon, color: pinColor == AppColors.blanc ? AppColors.bleu : pinColor, size: 20),   // mid demand (white pin) -> blue icon
              ),
              const SizedBox(width: AppSpacing.sm),
              Expanded(
                child: Text(station.nomStation, style: Theme.of(context).textTheme.titleLarge),
              ),
            ],
          ),
          const SizedBox(height: AppSpacing.sm),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              StatusPill(
                label: station.isHomeCharger ? 'Home charger' : 'Public station',
                icon: station.isHomeCharger ? Icons.house_rounded : Icons.ev_station_rounded,
                tone: StatusTone.ink,
                filled: false,
              ),
              StatusPill(
                label: '${distanceKm.toStringAsFixed(1)} km away',
                icon: Icons.directions_car_rounded,
                tone: StatusTone.neutral,
                filled: false,
              ),
              StatusPill(
                label: station.gratuit
                    ? 'Free'
                    : (station.pricePerKwh != null
                        ? '€${station.pricePerKwh!.toStringAsFixed(2)}/kWh'
                        : 'Price on request'),
                icon: Icons.euro_rounded,
                tone: StatusTone.amber,
                filled: false,
              ),
              DemandPill(level: station.demandLevel),
              if (restricted)
                const StatusPill(
                  label: 'Restricted access',
                  icon: Icons.lock_outline_rounded,
                  tone: StatusTone.coral,
                  filled: false,
                ),
            ],
          ),
          if (station.demandLevel != null) ...[
            const SizedBox(height: AppSpacing.sm),
            Text(
              'Forecast for this hour by the station demand model: about '
              '${((station.demandWeight ?? 0) * 100).round()}% of plugs in use. '
              'Busier hours cost more.',
              style: const TextStyle(color: AppColors.textMuted, fontSize: 12.5),
            ),
          ],
          const SizedBox(height: AppSpacing.md),
          const Divider(),
          const SizedBox(height: AppSpacing.sm),
          ...station.connectors.map((c) => Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: Row(
                  children: [
                    Expanded(
                      child: Text('${c.displayName} · ${c.puissanceNominale.toStringAsFixed(0)}kW',
                          style: const TextStyle(fontWeight: FontWeight.w500)),
                    ),
                    StatusPill(
                      label: _occupationLabel(c),
                      icon: _occupationIcon(c.currentOccupation),
                      tone: _occupationTone(c.currentOccupation),
                    ),
                  ],
                ),
              )),
          const SizedBox(height: AppSpacing.sm),
          if (isOwnStation)
            Container(
              padding: const EdgeInsets.all(AppSpacing.sm),
              decoration: BoxDecoration(
                color: AppColors.surface,
                borderRadius: BorderRadius.circular(AppRadius.sm),
              ),
              child: const Row(
                children: [
                  Icon(Icons.info_outline_rounded, size: 16, color: AppColors.textMuted),
                  SizedBox(width: 8),
                  Expanded(
                    child: Text("This is your own charger — you can't reserve it.",
                        style: TextStyle(color: AppColors.textMuted, fontSize: 12.5)),
                  ),
                ],
              ),
            )
          else if (restricted)
            Container(
              padding: const EdgeInsets.all(AppSpacing.sm),
              decoration: BoxDecoration(
                color: AppColors.surface,
                borderRadius: BorderRadius.circular(AppRadius.sm),
              ),
              child: const Row(
                children: [
                  Icon(Icons.lock_outline_rounded, size: 16, color: AppColors.textMuted),
                  SizedBox(width: 8),
                  Expanded(
                    child: Text(
                        'Restricted access (staff, residents, guests or fleet vehicles). It can\'t be booked here.',
                        style: TextStyle(color: AppColors.textMuted, fontSize: 12.5)),
                  ),
                ],
              ),
            )
          else
            Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                ElevatedButton.icon(
                  onPressed: onReserve,
                  icon: const Icon(Icons.bolt_rounded, size: 18),
                  label: Text(canQueue ? 'Queue for the next free slot' : 'Reserve'),
                ),
                if (canQueue)
                  const Padding(
                    padding: EdgeInsets.only(top: 6),
                    child: Text(
                      'Priority access: if it frees up within an hour, your booking starts when it does.',
                      style: TextStyle(color: AppColors.textMuted, fontSize: 12),
                    ),
                  ),
              ],
            ),
        ],
      ),
    );
  }
}

/// "You are here" marker for the simulated current location.
class _MyLocationDot extends StatelessWidget {
  const _MyLocationDot();

  @override
  Widget build(BuildContext context) {
    return Stack(
      alignment: Alignment.center,
      children: [
        Container(
          width: 46,
          height: 46,
          decoration: BoxDecoration(
            shape: BoxShape.circle,
            color: AppColors.volt.withOpacity(0.2),
          ),
        ),
        Container(
          width: 18,
          height: 18,
          decoration: BoxDecoration(
            shape: BoxShape.circle,
            color: AppColors.volt,
            border: Border.all(color: Colors.white, width: 3),
            boxShadow: [
              BoxShadow(color: Colors.black.withOpacity(0.3), blurRadius: 4),
            ],
          ),
        ),
      ],
    );
  }
}
