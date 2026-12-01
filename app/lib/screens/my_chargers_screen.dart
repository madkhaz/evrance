import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../models/models.dart';
import '../services/api_service.dart';
import '../services/app_state.dart';
import '../theme/app_theme.dart';

class MyChargersScreen extends StatefulWidget {
  const MyChargersScreen({super.key});

  @override
  State<MyChargersScreen> createState() => _MyChargersScreenState();
}

class _MyChargersScreenState extends State<MyChargersScreen> {
  List<HomeCharger> _chargers = [];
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
      final chargers = await ApiService.instance.getMyChargers(user.id);
      setState(() {
        _chargers = chargers;
        _loading = false;
      });
    } catch (e) {
      setState(() {
        _error = '$e';
        _loading = false;
      });
    }
  }

  Color _statusColor(String? status) {
    switch (status) {
      case 'verified':
        return AppColors.volt;
      case 'rejected':
        return AppColors.coral;
      default:
        return AppColors.amber;
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('My listed chargers')),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
              ? Center(child: Text(_error!))
              : _chargers.isEmpty
                  ? const Center(child: Text("You haven't listed any chargers yet."))
                  : RefreshIndicator(
                      onRefresh: _load,
                      child: ListView.builder(
                        itemCount: _chargers.length,
                        itemBuilder: (_, i) {
                          final c = _chargers[i];
                          return ListTile(
                            leading: Icon(Icons.house, color: _statusColor(c.approvalStatus)),
                            title: Text(c.nomStation),
                            subtitle: Text(c.adresse),
                            trailing: Chip(
                              label: Text(c.approvalStatus ?? 'unknown'),
                              backgroundColor:
                                  _statusColor(c.approvalStatus).withOpacity(0.15),
                            ),
                          );
                        },
                      ),
                    ),
    );
  }
}
