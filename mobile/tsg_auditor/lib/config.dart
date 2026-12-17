/// Build-time configuration. Pass with:
///   flutter build apk --dart-define=API_BASE_URL=https://api.tsg-audit.example.com
class AppConfig {
  static const apiBaseUrl = String.fromEnvironment('API_BASE_URL', defaultValue: 'http://10.0.2.2:8000');
  static const appVersion = '1.1.1';
  static const buildDate = String.fromEnvironment('BUILD_DATE', defaultValue: 'dev');
  /// Photos are re-encoded at this max dimension before upload to save data (originals are kept on device until synced).
  static const maxPhotoDimension = 2048;
  static const photoQuality = 82;
}
