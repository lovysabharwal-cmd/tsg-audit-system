import 'dart:math';

import 'package:geolocator/geolocator.dart';

class GpsFix {
  final double? latitude, longitude, accuracy;
  final DateTime recordedAt;
  final String? error;
  GpsFix(this.latitude, this.longitude, this.accuracy, this.recordedAt, [this.error]);
  bool get ok => latitude != null;
  Map<String, dynamic> toJson() => {'latitude': latitude, 'longitude': longitude, 'accuracy_m': accuracy,
        'recorded_at': recordedAt.toUtc().toIso8601String()};
}

/// One-off GPS fixes, taken only while an audit is active (start, evidence capture, submit).
/// The app never tracks the auditor in the background.
class LocationService {
  static Future<GpsFix> current() async {
    final now = DateTime.now();
    try {
      if (!await Geolocator.isLocationServiceEnabled()) return GpsFix(null, null, null, now, 'Location is turned off');
      var perm = await Geolocator.checkPermission();
      if (perm == LocationPermission.denied) perm = await Geolocator.requestPermission();
      if (perm == LocationPermission.denied || perm == LocationPermission.deniedForever) {
        return GpsFix(null, null, null, now, 'Location permission denied');
      }
      final p = await Geolocator.getCurrentPosition(
          locationSettings: const LocationSettings(accuracy: LocationAccuracy.high, timeLimit: Duration(seconds: 20)));
      return GpsFix(p.latitude, p.longitude, p.accuracy, now);
    } catch (e) {
      try {
        final last = await Geolocator.getLastKnownPosition();
        if (last != null) return GpsFix(last.latitude, last.longitude, last.accuracy, now);
      } catch (_) {}
      return GpsFix(null, null, null, now, 'Could not get a GPS fix');
    }
  }

  static double distanceM(double lat1, double lon1, double lat2, double lon2) {
    const r = 6371000.0;
    final p1 = lat1 * pi / 180, p2 = lat2 * pi / 180;
    final dp = (lat2 - lat1) * pi / 180, dl = (lon2 - lon1) * pi / 180;
    final a = sin(dp / 2) * sin(dp / 2) + cos(p1) * cos(p2) * sin(dl / 2) * sin(dl / 2);
    return 2 * r * asin(sqrt(a));
  }
}
