import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../models/models.dart';
import '../services/api_service.dart';
import '../services/app_state.dart';
import '../theme/app_theme.dart';
import '../widgets/status_pill.dart';
import 'home_screen.dart';

class ReserveScreen extends StatefulWidget {
  final MapStation station;
  const ReserveScreen({super.key, required this.station});

  @override
  State<ReserveScreen> createState() => _ReserveScreenState();
}

class _ReserveScreenState extends State<ReserveScreen> {
  double _batteryPct = 30;
  double _targetPct = 80;
  DateTime _selectedDate = DateTime.now();
  TimeOfDay _selectedTime = TimeOfDay.fromDateTime(
      DateTime.now().add(const Duration(hours: 1)));

  DemandPrediction? _prediction;
  bool _loadingPrediction = false;
  bool _submitting = false;
  String? _error;
  Reservation? _confirmedReservation;

  // Checked up front, before showing the reservation form at all — the
  // backend enforces "one active reservation at a time" too, but
  // finding out only after filling in the whole form is a bad
  // experience, so we check and block/prompt here first.
  bool _checkingExisting = true;
  Reservation? _existingActive;
  bool _cancellingExisting = false;

  // Support for users with more than one vehicle — defaults to their
  // primary vehicle, but they can switch for this specific reservation.
  List<Vehicle> _vehicles = [];
  Vehicle? _selectedVehicle;
  bool _loadingVehicles = true;

  // Real region + domain, resolved server-side from the station's
  // actual coordinates/type (see app/services/region_lookup.py) —
  // falls back to Île-de-France / Entreprise ouvert au public only if
  // the backend somehow returned neither (shouldn't happen for stations
  // created after this fix).
  String get _region => widget.station.region ?? 'Île-de-France';
  String get _domain => widget.station.demandDomain ?? 'Entreprise, ouvert au public';

  /// The connector this booking targets: a free one if any, otherwise the one that frees up
  /// soonest (that is the one a priority driver can queue for). It used to be blindly the
  /// first connector, so a busy first connector hid a free second one.
  MapConnector get _bestConnector {
    final cs = widget.station.connectors;
    final free = cs.where((c) => c.currentOccupation == 'libre');
    if (free.isNotEmpty) return free.first;
    final timed = cs.where((c) => c.reservedUntil != null).toList()
      ..sort((a, b) => a.reservedUntil!.compareTo(b.reservedUntil!));
    return timed.isNotEmpty ? timed.first : cs.first;
  }

  DateTime get _startTime => DateTime(
        _selectedDate.year,
        _selectedDate.month,
        _selectedDate.day,
        _selectedTime.hour,
        _selectedTime.minute,
      );

  Future<void> _pickDate() async {
    final picked = await showDatePicker(
      context: context,
      initialDate: _selectedDate,
      firstDate: DateTime.now(),
      lastDate: DateTime.now().add(const Duration(days: 30)),
    );
    if (picked != null) setState(() => _selectedDate = picked);
  }

  Future<void> _pickTime() async {
    final picked = await showTimePicker(context: context, initialTime: _selectedTime);
    if (picked != null) setState(() => _selectedTime = picked);
  }

  @override
  void initState() {
    super.initState();
    _checkExistingReservation();
    _loadPrediction();
    _loadVehicles();
  }

  Future<void> _loadVehicles() async {
    final user = Provider.of<AppState>(context, listen: false).currentUser;
    if (user == null) {
      setState(() => _loadingVehicles = false);
      return;
    }
    try {
      final vehicles = await ApiService.instance.getMyVehicles(user.id);
      setState(() {
        _vehicles = vehicles;
        _selectedVehicle = vehicles.isNotEmpty
            ? vehicles.firstWhere((v) => v.isPrimary, orElse: () => vehicles.first)
            : null;
        _loadingVehicles = false;
      });
    } catch (_) {
      // fall back silently — the backend defaults to the primary
      // vehicle anyway if no vehicle_id is sent
      setState(() => _loadingVehicles = false);
    }
  }

  Future<void> _checkExistingReservation() async {
    final user = Provider.of<AppState>(context, listen: false).currentUser;
    if (user == null) {
      setState(() => _checkingExisting = false);
      return;
    }
    try {
      final reservations = await ApiService.instance.getMyReservations(user.id);
      final active = reservations.where((r) => r.status == 'confirmed').toList();
      setState(() {
        _existingActive = active.isNotEmpty ? active.first : null;
        _checkingExisting = false;
      });
    } catch (_) {
      // if the check itself fails, fall through to the normal form —
      // the backend's own rule still protects against a double booking
      setState(() => _checkingExisting = false);
    }
  }

  Future<void> _cancelExistingAndProceed() async {
    if (_existingActive == null) return;
    setState(() => _cancellingExisting = true);
    try {
      await ApiService.instance.cancelReservation(_existingActive!.id);
      setState(() {
        _existingActive = null;
        _cancellingExisting = false;
      });
    } catch (e) {
      setState(() => _cancellingExisting = false);
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text('Could not cancel: $e')));
      }
    }
  }

  Future<void> _loadPrediction() async {
    // stations of the per-station demand model already carry their own forecast
    if (widget.station.demandLevel != null) return;
    setState(() => _loadingPrediction = true);
    try {
      final pred = await ApiService.instance.predictDemand(_region, _domain);
      setState(() => _prediction = pred);
    } catch (_) {
      // non-fatal — reservation can still proceed without the demand hint
    } finally {
      setState(() => _loadingPrediction = false);
    }
  }

  double get _energyNeededKWh {
    final capacity = _selectedVehicle?.batteryCapacityKWh ??
        Provider.of<AppState>(context, listen: false).currentUser?.batteryCapacityKWh;
    if (capacity == null) return 0;
    final pct = (_targetPct - _batteryPct).clamp(0, 100);
    return capacity * pct / 100.0;
  }

  // Live preview only — mirrors app/services/charging_time.py exactly
  // (full connector power up to 80% SoC, then a real linear taper down
  // to 25% power by 100%), so the driver sees a realistic estimate
  // while adjusting the sliders. The backend recomputes this
  // authoritatively when the reservation is actually created — this
  // client-side copy is never sent, just shown.
  static const double _taperStartPct = 80.0;
  static const double _taperEndPowerFraction = 0.25;

  double _powerAtSoc(double socPct, double ratedPowerKw) {
    if (socPct <= _taperStartPct) return ratedPowerKw;
    final taperFraction =
        ((socPct - _taperStartPct) / (100.0 - _taperStartPct)).clamp(0.0, 1.0);
    return ratedPowerKw * (1 - (1 - _taperEndPowerFraction) * taperFraction);
  }

  double get _estimatedChargingMinutes {
    final capacity = _selectedVehicle?.batteryCapacityKWh ??
        Provider.of<AppState>(context, listen: false).currentUser?.batteryCapacityKWh;
    if (capacity == null || widget.station.connectors.isEmpty) return 0;
    final ratedPower = _bestConnector.puissanceNominale;
    if (_targetPct <= _batteryPct || ratedPower <= 0) return 0;

    double minutes = 0;

    final seg1End = _targetPct < _taperStartPct ? _targetPct : _taperStartPct;
    if (seg1End > _batteryPct) {
      final energy1 = capacity * (seg1End - _batteryPct) / 100.0;
      minutes += (energy1 / ratedPower) * 60;
    }

    if (_targetPct > _taperStartPct) {
      final seg2Start = _batteryPct > _taperStartPct ? _batteryPct : _taperStartPct;
      final pStart = _powerAtSoc(seg2Start, ratedPower);
      final pEnd = _powerAtSoc(_targetPct, ratedPower);
      final avgPower = (pStart + pEnd) / 2;
      final energy2 = capacity * (_targetPct - seg2Start) / 100.0;
      if (avgPower > 0) minutes += (energy2 / avgPower) * 60;
    }

    return minutes;
  }

  String get _estimatedChargingTimeLabel {
    final minutes = _estimatedChargingMinutes;
    if (minutes < 60) return '${minutes.round()} min';
    final hours = minutes ~/ 60;
    final mins = (minutes % 60).round();
    return mins == 0 ? '${hours}h' : '${hours}h ${mins}min';
  }

  // Real French TOU (heures pleines/creuses) schedule: peak 06:00-22:00,
  // off-peak 22:00-06:00. Multiplier from EDF's real Zen Fixe tariff
  // (€0.1507 off-peak / €0.1966 peak) — matches the backend's
  // app/services/tou_pricing.py exactly, so this preview matches what
  // gets charged.
  static const double _offPeakMultiplier = 0.1507 / 0.1966;

  bool get _isPeakHour => _selectedTime.hour >= 6 && _selectedTime.hour < 22;

  /// null when the station is free, or when no real price was published
  /// for it (common in the open dataset — many operators only show a
  /// generic "check with operator" disclaimer instead of a rate).
  double? get _effectivePricePerKwh {
    if (widget.station.pricePerKwh == null) return null;
    return _isPeakHour
        ? widget.station.pricePerKwh
        : widget.station.pricePerKwh! * _offPeakMultiplier;
  }

  double? get _estimatedTotalPrice {
    if (widget.station.gratuit) return 0;
    if (_effectivePricePerKwh == null) return null;
    return _energyNeededKWh * _effectivePricePerKwh!;
  }

  Future<void> _confirmReservation() async {
    final user = Provider.of<AppState>(context, listen: false).currentUser;
    if (user == null) return;

    setState(() {
      _submitting = true;
      _error = null;
    });

    try {
      final connectorId = _bestConnector.id;
      final result = await ApiService.instance.createReservation(
        userId: user.id,
        stationId: widget.station.id,
        connectorId: connectorId,
        startTime: _startTime,
        batteryPctAtReservation: _batteryPct,
        targetPct: _targetPct,
        vehicleId: _selectedVehicle?.id,
      );
      setState(() => _confirmedReservation = result);
    } catch (e) {
      setState(() => _error = 'Reservation failed: $e');
    } finally {
      setState(() => _submitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_checkingExisting) {
      return const Scaffold(
        backgroundColor: AppColors.surface,
        body: Center(child: CircularProgressIndicator(color: AppColors.volt)),
      );
    }

    if (_existingActive != null) {
      final e = _existingActive!;
      return Scaffold(
        backgroundColor: AppColors.surface,
        appBar: AppBar(title: const Text('Active reservation')),
        body: Padding(
          padding: const EdgeInsets.all(AppSpacing.lg),
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Container(
                width: 88, height: 88,
                decoration: BoxDecoration(color: AppColors.amber.withOpacity(0.15), shape: BoxShape.circle),
                child: const Icon(Icons.event_busy_rounded, color: AppColors.amber, size: 44),
              ),
              const SizedBox(height: AppSpacing.lg),
              Text('You already have a reservation',
                  textAlign: TextAlign.center,
                  style: Theme.of(context).textTheme.headlineMedium),
              const SizedBox(height: AppSpacing.sm),
              Text(
                'You have an active reservation at "${e.stationName}" — '
                'only one at a time is allowed. Cancel it to book this station instead.',
                textAlign: TextAlign.center,
                style: const TextStyle(color: AppColors.textMuted),
              ),
              const SizedBox(height: AppSpacing.lg),
              Container(
                padding: const EdgeInsets.all(AppSpacing.md),
                decoration: BoxDecoration(
                  color: AppColors.surfaceCard,
                  borderRadius: BorderRadius.circular(AppRadius.md),
                  border: Border.all(color: AppColors.divider),
                ),
                child: Row(
                  children: [
                    const Icon(Icons.ev_station_rounded, color: AppColors.ink),
                    const SizedBox(width: AppSpacing.sm),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(e.stationName, style: const TextStyle(fontWeight: FontWeight.w700)),
                          Text(
                              '${e.startTime.day}/${e.startTime.month} at '
                              '${e.startTime.hour.toString().padLeft(2, '0')}:'
                              '${e.startTime.minute.toString().padLeft(2, '0')}',
                              style: const TextStyle(color: AppColors.textMuted, fontSize: 12.5)),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: AppSpacing.xl),
              SizedBox(
                width: double.infinity,
                child: ElevatedButton.icon(
                  onPressed: _cancellingExisting ? null : _cancelExistingAndProceed,
                  icon: _cancellingExisting
                      ? const SizedBox(
                          width: 16, height: 16,
                          child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                      : const Icon(Icons.close_rounded, size: 18),
                  label: Text(_cancellingExisting
                      ? 'Cancelling...'
                      : 'Cancel it and book this station'),
                ),
              ),
              const SizedBox(height: AppSpacing.sm),
              TextButton(
                onPressed: () => Navigator.of(context).pop(),
                child: const Text('Keep my existing reservation'),
              ),
            ],
          ),
        ),
      );
    }

    if (_confirmedReservation != null) {
      final r = _confirmedReservation!;
      return Scaffold(
        backgroundColor: AppColors.surface,
        appBar: AppBar(title: const Text('Reservation confirmed')),
        body: Padding(
          padding: const EdgeInsets.all(AppSpacing.lg),
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Container(
                width: 88, height: 88,
                decoration: BoxDecoration(color: AppColors.volt.withOpacity(0.15), shape: BoxShape.circle),
                child: const Icon(Icons.check_rounded, color: AppColors.voltDark, size: 44),
              ),
              const SizedBox(height: AppSpacing.lg),
              Text(widget.station.nomStation,
                  textAlign: TextAlign.center,
                  style: Theme.of(context).textTheme.headlineMedium),
              if (r.vehicleMake != null) ...[
                const SizedBox(height: 4),
                Text('${r.vehicleMake} ${r.vehicleModel}',
                    style: const TextStyle(color: AppColors.textMuted, fontSize: 13)),
              ],
              const SizedBox(height: AppSpacing.sm),
              StatusPill(
                label: '${r.energyNeededKWh.toStringAsFixed(1)} kWh needed',
                icon: Icons.battery_charging_full_rounded,
                tone: StatusTone.ink,
                filled: false,
              ),
              if (r.estimatedDurationMinutes != null) ...[
                const SizedBox(height: AppSpacing.sm),
                StatusPill(
                  label: r.estimatedDurationMinutes! < 60
                      ? '${r.estimatedDurationMinutes!.round()} min charging time'
                      : '${(r.estimatedDurationMinutes! / 60).toStringAsFixed(1)}h charging time',
                  icon: Icons.timer_outlined,
                  tone: StatusTone.ink,
                  filled: false,
                ),
              ],
              if (r.totalCost != null) ...[
                const SizedBox(height: AppSpacing.sm),
                StatusPill(
                  label: r.totalCost == 0
                      ? 'Free session'
                      : '€${r.totalCost!.toStringAsFixed(2)}'
                        '${r.isPeakHour == false ? " · saved by charging off-peak" : " · peak rate"}',
                  icon: r.isPeakHour == false ? Icons.savings_rounded : Icons.bolt_rounded,
                  tone: r.isPeakHour == false ? StatusTone.volt : StatusTone.amber,
                ),
              ],
              if (r.startTime.difference(_startTime).inMinutes > 1) ...[
                const SizedBox(height: AppSpacing.sm),
                StatusPill(
                  label: 'Queued: starts when the charger frees up at '
                      '${r.startTime.hour.toString().padLeft(2, '0')}:${r.startTime.minute.toString().padLeft(2, '0')}',
                  icon: Icons.schedule_rounded,
                  tone: StatusTone.amber,
                  filled: false,
                ),
              ],
              const SizedBox(height: AppSpacing.xl),
              SizedBox(
                width: double.infinity,
                child: ElevatedButton(
                  onPressed: () => Navigator.of(context).pushAndRemoveUntil(
                      MaterialPageRoute(builder: (_) => const HomeScreen()),
                      (route) => false),
                  child: const Text('Back to home'),
                ),
              ),
            ],
          ),
        ),
      );
    }

    return Scaffold(
      backgroundColor: AppColors.surface,
      appBar: AppBar(title: Text(widget.station.nomStation)),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(AppSpacing.md),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            if (_loadingPrediction)
              const LinearProgressIndicator(color: AppColors.volt, backgroundColor: AppColors.divider),
            if (widget.station.demandLevel != null)
              _buildStationDemandCard()
            else if (_prediction != null)
              _buildDemandCard(_prediction!),
            const SizedBox(height: AppSpacing.lg),
            Text('When do you want to charge?', style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: AppSpacing.sm),
            Row(
              children: [
                Expanded(
                  child: OutlinedButton.icon(
                    icon: const Icon(Icons.calendar_today_rounded, size: 16),
                    label: Text(
                        '${_selectedDate.day}/${_selectedDate.month}/${_selectedDate.year}'),
                    onPressed: _pickDate,
                  ),
                ),
                const SizedBox(width: AppSpacing.sm),
                Expanded(
                  child: OutlinedButton.icon(
                    icon: const Icon(Icons.access_time_rounded, size: 16),
                    label: Text(_selectedTime.format(context)),
                    onPressed: _pickTime,
                  ),
                ),
              ],
            ),
            const SizedBox(height: AppSpacing.lg),
            if (!_loadingVehicles && _vehicles.length > 1) ...[
              Text('Which car?', style: Theme.of(context).textTheme.titleMedium),
              const SizedBox(height: AppSpacing.sm),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: AppSpacing.sm),
                decoration: BoxDecoration(
                  color: AppColors.surfaceCard,
                  borderRadius: BorderRadius.circular(AppRadius.sm),
                  border: Border.all(color: AppColors.divider),
                ),
                child: DropdownButtonHideUnderline(
                  child: DropdownButton<Vehicle>(
                    value: _selectedVehicle,
                    isExpanded: true,
                    icon: const Icon(Icons.expand_more_rounded),
                    items: _vehicles
                        .map((v) => DropdownMenuItem(
                              value: v,
                              child: Row(
                                children: [
                                  const Icon(Icons.directions_car_rounded, size: 18, color: AppColors.ink),
                                  const SizedBox(width: 8),
                                  Expanded(child: Text(v.displayName)),
                                  Text('${v.batteryCapacityKWh.toStringAsFixed(0)} kWh',
                                      style: const TextStyle(color: AppColors.textMuted, fontSize: 12.5)),
                                ],
                              ),
                            ))
                        .toList(),
                    onChanged: (v) => setState(() => _selectedVehicle = v),
                  ),
                ),
              ),
              const SizedBox(height: AppSpacing.lg),
            ],
            Text('Your current battery level', style: Theme.of(context).textTheme.titleMedium),
            SliderTheme(
              data: SliderTheme.of(context).copyWith(
                activeTrackColor: AppColors.volt,
                thumbColor: AppColors.volt,
                inactiveTrackColor: AppColors.divider,
                overlayColor: AppColors.volt.withOpacity(0.15),
              ),
              child: Slider(
                value: _batteryPct,
                min: 0,
                max: 100,
                divisions: 20,
                label: '${_batteryPct.round()}%',
                onChanged: (v) => setState(() => _batteryPct = v),
              ),
            ),
            Text('${_batteryPct.round()}%',
                style: const TextStyle(fontWeight: FontWeight.w600, color: AppColors.textMuted)),
            const SizedBox(height: AppSpacing.md),
            Text('Charge target', style: Theme.of(context).textTheme.titleMedium),
            SliderTheme(
              data: SliderTheme.of(context).copyWith(
                activeTrackColor: AppColors.ink,
                thumbColor: AppColors.ink,
                inactiveTrackColor: AppColors.divider,
                overlayColor: AppColors.ink.withOpacity(0.15),
              ),
              child: Slider(
                value: _targetPct,
                min: _batteryPct,
                max: 100,
                divisions: 20,
                label: '${_targetPct.round()}%',
                onChanged: (v) => setState(() => _targetPct = v),
              ),
            ),
            Text('${_targetPct.round()}%',
                style: const TextStyle(fontWeight: FontWeight.w600, color: AppColors.textMuted)),
            const SizedBox(height: AppSpacing.lg),
            _InfoRow(
              icon: Icons.battery_charging_full_rounded,
              iconColor: AppColors.ink,
              label: 'Estimated energy needed',
              value: '${_energyNeededKWh.toStringAsFixed(1)} kWh',
            ),
            const SizedBox(height: AppSpacing.sm),
            _InfoRow(
              icon: Icons.timer_outlined,
              iconColor: AppColors.ink,
              label: 'Estimated charging time',
              value: _estimatedChargingTimeLabel,
            ),
            const SizedBox(height: AppSpacing.sm),
            _InfoRow(
              icon: _isPeakHour ? Icons.bolt_rounded : Icons.nightlight_round,
              iconColor: _isPeakHour ? AppColors.amber : AppColors.volt,
              label: _isPeakHour ? 'Peak rate (06:00-22:00)' : 'Off-peak rate (22:00-06:00)',
              value: widget.station.gratuit
                  ? 'Free'
                  : (_effectivePricePerKwh != null
                      ? '€${_effectivePricePerKwh!.toStringAsFixed(3)}/kWh'
                      : '—'),
              tint: _isPeakHour ? AppColors.amber : AppColors.volt,
            ),
            const SizedBox(height: AppSpacing.sm),
            _InfoRow(
              icon: Icons.receipt_long_rounded,
              iconColor: AppColors.ink,
              label: 'Estimated cost',
              value: widget.station.gratuit
                  ? 'Free'
                  : (_estimatedTotalPrice != null
                      ? '€${_estimatedTotalPrice!.toStringAsFixed(2)}'
                      : 'Not published'),
              emphasize: true,
            ),
            const SizedBox(height: AppSpacing.lg),
            if (_error != null)
              Container(
                margin: const EdgeInsets.only(bottom: AppSpacing.sm),
                padding: const EdgeInsets.all(AppSpacing.sm),
                decoration: BoxDecoration(
                  color: AppColors.coral.withOpacity(0.1),
                  borderRadius: BorderRadius.circular(AppRadius.sm),
                ),
                child: Text(_error!, style: const TextStyle(color: AppColors.coral, fontSize: 13)),
              ),
            SizedBox(
              width: double.infinity,
              child: ElevatedButton(
                onPressed: _submitting ? null : _confirmReservation,
                child: _submitting
                    ? const SizedBox(
                        width: 20,
                        height: 20,
                        child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                    : const Text('Confirm reservation'),
              ),
            ),
          ],
        ),
      ),
    );
  }

  /// Forecast demand of THIS station (per-station attention LSTM), in the flag colours.
  Widget _buildStationDemandCard() {
    final level = widget.station.demandLevel!;
    final pct = ((widget.station.demandWeight ?? 0) * 100).round();
    final color = level == 'high' ? AppColors.rouge : (level == 'low' ? AppColors.bleu : AppColors.ink);
    final title = level == 'high' ? 'High demand' : (level == 'low' ? 'Low demand' : 'Mid demand');
    final hint = level == 'high'
        ? 'About $pct% of plugs in use at this hour. Busier hours cost more: an earlier or later time may be cheaper.'
        : 'About $pct% of plugs in use at this hour, forecast by the station demand model.';
    return Container(
      padding: const EdgeInsets.all(AppSpacing.md),
      decoration: BoxDecoration(
        color: color.withOpacity(0.08),
        borderRadius: BorderRadius.circular(AppRadius.md),
        border: Border.all(color: color.withOpacity(0.35)),
      ),
      child: Row(
        children: [
          Icon(level == 'high' ? Icons.trending_up_rounded : (level == 'low' ? Icons.trending_down_rounded : Icons.trending_flat_rounded), color: color),
          const SizedBox(width: AppSpacing.sm),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(title, style: TextStyle(fontWeight: FontWeight.w700, color: color)),
                Text(hint, style: const TextStyle(fontSize: 12, color: AppColors.textMuted)),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildDemandCard(DemandPrediction pred) {
    final isHigh = pred.predictedDemandNorm >= 0.67;
    return Container(
      padding: const EdgeInsets.all(AppSpacing.md),
      decoration: BoxDecoration(
        color: (isHigh ? AppColors.amber : AppColors.volt).withOpacity(0.1),
        borderRadius: BorderRadius.circular(AppRadius.md),
      ),
      child: Row(
        children: [
          Icon(isHigh ? Icons.trending_up_rounded : Icons.trending_flat_rounded,
              color: isHigh ? AppColors.amber : AppColors.voltDark),
          const SizedBox(width: AppSpacing.sm),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(pred.demandLabel, style: const TextStyle(fontWeight: FontWeight.w700)),
                if (isHigh)
                  const Text(
                    'This slot looks busy — consider an earlier or later time.',
                    style: TextStyle(fontSize: 12, color: AppColors.textMuted),
                  ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

/// Consistent label/value row used for the pricing/energy summary —
/// same visual language throughout the reservation form.
class _InfoRow extends StatelessWidget {
  final IconData icon;
  final Color iconColor;
  final String label;
  final String value;
  final Color? tint;
  final bool emphasize;

  const _InfoRow({
    required this.icon,
    required this.iconColor,
    required this.label,
    required this.value,
    this.tint,
    this.emphasize = false,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(AppSpacing.md),
      decoration: BoxDecoration(
        color: tint != null ? tint!.withOpacity(0.08) : AppColors.surfaceCard,
        borderRadius: BorderRadius.circular(AppRadius.md),
        border: Border.all(color: AppColors.divider),
      ),
      child: Row(
        children: [
          Icon(icon, size: 18, color: iconColor),
          const SizedBox(width: AppSpacing.sm),
          Expanded(child: Text(label, style: const TextStyle(fontSize: 13.5))),
          Text(value,
              style: TextStyle(
                  fontWeight: FontWeight.w700, fontSize: emphasize ? 17 : 14.5)),
        ],
      ),
    );
  }
}
