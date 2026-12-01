import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:intl/intl.dart';
import '../models/models.dart';
import '../services/api_service.dart';
import '../services/app_state.dart';
import '../theme/app_theme.dart';

class ReservationsScreen extends StatefulWidget {
  const ReservationsScreen({super.key});

  @override
  State<ReservationsScreen> createState() => _ReservationsScreenState();
}

class _ReservationsScreenState extends State<ReservationsScreen> {
  List<Reservation> _reservations = [];
  bool _loading = true;
  String? _error;

  final _dateFmt = DateFormat('EEE d MMM, HH:mm');

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final user = Provider.of<AppState>(context, listen: false).currentUser;
    if (user == null) return;
    setState(() => _loading = true);
    try {
      final reservations = await ApiService.instance.getMyReservations(user.id);
      setState(() {
        _reservations = reservations;
        _loading = false;
      });
    } catch (e) {
      setState(() {
        _error = '$e';
        _loading = false;
      });
    }
  }

  Future<void> _cancel(Reservation r) async {
    try {
      await ApiService.instance.cancelReservation(r.id);
      _load();
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text('Cancel failed: $e')));
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final now = DateTime.now();
    final upcoming = _reservations.where((r) => r.startTime.isAfter(now)).toList();
    final past = _reservations.where((r) => !r.startTime.isAfter(now)).toList();

    return Scaffold(
      appBar: AppBar(title: const Text('My reservations')),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
              ? Center(child: Text(_error!))
              : _reservations.isEmpty
                  ? const Center(child: Text('No reservations yet.'))
                  : RefreshIndicator(
                      onRefresh: _load,
                      child: ListView(
                        children: [
                          if (upcoming.isNotEmpty) ...[
                            _SectionHeader('Upcoming'),
                            ...upcoming.map((r) => _ReservationTile(
                                  r, _dateFmt,
                                  onCancel: r.status == 'confirmed' ? () => _cancel(r) : null,
                                )),
                          ],
                          if (past.isNotEmpty) ...[
                            _SectionHeader('Past'),
                            ...past.map((r) => _ReservationTile(r, _dateFmt)),
                          ],
                        ],
                      ),
                    ),
    );
  }
}

class _SectionHeader extends StatelessWidget {
  final String title;
  const _SectionHeader(this.title);

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 8),
      child: Text(title,
          style: const TextStyle(fontWeight: FontWeight.bold, color: Colors.grey)),
    );
  }
}

class _ReservationTile extends StatelessWidget {
  final Reservation reservation;
  final DateFormat dateFmt;
  final VoidCallback? onCancel;
  const _ReservationTile(this.reservation, this.dateFmt, {this.onCancel});

  Color _statusColor(String status) {
    switch (status) {
      case 'confirmed':
        return AppColors.ink;
      case 'completed':
        return AppColors.volt;
      case 'cancelled':
      case 'no_show':
        return AppColors.coral;
      case 'bumped': // given to a higher-priority driver
        return AppColors.amber;
      default:
        return AppColors.textMuted;
    }
  }

  @override
  Widget build(BuildContext context) {
    return Card(
      margin: const EdgeInsets.symmetric(horizontal: 16, vertical: 6),
      child: ListTile(
        leading: CircleAvatar(
          backgroundColor: _statusColor(reservation.status).withOpacity(0.15),
          child: Icon(Icons.ev_station, color: _statusColor(reservation.status)),
        ),
        title: Text(reservation.stationName, style: const TextStyle(fontWeight: FontWeight.bold)),
        subtitle: Text(
            '${dateFmt.format(reservation.startTime)}\n'
            '${reservation.energyNeededKWh.toStringAsFixed(1)} kWh · '
            '${reservation.batteryPctAtReservation.round()}% → ${reservation.targetPct.round()}%'
            '${reservation.status == 'bumped' ? '\nThis slot went to a higher-priority driver' : ''}'),
        isThreeLine: true,
        trailing: onCancel != null
            ? TextButton(
                onPressed: onCancel,
                child: const Text('Cancel'),
              )
            : Chip(
                label: Text(reservation.status),
                backgroundColor: _statusColor(reservation.status).withOpacity(0.15),
              ),
      ),
    );
  }
}
