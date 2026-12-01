class AppUser {
  final int id;
  final String email;
  final String fullName;
  final String carMake;
  final String carModel;
  final int carYear;
  final double batteryCapacityKWh;
  final String? priorityCategory; // null, 'senior_accessibility', 'healthcare_worker', 'emergency_vehicle'
  // Optional personal details (stored only with consent, never used for prices, priority or suggestions)
  final String? gender; // 'female', 'male', 'non_binary' or null
  final String? ageBand; // coarse band such as '25-34'; the exact date of birth is never sent back

  AppUser({
    required this.id,
    required this.email,
    required this.fullName,
    required this.carMake,
    required this.carModel,
    required this.carYear,
    required this.batteryCapacityKWh,
    this.priorityCategory,
    this.gender,
    this.ageBand,
  });

  factory AppUser.fromJson(Map<String, dynamic> json) => AppUser(
        id: json['id'],
        email: json['email'],
        fullName: json['full_name'],
        carMake: json['car_make'],
        carModel: json['car_model'],
        carYear: json['car_year'],
        batteryCapacityKWh: (json['battery_capacity_kWh'] as num).toDouble(),
        priorityCategory: json['priority_category'],
        gender: json['gender'],
        ageBand: json['age_band'],
      );
}

/// Real, self-declared priority categories — matches the backend's
/// PRIORITY_CATEGORIES exactly. Shown as a picker at signup.
class PriorityCategory {
  static const seniorAccessibility = 'senior_accessibility';
  static const healthcareWorker = 'healthcare_worker';
  static const emergencyVehicle = 'emergency_vehicle';

  static const Map<String, String> labels = {
    seniorAccessibility: 'Senior driver or accessibility need',
    healthcareWorker: 'Healthcare worker on duty',
    emergencyVehicle: 'Emergency or healthcare service vehicle',
  };
}

/// Support for more than one vehicle per user — the primary one is
/// created automatically at signup, more can be added afterward.
class Vehicle {
  final int id;
  final String make;
  final String model;
  final int year;
  final double batteryCapacityKWh;
  final bool isPrimary;

  Vehicle({
    required this.id,
    required this.make,
    required this.model,
    required this.year,
    required this.batteryCapacityKWh,
    required this.isPrimary,
  });

  String get displayName => '$make $model ($year)';

  factory Vehicle.fromJson(Map<String, dynamic> json) => Vehicle(
        id: json['id'],
        make: json['make'],
        model: json['model'],
        year: json['year'],
        batteryCapacityKWh: (json['battery_capacity_kWh'] as num).toDouble(),
        isPrimary: json['is_primary'] ?? false,
      );
}

class MapConnector {
  final int id;
  final String chargerType; // type_2 | combo_ccs | chademo | ef
  final double puissanceNominale; // kW
  final String? currentOccupation;
  final DateTime? reservedUntil;

  MapConnector({
    required this.id,
    required this.chargerType,
    required this.puissanceNominale,
    this.currentOccupation,
    this.reservedUntil,
  });

  factory MapConnector.fromJson(Map<String, dynamic> json) => MapConnector(
        id: json['id'],
        chargerType: json['charger_type'],
        puissanceNominale: (json['puissance_nominale'] as num).toDouble(),
        currentOccupation: json['current_occupation'],
        reservedUntil: json['reserved_until'] == null
            ? null
            : DateTime.parse(json['reserved_until']),
      );

  String get displayName {
    switch (chargerType) {
      case 'type_2':
        return 'Type 2';
      case 'combo_ccs':
        return 'CCS Combo';
      case 'chademo':
        return 'CHAdeMO';
      case 'ef':
        return 'Domestic socket';
      default:
        return chargerType;
    }
  }
}

class MapStation {
  final int id;
  final String nomStation;
  final String stationType; // public_irve | home_charger
  final int? ownerId;
  final String? region;
  final String? demandDomain;
  final double latitude;
  final double longitude;
  final bool gratuit;
  final double? pricePerKwh;
  final String? conditionAcces;
  final List<MapConnector> connectors;
  // per-station demand forecast (attention LSTM, Paris model stations); null for other stations
  final double? demandWeight; // forecast share of plugs charging, 0..1
  final String? demandLevel;  // low | mid | high

  MapStation({
    required this.id,
    required this.nomStation,
    required this.stationType,
    this.ownerId,
    this.region,
    this.demandDomain,
    required this.latitude,
    required this.longitude,
    required this.gratuit,
    required this.pricePerKwh,
    required this.conditionAcces,
    required this.connectors,
    this.demandWeight,
    this.demandLevel,
  });

  bool get isHomeCharger => stationType == 'home_charger';

  factory MapStation.fromJson(Map<String, dynamic> json) => MapStation(
        id: json['id'],
        nomStation: json['nom_station'],
        stationType: json['station_type'],
        ownerId: json['owner_id'],
        region: json['region'],
        demandDomain: json['demand_domain'],
        latitude: (json['latitude'] as num).toDouble(),
        longitude: (json['longitude'] as num).toDouble(),
        gratuit: json['gratuit'] ?? false,
        pricePerKwh: json['price_per_kwh'] == null
            ? null
            : (json['price_per_kwh'] as num).toDouble(),
        conditionAcces: json['condition_acces'],
        connectors: (json['connectors'] as List)
            .map((c) => MapConnector.fromJson(c))
            .toList(),
        demandWeight: (json['demand_weight'] as num?)?.toDouble(),
        demandLevel: json['demand_level'],
      );
}

class HomeCharger {
  final int id;
  final String nomStation;
  final String? approvalStatus; // pending | verified | rejected
  final String adresse;
  final double latitude;
  final double longitude;
  final bool gratuit;
  final double? pricePerKwh;
  final String? availabilitySchedule;
  final String? accessNotes;
  final List<MapConnector> connectors;

  HomeCharger({
    required this.id,
    required this.nomStation,
    required this.approvalStatus,
    required this.adresse,
    required this.latitude,
    required this.longitude,
    required this.gratuit,
    required this.pricePerKwh,
    required this.availabilitySchedule,
    required this.accessNotes,
    required this.connectors,
  });

  factory HomeCharger.fromJson(Map<String, dynamic> json) => HomeCharger(
        id: json['id'],
        nomStation: json['nom_station'],
        approvalStatus: json['approval_status'],
        adresse: json['adresse'],
        latitude: (json['latitude'] as num).toDouble(),
        longitude: (json['longitude'] as num).toDouble(),
        gratuit: json['gratuit'] ?? false,
        pricePerKwh: json['price_per_kwh'] == null
            ? null
            : (json['price_per_kwh'] as num).toDouble(),
        availabilitySchedule: json['availability_schedule'],
        accessNotes: json['access_notes'],
        connectors: (json['connectors'] as List)
            .map((c) => MapConnector.fromJson(c))
            .toList(),
      );
}

class Reservation {
  final int id;
  final int stationId;
  final String stationName;
  final int connectorId;
  final DateTime startTime;
  final DateTime endTime;
  final String status;
  final double batteryPctAtReservation;
  final double targetPct;
  final double energyNeededKWh;
  final bool? isPeakHour;
  final double? pricePerKwhUsed;
  final double? totalCost;
  final String? vehicleMake;
  final String? vehicleModel;
  final double? estimatedDurationMinutes;

  Reservation({
    required this.id,
    required this.stationId,
    required this.stationName,
    required this.connectorId,
    required this.startTime,
    required this.endTime,
    required this.status,
    required this.batteryPctAtReservation,
    required this.targetPct,
    required this.energyNeededKWh,
    this.isPeakHour,
    this.pricePerKwhUsed,
    this.totalCost,
    this.vehicleMake,
    this.vehicleModel,
    this.estimatedDurationMinutes,
  });

  factory Reservation.fromJson(Map<String, dynamic> json) => Reservation(
        id: json['id'],
        stationId: json['station_id'],
        stationName: json['station_name'],
        connectorId: json['connector_id'],
        startTime: DateTime.parse(json['start_time']),
        endTime: DateTime.parse(json['end_time']),
        status: json['status'],
        batteryPctAtReservation: (json['battery_pct_at_reservation'] as num).toDouble(),
        targetPct: (json['target_pct'] as num).toDouble(),
        energyNeededKWh: (json['energy_needed_kWh'] as num).toDouble(),
        isPeakHour: json['is_peak_hour'],
        pricePerKwhUsed: json['price_per_kwh_used'] == null
            ? null
            : (json['price_per_kwh_used'] as num).toDouble(),
        totalCost: json['total_cost'] == null
            ? null
            : (json['total_cost'] as num).toDouble(),
        vehicleMake: json['vehicle_make'],
        vehicleModel: json['vehicle_model'],
        estimatedDurationMinutes: json['estimated_duration_minutes'] == null
            ? null
            : (json['estimated_duration_minutes'] as num).toDouble(),
      );
}

class DemandPrediction {
  final String region;
  final String domain;
  final String asOf;
  final String predictedNextHour;
  final double predictedDemandNorm;

  DemandPrediction({
    required this.region,
    required this.domain,
    required this.asOf,
    required this.predictedNextHour,
    required this.predictedDemandNorm,
  });

  factory DemandPrediction.fromJson(Map<String, dynamic> json) =>
      DemandPrediction(
        region: json['region'],
        domain: json['domain'],
        asOf: json['as_of'],
        predictedNextHour: json['predicted_next_hour'],
        predictedDemandNorm: (json['predicted_demand_norm'] as num).toDouble(),
      );

  /// 0-1 -> a simple low/medium/high label for the UI
  String get demandLabel {
    if (predictedDemandNorm < 0.34) return 'Low demand';
    if (predictedDemandNorm < 0.67) return 'Medium demand';
    return 'High demand — consider another slot';
  }
}

/// A ranked suggestion from /stations/suggest — combines real distance
/// and real price, weighted more toward distance for priority drivers
/// (self-declared or low battery).
class StationSuggestion {
  final int stationId;
  final String stationName;
  final String stationType;
  final int connectorId;
  final double distanceKm;
  final double pricePerKwh;
  final bool isPeakHour;
  final double score;
  final bool isAvailableNow;
  final double waitMinutes;
  final DateTime? availableAt;
  final double? demandWeight;
  final String? demandLevel; // low | mid | high

  StationSuggestion({
    required this.stationId,
    required this.stationName,
    required this.stationType,
    required this.connectorId,
    required this.distanceKm,
    required this.pricePerKwh,
    required this.isPeakHour,
    required this.score,
    this.isAvailableNow = true,
    this.waitMinutes = 0,
    this.availableAt,
    this.demandWeight,
    this.demandLevel,
  });

  factory StationSuggestion.fromJson(Map<String, dynamic> json) => StationSuggestion(
        stationId: json['station_id'],
        stationName: json['station_name'],
        stationType: json['station_type'],
        connectorId: json['connector_id'],
        distanceKm: (json['distance_km'] as num).toDouble(),
        pricePerKwh: (json['price_per_kwh'] as num).toDouble(),
        isPeakHour: json['is_peak_hour'] ?? false,
        score: (json['score'] as num).toDouble(),
        isAvailableNow: json['is_available_now'] ?? true,
        waitMinutes: (json['wait_minutes'] as num?)?.toDouble() ?? 0,
        availableAt: json['available_at'] == null ? null : DateTime.parse(json['available_at']),
        demandWeight: (json['demand_weight'] as num?)?.toDouble(),
        demandLevel: json['demand_level'],
      );
}

class SuggestionResult {
  final String weightingMode; // "reliability" | "price" | "balanced"
  final String reason;
  final List<StationSuggestion> suggestions;

  SuggestionResult({required this.weightingMode, required this.reason, required this.suggestions});

  bool get isReliabilityMode => weightingMode == 'reliability';
  bool get isPriceMode => weightingMode == 'price';

  factory SuggestionResult.fromJson(Map<String, dynamic> json) => SuggestionResult(
        weightingMode: json['weighting_mode'] ?? 'balanced',
        reason: json['reason'] ?? '',
        suggestions: (json['suggestions'] as List)
            .map((s) => StationSuggestion.fromJson(s))
            .toList(),
      );
}
