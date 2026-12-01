import 'dart:convert';
import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;
import '../models/models.dart';

/// Central place that talks to the FYP595 FastAPI backend.
///
/// IMPORTANT: change [baseUrl] to match where your backend is running:
///   - Android emulator talking to a backend on your own machine: 10.0.2.2
///   - iOS simulator talking to a backend on your own machine: localhost
///   - Physical phone: your machine's LAN IP (e.g. 192.168.1.23), and the
///     backend must be started with --host 0.0.0.0 so it accepts non-local
///     connections
class ApiService {
  ApiService._();
  static final ApiService instance = ApiService._();

  // Chosen automatically: the Android emulator reaches your PC at 10.0.2.2;
  // Chrome, Windows desktop and the iOS simulator use localhost.
  // On a real phone, set your PC's IP here instead (e.g. 'http://192.168.1.23:8000').
  String baseUrl = _defaultBaseUrl();

  static String _defaultBaseUrl() {
    if (kIsWeb) return 'http://localhost:8000';
    if (defaultTargetPlatform == TargetPlatform.android) return 'http://10.0.2.2:8000';
    return 'http://localhost:8000';
  }

  Uri _u(String path, [Map<String, dynamic>? query]) {
    final q = query?.map((k, v) => MapEntry(k, v.toString()));
    return Uri.parse('$baseUrl$path').replace(queryParameters: q);
  }

  // ---------- Auth / car profile ----------

  Future<List<String>> getMakes() async {
    final r = await http.get(_u('/auth/car-options/makes'));
    _checkOk(r);
    return (jsonDecode(r.body) as List).cast<String>();
  }

  Future<List<String>> getModels(String make) async {
    final r = await http.get(_u('/auth/car-options/models', {'make': make}));
    _checkOk(r);
    return (jsonDecode(r.body) as List).cast<String>();
  }

  Future<List<int>> getYears(String make, String model) async {
    final r = await http
        .get(_u('/auth/car-options/years', {'make': make, 'model': model}));
    _checkOk(r);
    return (jsonDecode(r.body) as List).map((e) => e as int).toList();
  }

  Future<AppUser> signup({
    required String email,
    required String password,
    required String fullName,
    String? phone,
    required String carMake,
    required String carModel,
    required int carYear,
    String? priorityCategory,
    DateTime? dateOfBirth,
    String? gender,
    bool personalDataConsent = false,
  }) async {
    final r = await http.post(
      _u('/auth/signup'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({
        'email': email,
        // NOTE: in production hash this client- or gateway-side before
        // sending; kept plain here to match the current backend contract.
        'hashed_password': password,
        'full_name': fullName,
        'phone': phone,
        'car_make': carMake,
        'car_model': carModel,
        'car_year': carYear,
        'priority_category': priorityCategory,
        // yyyy-MM-dd; optional and only sent together with the user's consent
        'date_of_birth': dateOfBirth?.toIso8601String().substring(0, 10),
        'gender': gender,
        'personal_data_consent': personalDataConsent,
      }),
    );
    _checkOk(r);
    return AppUser.fromJson(jsonDecode(r.body));
  }

  Future<AppUser> login({required String email, required String password}) async {
    final r = await http.post(
      _u('/auth/login'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({'email': email, 'hashed_password': password}),
    );
    _checkOk(r);
    return AppUser.fromJson(jsonDecode(r.body));
  }

  // ---------- Map ----------

  Future<List<MapStation>> getMapStations({
    double? lat,
    double? lon,
    double radiusKm = 10,
    bool includeHomeChargers = true,
  }) async {
    final query = <String, dynamic>{
      'radius_km': radiusKm,
      'include_home_chargers': includeHomeChargers,
    };
    if (lat != null) query['lat'] = lat;
    if (lon != null) query['lon'] = lon;

    final r = await http.get(_u('/stations/map', query));
    _checkOk(r);
    return (jsonDecode(r.body) as List)
        .map((s) => MapStation.fromJson(s))
        .toList();
  }

  // ---------- Home charger listing (P2P) ----------

  Future<HomeCharger> listHomeCharger({
    required int ownerId,
    required String nomStation,
    required String adresse,
    required double latitude,
    required double longitude,
    required bool gratuit,
    double? pricePerKwh,
    required Map<String, List<String>> availabilitySchedule,
    String? accessNotes,
    required String chargerType,
    required double puissanceNominale,
  }) async {
    final r = await http.post(
      _u('/home-chargers', {'owner_id': ownerId}),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({
        'nom_station': nomStation,
        'adresse': adresse,
        'latitude': latitude,
        'longitude': longitude,
        'gratuit': gratuit,
        'price_per_kwh': pricePerKwh,
        'availability_schedule': availabilitySchedule,
        'access_notes': accessNotes,
        'connectors': [
          {'charger_type': chargerType, 'puissance_nominale': puissanceNominale}
        ],
      }),
    );
    _checkOk(r);
    return HomeCharger.fromJson(jsonDecode(r.body));
  }

  Future<List<HomeCharger>> getMyChargers(int ownerId) async {
    final r = await http.get(_u('/home-chargers/mine', {'owner_id': ownerId}));
    _checkOk(r);
    return (jsonDecode(r.body) as List)
        .map((c) => HomeCharger.fromJson(c))
        .toList();
  }

  // ---------- AI ----------

  Future<DemandPrediction> predictDemand(String region, String domain) async {
    final r =
        await http.get(_u('/ai/predict-demand', {'region': region, 'domain': domain}));
    _checkOk(r);
    return DemandPrediction.fromJson(jsonDecode(r.body));
  }

  // ---------- Reservations ----------

  Future<Reservation> createReservation({
    required int userId,
    required int stationId,
    required int connectorId,
    required DateTime startTime,
    required double batteryPctAtReservation,
    double targetPct = 80.0,
    int? vehicleId,
  }) async {
    final r = await http.post(
      _u('/reservations', {'user_id': userId}),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({
        'station_id': stationId,
        'connector_id': connectorId,
        'start_time': startTime.toIso8601String(),
        // end_time intentionally omitted — the backend computes the
        // REAL duration from battery size, energy needed, and the
        // real charging power taper above 80% SoC (see
        // app/services/charging_time.py). It's not a fixed slot.
        'battery_pct_at_reservation': batteryPctAtReservation,
        'target_pct': targetPct,
        if (vehicleId != null) 'vehicle_id': vehicleId,
      }),
    );
    _checkOk(r);
    return Reservation.fromJson(jsonDecode(r.body));
  }

  // ---------- Vehicles (support for more than one car) ----------

  /// Removes the optional date of birth and gender and withdraws the consent for them.
  Future<AppUser> deletePersonalData(int userId) async {
    final r = await http.delete(_u('/auth/users/$userId/personal-data'));
    _checkOk(r);
    return AppUser.fromJson(jsonDecode(r.body));
  }

  // ---------- Best station suggestion ----------

  Future<SuggestionResult> getSuggestedStations({
    required double lat,
    required double lon,
    int? userId,
    double? currentBatteryPct,
    int limit = 5,
  }) async {
    final params = {
      'lat': lat.toString(),
      'lon': lon.toString(),
      'limit': limit.toString(),
      if (userId != null) 'user_id': userId.toString(),
      if (currentBatteryPct != null) 'current_battery_pct': currentBatteryPct.toString(),
    };
    final r = await http.get(_u('/stations/suggest', params));
    _checkOk(r);
    return SuggestionResult.fromJson(jsonDecode(r.body));
  }

  Future<List<Vehicle>> getMyVehicles(int ownerId) async {
    final r = await http.get(_u('/vehicles/mine', {'owner_id': ownerId}));
    _checkOk(r);
    return (jsonDecode(r.body) as List).map((v) => Vehicle.fromJson(v)).toList();
  }

  Future<Vehicle> addVehicle({
    required int ownerId,
    required String make,
    required String model,
    required int year,
  }) async {
    final r = await http.post(
      _u('/vehicles', {'owner_id': ownerId}),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({'make': make, 'model': model, 'year': year}),
    );
    _checkOk(r);
    return Vehicle.fromJson(jsonDecode(r.body));
  }

  Future<void> deleteVehicle({required int vehicleId, required int ownerId}) async {
    final r = await http.delete(_u('/vehicles/$vehicleId', {'owner_id': ownerId}));
    _checkOk(r);
  }

  Future<List<Reservation>> getMyReservations(int userId) async {
    final r = await http.get(_u('/reservations/mine', {'user_id': userId}));
    _checkOk(r);
    return (jsonDecode(r.body) as List).map((x) => Reservation.fromJson(x)).toList();
  }

  Future<Reservation> cancelReservation(int reservationId) async {
    final r = await http.post(_u('/reservations/$reservationId/cancel'));
    _checkOk(r);
    return Reservation.fromJson(jsonDecode(r.body));
  }

  // ---------- Simulation ----------

  /// Manually sets a connector's occupancy/state — stands in for a real
  /// OCPP status update from hardware, for demo/testing purposes.
  Future<Map<String, dynamic>> simulateConnector({
    required int connectorId,
    required String occupation, // libre | occupe | reserve | inconnu
    String state = 'en_service', // en_service | hors_service
  }) async {
    final r = await http.patch(
      _u('/connectors/$connectorId/simulate'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({'current_occupation': occupation, 'current_state': state}),
    );
    _checkOk(r);
    return jsonDecode(r.body);
  }

  void _checkOk(http.Response r) {
    if (r.statusCode >= 400) {
      throw ApiException(r.statusCode, r.body);
    }
  }
}

class ApiException implements Exception {
  final int statusCode;
  final String body;
  ApiException(this.statusCode, this.body);

  /// The server's own explanation (FastAPI puts it in `detail`), so screens show
  /// "This station is currently busy until 11:07" rather than raw JSON.
  String get message {
    try {
      final decoded = jsonDecode(body);
      final detail = decoded is Map ? decoded['detail'] : null;
      if (detail is String) return detail;
      if (detail is List && detail.isNotEmpty && detail.first is Map) {
        final msg = (detail.first as Map)['msg'];
        if (msg is String) return msg.replaceFirst('Value error, ', '');
      }
    } catch (_) {}
    return 'Request failed ($statusCode)';
  }

  @override
  String toString() => message;
}
