import 'dart:math';
import 'package:flutter/foundation.dart';
import '../models/models.dart';

/// The simulated "current location" is in central Paris — matching the
/// 71 Paris Belib stations of the per-station demand model
/// (scripts/import_paris_stations.py), so distances are realistic.
///
/// A small random jitter (up to ~5km) is applied each app launch, so
/// it's still "a different point each time" as originally asked for —
/// just constrained to a sensible radius now instead of picking among
/// 10 cities across all of France.
const double _parisLat = 48.8566;
const double _parisLon = 2.3522;
const double _jitterDegrees = 0.03; // roughly +/-3km: stays inside Paris

class AppState extends ChangeNotifier {
  AppUser? currentUser;

  late final String simulatedCityName;
  late final double simulatedLat;
  late final double simulatedLon;

  AppState() {
    final rng = Random();
    simulatedCityName = 'Paris';
    simulatedLat = _parisLat + (rng.nextDouble() * 2 - 1) * _jitterDegrees;
    simulatedLon = _parisLon + (rng.nextDouble() * 2 - 1) * _jitterDegrees;
  }

  void setUser(AppUser user) {
    currentUser = user;
    notifyListeners();
  }

  void logout() {
    currentUser = null;
    notifyListeners();
  }

  /// Haversine distance in km from the simulated current location to
  /// a given point.
  double distanceKmTo(double lat, double lon) {
    const r = 6371.0; // Earth radius in km
    final dLat = _deg2rad(lat - simulatedLat);
    final dLon = _deg2rad(lon - simulatedLon);
    final a = sin(dLat / 2) * sin(dLat / 2) +
        cos(_deg2rad(simulatedLat)) *
            cos(_deg2rad(lat)) *
            sin(dLon / 2) *
            sin(dLon / 2);
    final c = 2 * atan2(sqrt(a), sqrt(1 - a));
    return r * c;
  }

  double _deg2rad(double deg) => deg * (pi / 180);
}
