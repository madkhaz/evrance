import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../models/models.dart';
import '../services/api_service.dart';
import '../services/app_state.dart';
import '../theme/app_theme.dart';
import '../widgets/status_pill.dart';

class MyVehiclesScreen extends StatefulWidget {
  const MyVehiclesScreen({super.key});

  @override
  State<MyVehiclesScreen> createState() => _MyVehiclesScreenState();
}

class _MyVehiclesScreenState extends State<MyVehiclesScreen> {
  List<Vehicle> _vehicles = [];
  bool _loading = true;
  String? _error;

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
      final vehicles = await ApiService.instance.getMyVehicles(user.id);
      setState(() {
        _vehicles = vehicles;
        _loading = false;
      });
    } catch (e) {
      setState(() {
        _error = '$e';
        _loading = false;
      });
    }
  }

  Future<void> _delete(Vehicle v) async {
    final user = Provider.of<AppState>(context, listen: false).currentUser;
    if (user == null) return;
    try {
      await ApiService.instance.deleteVehicle(vehicleId: v.id, ownerId: user.id);
      _load();
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text('Could not remove: $e')));
      }
    }
  }

  Future<void> _openAddVehicle() async {
    final added = await Navigator.of(context)
        .push<bool>(MaterialPageRoute(builder: (_) => const _AddVehicleScreen()));
    if (added == true) _load();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.surface,
      appBar: AppBar(
        title: const Text('My vehicles'),
        actions: [
          IconButton(
            icon: const Icon(Icons.add_rounded),
            onPressed: _openAddVehicle,
            tooltip: 'Add a vehicle',
          ),
        ],
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator(color: AppColors.volt))
          : _error != null
              ? Center(child: Text(_error!))
              : RefreshIndicator(
                  onRefresh: _load,
                  child: ListView.separated(
                    padding: const EdgeInsets.all(AppSpacing.md),
                    itemCount: _vehicles.length,
                    separatorBuilder: (_, __) => const SizedBox(height: AppSpacing.sm),
                    itemBuilder: (_, i) {
                      final v = _vehicles[i];
                      return Container(
                        padding: const EdgeInsets.all(AppSpacing.md),
                        decoration: BoxDecoration(
                          color: AppColors.surfaceCard,
                          borderRadius: BorderRadius.circular(AppRadius.md),
                          border: Border.all(color: AppColors.divider),
                        ),
                        child: Row(
                          children: [
                            Container(
                              width: 42, height: 42,
                              decoration: BoxDecoration(
                                color: AppColors.ink.withOpacity(0.08),
                                borderRadius: BorderRadius.circular(AppRadius.sm),
                              ),
                              child: const Icon(Icons.directions_car_rounded, color: AppColors.ink),
                            ),
                            const SizedBox(width: AppSpacing.sm),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(v.displayName,
                                      style: const TextStyle(fontWeight: FontWeight.w700)),
                                  Text('${v.batteryCapacityKWh.toStringAsFixed(0)} kWh battery',
                                      style: const TextStyle(color: AppColors.textMuted, fontSize: 12.5)),
                                ],
                              ),
                            ),
                            if (v.isPrimary)
                              const StatusPill(label: 'Primary', icon: Icons.star_rounded, tone: StatusTone.volt)
                            else
                              IconButton(
                                icon: const Icon(Icons.delete_outline_rounded, color: AppColors.coral),
                                onPressed: () => _delete(v),
                              ),
                          ],
                        ),
                      );
                    },
                  ),
                ),
    );
  }
}

/// Add-a-vehicle form, reusing the same cascading make/model/year
/// pattern as signup.
class _AddVehicleScreen extends StatefulWidget {
  const _AddVehicleScreen();

  @override
  State<_AddVehicleScreen> createState() => _AddVehicleScreenState();
}

class _AddVehicleScreenState extends State<_AddVehicleScreen> {
  List<String> _makes = [];
  List<String> _models = [];
  List<int> _years = [];
  String? _selectedMake;
  String? _selectedModel;
  int? _selectedYear;
  bool _loadingMakes = true;
  bool _loadingModels = false;
  bool _loadingYears = false;
  bool _submitting = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _loadMakes();
  }

  Future<void> _loadMakes() async {
    try {
      final makes = await ApiService.instance.getMakes();
      setState(() {
        _makes = makes;
        _loadingMakes = false;
      });
    } catch (e) {
      setState(() {
        _error = 'Could not reach the backend: $e';
        _loadingMakes = false;
      });
    }
  }

  Future<void> _onMakeSelected(String make) async {
    setState(() {
      _selectedMake = make;
      _selectedModel = null;
      _selectedYear = null;
      _models = [];
      _years = [];
      _loadingModels = true;
    });
    final models = await ApiService.instance.getModels(make);
    setState(() {
      _models = models;
      _loadingModels = false;
    });
  }

  Future<void> _onModelSelected(String model) async {
    setState(() {
      _selectedModel = model;
      _selectedYear = null;
      _years = [];
      _loadingYears = true;
    });
    final years = await ApiService.instance.getYears(_selectedMake!, model);
    setState(() {
      _years = years;
      _loadingYears = false;
    });
  }

  Future<void> _submit() async {
    if (_selectedMake == null || _selectedModel == null || _selectedYear == null) {
      setState(() => _error = 'Please select make, model, and year.');
      return;
    }
    final user = Provider.of<AppState>(context, listen: false).currentUser;
    if (user == null) return;

    setState(() {
      _submitting = true;
      _error = null;
    });
    try {
      await ApiService.instance.addVehicle(
        ownerId: user.id,
        make: _selectedMake!,
        model: _selectedModel!,
        year: _selectedYear!,
      );
      if (mounted) Navigator.of(context).pop(true);
    } catch (e) {
      setState(() => _error = 'Could not add vehicle: $e');
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.surface,
      appBar: AppBar(title: const Text('Add a vehicle')),
      body: _loadingMakes
          ? const Center(child: CircularProgressIndicator(color: AppColors.volt))
          : Padding(
              padding: const EdgeInsets.all(AppSpacing.md),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  if (_error != null)
                    Container(
                      margin: const EdgeInsets.only(bottom: AppSpacing.md),
                      padding: const EdgeInsets.all(AppSpacing.sm),
                      decoration: BoxDecoration(
                        color: AppColors.coral.withOpacity(0.1),
                        borderRadius: BorderRadius.circular(AppRadius.sm),
                      ),
                      child: Text(_error!, style: const TextStyle(color: AppColors.coral, fontSize: 13)),
                    ),
                  DropdownButtonFormField<String>(
                    initialValue: _selectedMake,
                    decoration: const InputDecoration(labelText: 'Make'),
                    items: _makes.map((m) => DropdownMenuItem(value: m, child: Text(m))).toList(),
                    onChanged: (v) => v == null ? null : _onMakeSelected(v),
                  ),
                  const SizedBox(height: AppSpacing.sm),
                  DropdownButtonFormField<String>(
                    initialValue: _selectedModel,
                    decoration: InputDecoration(
                      labelText: 'Model',
                      suffixIcon: _loadingModels
                          ? const Padding(
                              padding: EdgeInsets.all(12),
                              child: SizedBox(
                                  width: 16, height: 16,
                                  child: CircularProgressIndicator(strokeWidth: 2, color: AppColors.volt)))
                          : null,
                    ),
                    items: _models.map((m) => DropdownMenuItem(value: m, child: Text(m))).toList(),
                    onChanged: _selectedMake == null ? null : (v) => v == null ? null : _onModelSelected(v),
                  ),
                  const SizedBox(height: AppSpacing.sm),
                  DropdownButtonFormField<int>(
                    initialValue: _selectedYear,
                    decoration: InputDecoration(
                      labelText: 'Year',
                      suffixIcon: _loadingYears
                          ? const Padding(
                              padding: EdgeInsets.all(12),
                              child: SizedBox(
                                  width: 16, height: 16,
                                  child: CircularProgressIndicator(strokeWidth: 2, color: AppColors.volt)))
                          : null,
                    ),
                    items: _years.map((y) => DropdownMenuItem(value: y, child: Text('$y'))).toList(),
                    onChanged: _selectedModel == null ? null : (v) => setState(() => _selectedYear = v),
                  ),
                  const SizedBox(height: AppSpacing.lg),
                  ElevatedButton(
                    onPressed: _submitting ? null : _submit,
                    child: _submitting
                        ? const SizedBox(
                            width: 20, height: 20,
                            child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                        : const Text('Add vehicle'),
                  ),
                ],
              ),
            ),
    );
  }
}
