import 'dart:convert';
import 'dart:io';

import 'package:crypto/crypto.dart';
import 'package:device_info_plus/device_info_plus.dart';
import 'package:flutter/foundation.dart';
import 'package:path/path.dart' as p;
import 'package:path_provider/path_provider.dart';
import 'package:uuid/uuid.dart';

import '../config.dart';
import '../data/api_client.dart';
import '../data/local_db.dart';
import '../data/models.dart';
import '../services/location_service.dart';
import '../services/sync_service.dart';

/// Session + repository for the app. Screens read audits from the local DB and refresh from the server
/// when online; all writes go to the local DB first and are pushed by [SyncService].
class AppState extends ChangeNotifier {
  final api = ApiClient.instance;
  final db = LocalDb.instance;
  final sync = SyncService.instance;
  Map<String, dynamic>? user;
  Map<String, dynamic>? dashboard;
  List<Map<String, dynamic>> audits = [];
  bool loading = false;
  String? error;
  static const _uuid = Uuid();
  Map<String, dynamic>? _device;

  bool get loggedIn => user != null;

  Future<void> boot() async {
    await api.loadTokens();
    api.onSessionExpired = () {
      user = null;
      notifyListeners();
    };
    if (api.hasSession) {
      final cached = await _readCachedUser();
      user = cached;
      notifyListeners();
      try {
        user = Map<String, dynamic>.from(await api.get('/auth/me'));
        await _cacheUser(user!);
      } on ApiException catch (e) {
        if (!e.isNetwork && e.status == 401) user = null;
      }
      if (user != null) {
        sync.start();
        refresh();
      }
    }
    notifyListeners();
  }

  Future<Map<String, dynamic>> deviceInfo() async {
    if (_device != null) return _device!;
    try {
      if (Platform.isAndroid) {
        final a = await DeviceInfoPlugin().androidInfo;
        _device = {'model': '${a.manufacturer} ${a.model}', 'os': 'Android ${a.version.release}', 'sdk': a.version.sdkInt,
          'app_version': AppConfig.appVersion};
      }
    } catch (_) {}
    return _device ??= {'model': 'unknown', 'app_version': AppConfig.appVersion};
  }

  Future<void> login(String id, String pw) async {
    final u = await api.login(id, pw, await deviceInfo());
    if (u['role_code'] != 'auditor' && !(u['permissions'] as List).contains('audits.execute')) {
      await api.clearTokens();
      throw ApiException(403, 'This app is for field auditors. Please use the admin portal.');
    }
    // A different person on a shared phone must not see the previous auditor's data.
    final prev = await _readCachedUser();
    if (prev != null && prev['id'] != u['id']) await db.wipe();
    user = u;
    await _cacheUser(u);
    sync.start();
    notifyListeners();
    await refresh();
  }

  Future<void> logout() async {
    final pending = await db.auditsWithPendingWork();
    try {
      if (api.refreshToken != null) await api.post('/auth/logout', {'refresh_token': api.refreshToken});
    } catch (_) {}
    sync.stop();
    await api.clearTokens();
    if (pending.isEmpty) await db.wipe(); // keep unsynced work so it can be uploaded after logging back in
    user = null;
    notifyListeners();
  }

  Future<File> _userFile() async => File(p.join((await getApplicationSupportDirectory()).path, 'user.json'));
  Future<void> _cacheUser(Map<String, dynamic> u) async => (await _userFile()).writeAsString(jsonEncode(u));
  Future<Map<String, dynamic>?> _readCachedUser() async {
    try {
      final f = await _userFile();
      return await f.exists() ? Map<String, dynamic>.from(jsonDecode(await f.readAsString())) : null;
    } catch (_) {
      return null;
    }
  }

  /// Pull the latest list from the server (if online) and auto-download packages for open audits.
  Future<void> refresh() async {
    loading = true;
    error = null;
    notifyListeners();
    try {
      dashboard = Map<String, dynamic>.from(await api.get('/field/dashboard'));
      final list = (await api.get('/field/audits') as List).cast<Map>();
      for (final c in list) {
        await db.upsertCard(Map<String, dynamic>.from(c));
      }
      for (final c in list) {
        final row = await db.auditRow(c['id']);
        final needs = ['assigned', 'in_progress', 'returned'].contains(c['status']);
        if (needs && (row?['package'] == null || c['status'] == 'returned')) {
          await downloadPackage(c['id'], notify: false);
        }
      }
    } on ApiException catch (e) {
      error = e.isNetwork ? 'Offline: showing audits saved on this phone' : e.message;
    } finally {
      audits = await db.cards();
      audits.sort((a, b) => (a['due_at'] as String).compareTo(b['due_at'] as String));
      loading = false;
      notifyListeners();
    }
  }

  Future<void> downloadPackage(String id, {bool notify = true}) async {
    final pkg = Map<String, dynamic>.from(await api.get('/field/audits/$id/package'));
    await db.savePackage(id, pkg);
    if (notify) {
      audits = await db.cards();
      notifyListeners();
    }
  }

  // ------------------------------------------------------------- audit actions
  Future<GpsFix> startAudit(String auditId, {String? exceptionReason}) async {
    final fix = await LocationService.current();
    final now = DateTime.now().toUtc().toIso8601String();
    await db.enqueue(auditId, 'start', {'gps': fix.toJson(), 'started_at': now, 'device': await deviceInfo(),
      if (exceptionReason != null) 'exception_reason': exceptionReason});
    await db.setStatus(auditId, 'in_progress', startedAt: now);
    audits = await db.cards();
    notifyListeners();
    sync.syncAll();
    return fix;
  }

  Future<void> saveAnswer(String auditId, Answer a) async {
    a.answeredAt = DateTime.now().toUtc();
    await db.saveAnswer(auditId, a);
    _debouncedSync();
  }

  Future<void> saveNote(String auditId, String sectionId, String text) async {
    await db.saveNote(auditId, sectionId, text);
    _debouncedSync();
  }

  DateTime? _lastKick;
  void _debouncedSync() {
    final now = DateTime.now();
    if (_lastKick == null || now.difference(_lastKick!) > const Duration(seconds: 20)) {
      _lastKick = now;
      Future.delayed(const Duration(seconds: 3), sync.syncAll);
    }
  }

  /// Copies a captured photo/recording into app storage, hashes it, tags GPS and queues it for upload.
  Future<void> addEvidence({required String auditId, required String? questionId, required String? sectionId,
      required String kind, required File source, required String mime, required String sourceKind,
      String? remarks, double? durationSec, String? language, GpsFix? fix}) async {
    final id = _uuid.v4();
    final dir = Directory(p.join((await getApplicationDocumentsDirectory()).path, 'evidence', auditId));
    await dir.create(recursive: true);
    final ext = p.extension(source.path).isEmpty ? (kind == 'photo' ? '.jpg' : '.m4a') : p.extension(source.path);
    final dest = await source.copy(p.join(dir.path, '$id$ext'));
    final bytes = await dest.readAsBytes();
    fix ??= await LocationService.current();
    await db.addMedia({'client_uuid': id, 'audit_id': auditId, 'question_id': questionId, 'section_id': sectionId,
      'kind': kind, 'path': dest.path, 'mime': mime, 'captured_at': DateTime.now().toUtc().toIso8601String(),
      'lat': fix.latitude, 'lng': fix.longitude, 'accuracy': fix.accuracy, 'source': sourceKind, 'remarks': remarks,
      'duration': durationSec, 'language': language, 'sha256': sha256.convert(bytes).toString()});
    _debouncedSync();
  }

  Future<void> discardEvidence(LocalMedia m) async {
    await db.updateMedia(m.clientUuid, {'deleted': 1});
    if (!m.uploaded && m.path.isNotEmpty) {
      try {
        await File(m.path).delete();
      } catch (_) {}
    }
    _debouncedSync();
  }

  Future<void> submit(String auditId) async {
    final fix = await LocationService.current();
    await db.enqueue(auditId, 'submit', {'client_uuid': _uuid.v4(), 'gps': fix.toJson(),
      'submitted_at': DateTime.now().toUtc().toIso8601String(), 'device': await deviceInfo()});
    await db.setStatus(auditId, 'submitted', submitPending: true);
    audits = await db.cards();
    notifyListeners();
    await sync.syncAll();
    audits = await db.cards();
    notifyListeners();
  }
}
