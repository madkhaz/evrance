import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../services/api_service.dart';
import '../services/app_state.dart';
import '../theme/app_theme.dart';

class ListChargerScreen extends StatefulWidget {
  const ListChargerScreen({super.key});

  @override
  State<ListChargerScreen> createState() => _ListChargerScreenState();
}

class _ListChargerScreenState extends State<ListChargerScreen> {
  final _formKey = GlobalKey<FormState>();
  final _nameCtrl = TextEditingController(text: "My home charger");
  final _addressCtrl = TextEditingController();
  final _latCtrl = TextEditingController();
  final _lonCtrl = TextEditingController();
  final _priceCtrl = TextEditingController();
  final _powerCtrl = TextEditingController(text: '7.4');
  final _notesCtrl = TextEditingController();

  bool _gratuit = false;
  String _chargerType = 'type_2';

  // Simple weekly availability: which days are offered, and one shared
  // time window applied to all selected days (good enough for MVP).
  final Map<String, bool> _days = {
    'mon': false, 'tue': false, 'wed': false, 'thu': false,
    'fri': false, 'sat': false, 'sun': false,
  };
  TimeOfDay _availFrom = const TimeOfDay(hour: 18, minute: 0);
  TimeOfDay _availTo = const TimeOfDay(hour: 8, minute: 0);

  bool _submitting = false;
  String? _error;
  bool _success = false;

  String _fmt(TimeOfDay t) =>
      '${t.hour.toString().padLeft(2, '0')}:${t.minute.toString().padLeft(2, '0')}';

  Future<void> _submit() async {
    if (!_formKey.currentState!.validate()) return;
    if (!_days.values.any((v) => v)) {
      setState(() => _error = 'Select at least one available day.');
      return;
    }
    if (!_gratuit && _priceCtrl.text.trim().isEmpty) {
      setState(() => _error = 'Enter a price per kWh, or mark it as free.');
      return;
    }

    final user = Provider.of<AppState>(context, listen: false).currentUser;
    if (user == null) return;

    setState(() {
      _submitting = true;
      _error = null;
    });

    final schedule = <String, List<String>>{};
    final window = '${_fmt(_availFrom)}-${_fmt(_availTo)}';
    _days.forEach((day, selected) {
      if (selected) schedule[day] = [window];
    });

    try {
      await ApiService.instance.listHomeCharger(
        ownerId: user.id,
        nomStation: _nameCtrl.text.trim(),
        adresse: _addressCtrl.text.trim(),
        latitude: double.parse(_latCtrl.text.trim()),
        longitude: double.parse(_lonCtrl.text.trim()),
        gratuit: _gratuit,
        pricePerKwh: _gratuit ? null : double.tryParse(_priceCtrl.text.trim()),
        availabilitySchedule: schedule,
        accessNotes: _notesCtrl.text.trim().isEmpty ? null : _notesCtrl.text.trim(),
        chargerType: _chargerType,
        puissanceNominale: double.parse(_powerCtrl.text.trim()),
      );
      setState(() => _success = true);
    } catch (e) {
      setState(() => _error = 'Listing failed: $e');
    } finally {
      setState(() => _submitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_success) {
      return Scaffold(
        appBar: AppBar(title: const Text('Charger offered')),
        body: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              const Icon(Icons.check_circle_rounded, color: AppColors.volt, size: 64),
              const SizedBox(height: 16),
              const Text(
                "Your charger is now live on the map for other drivers to reserve.",
                textAlign: TextAlign.center,
              ),
              const SizedBox(height: 24),
              ElevatedButton(
                onPressed: () => Navigator.of(context).pop(),
                child: const Text('Done'),
              ),
            ],
          ),
        ),
      );
    }

    return Scaffold(
      appBar: AppBar(title: const Text('Offer your charger')),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(16),
        child: Form(
          key: _formKey,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              if (_error != null)
                Padding(
                  padding: const EdgeInsets.only(bottom: 12),
                  child: Text(_error!, style: const TextStyle(color: AppColors.coral)),
                ),
              TextFormField(
                controller: _nameCtrl,
                decoration: const InputDecoration(labelText: 'Charger name'),
                validator: (v) => (v == null || v.isEmpty) ? 'Required' : null,
              ),
              const SizedBox(height: 12),
              TextFormField(
                controller: _addressCtrl,
                decoration: const InputDecoration(labelText: 'Address'),
                validator: (v) => (v == null || v.isEmpty) ? 'Required' : null,
              ),
              const SizedBox(height: 12),
              Row(
                children: [
                  Expanded(
                    child: TextFormField(
                      controller: _latCtrl,
                      decoration: const InputDecoration(labelText: 'Latitude'),
                      keyboardType: const TextInputType.numberWithOptions(decimal: true),
                      validator: (v) =>
                          double.tryParse(v ?? '') == null ? 'Invalid' : null,
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: TextFormField(
                      controller: _lonCtrl,
                      decoration: const InputDecoration(labelText: 'Longitude'),
                      keyboardType: const TextInputType.numberWithOptions(decimal: true),
                      validator: (v) =>
                          double.tryParse(v ?? '') == null ? 'Invalid' : null,
                    ),
                  ),
                ],
              ),
              const Text(
                'Tip: use your phone GPS or drop a pin — a location picker '
                'map can replace these two fields later.',
                style: TextStyle(fontSize: 11, color: AppColors.textMuted),
              ),
              const SizedBox(height: 20),
              const Text('Charger type', style: TextStyle(fontWeight: FontWeight.bold)),
              DropdownButtonFormField<String>(
                initialValue: _chargerType,
                items: const [
                  DropdownMenuItem(value: 'type_2', child: Text('Type 2')),
                  DropdownMenuItem(value: 'combo_ccs', child: Text('CCS Combo')),
                  DropdownMenuItem(value: 'chademo', child: Text('CHAdeMO')),
                  DropdownMenuItem(value: 'ef', child: Text('Domestic socket (EF)')),
                ],
                onChanged: (v) => setState(() => _chargerType = v!),
              ),
              const SizedBox(height: 12),
              TextFormField(
                controller: _powerCtrl,
                decoration: const InputDecoration(labelText: 'Power (kW)'),
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                validator: (v) =>
                    double.tryParse(v ?? '') == null ? 'Invalid' : null,
              ),
              const SizedBox(height: 20),
              const Text('Pricing', style: TextStyle(fontWeight: FontWeight.bold)),
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                title: const Text('Offer for free'),
                value: _gratuit,
                onChanged: (v) => setState(() => _gratuit = v),
              ),
              if (!_gratuit)
                TextFormField(
                  controller: _priceCtrl,
                  decoration: const InputDecoration(labelText: 'Price per kWh (€)'),
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                ),
              const SizedBox(height: 20),
              const Text('Availability', style: TextStyle(fontWeight: FontWeight.bold)),
              Wrap(
                spacing: 6,
                children: _days.keys
                    .map((day) => FilterChip(
                          label: Text(day.toUpperCase()),
                          selected: _days[day]!,
                          onSelected: (v) => setState(() => _days[day] = v),
                        ))
                    .toList(),
              ),
              const SizedBox(height: 8),
              Row(
                children: [
                  Expanded(
                    child: ListTile(
                      contentPadding: EdgeInsets.zero,
                      title: const Text('From'),
                      subtitle: Text(_fmt(_availFrom)),
                      onTap: () async {
                        final t = await showTimePicker(
                            context: context, initialTime: _availFrom);
                        if (t != null) setState(() => _availFrom = t);
                      },
                    ),
                  ),
                  Expanded(
                    child: ListTile(
                      contentPadding: EdgeInsets.zero,
                      title: const Text('To'),
                      subtitle: Text(_fmt(_availTo)),
                      onTap: () async {
                        final t = await showTimePicker(
                            context: context, initialTime: _availTo);
                        if (t != null) setState(() => _availTo = t);
                      },
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 12),
              TextFormField(
                controller: _notesCtrl,
                decoration: const InputDecoration(
                    labelText: 'Access notes (optional)',
                    hintText: 'e.g. ring doorbell, driveway on the left'),
                maxLines: 2,
              ),
              const SizedBox(height: 24),
              ElevatedButton(
                onPressed: _submitting ? null : _submit,
                child: _submitting
                    ? const SizedBox(
                        width: 20,
                        height: 20,
                        child: CircularProgressIndicator(strokeWidth: 2))
                    : const Text('Offer this station'),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
