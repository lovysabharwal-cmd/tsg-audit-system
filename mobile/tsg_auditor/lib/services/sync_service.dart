import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:connectivity_plus/connectivity_plus.dart';
import 'package:flutter/foundation.dart';

import '../data/api_client.dart';
import '../data/local_db.dart';

enum SyncPhase { idle, syncing, offline, error }

/// Replays local work to the server in a safe order per audit:
///   start → answers & notes → evidence uploads → discarded evidence → submit.
/// Every call is idempotent on the server, so a retry after a dropped connection is harmless.
class SyncService extends ChangeNotifier {
  SyncService._();
  static final instance = SyncService._();

  final _api = ApiClient.instance;
  final _db = LocalDb.instance;
  SyncPhase phase = SyncPhase.idle;
  String? lastError;
  DateTime? lastSyncedAt;
  int pendingAudits = 0;
  bool _running = false;
  bool _again = false;
  StreamSubscription? _conn;
  Timer? _timer;

  void start() {
    _conn ??= Connectivity().onConnectivityChanged.listen((r) {
      if (!r.contains(ConnectivityResult.none)) syncAll();
    });
    _timer ??= Timer.periodic(const Duration(minutes: 2), (_) => syncAll());
    syncAll();
  }

  void stop() {
    _conn?.cancel();
    _conn = null;
    _timer?.cancel();
    _timer = null;
  }

  Future<void> syncAll() async {
    if (_running) {
      _again = true;
      return;
    }
    _running = true;
    phase = SyncPhase.syncing;
    notifyListeners();
    try {
      do {
        _again = false;
        final ids = await _db.auditsWithPendingWork();
        for (final id in ids) {
          await syncAudit(id);
        }
        pendingAudits = (await _db.auditsWithPendingWork()).length;
      } while (_again);
      phase = SyncPhase.idle;
      lastError = null;
      lastSyncedAt = DateTime.now();
    } on ApiException catch (e) {
      phase = e.isNetwork ? SyncPhase.offline : SyncPhase.error;
      lastError = e.message;
      pendingAudits = (await _db.auditsWithPendingWork()).length;
    } catch (e) {
      phase = SyncPhase.error;
      lastError = e.toString();
    } finally {
      _running = false;
      notifyListeners();
    }
  }

  Future<void> syncAudit(String auditId) async {
    final ops = await _db.pendingOps(auditId);
    // 1. start
    for (final op in ops.where((o) => o['op'] == 'start')) {
      try {
        await _api.post('/field/audits/$auditId/start', jsonDecode(op['payload'] as String));
        await _db.opDone(op['id'] as int);
      } on ApiException catch (e) {
        if (e.isNetwork) rethrow;
        await _db.opFailed(op['id'] as int, e.message);
        if (e.isConflict) await _db.opDone(op['id'] as int); // already started/locked server-side
      }
    }
    // 2. answers + notes
    final dirty = await _db.dirtyAnswers(auditId);
    final notes = await _db.dirtyNotes(auditId);
    if (dirty.isNotEmpty || notes.isNotEmpty) {
      await _api.put('/field/audits/$auditId/responses', {
        'responses': [
          for (final r in dirty)
            {'question_id': r['question_id'], 'value': jsonDecode(r['value'] as String), 'remarks': r['remarks'],
              'answered_at': r['answered_at']}
        ],
        'section_notes': [for (final n in notes) {'section_id': n['section_id'], 'text': n['text']}],
      });
      await _db.markAnswersClean(auditId, [for (final r in dirty) r['question_id'] as String],
          {for (final r in dirty) r['question_id'] as String: r['answered_at'] as String});
      if (notes.isNotEmpty) await _db.markNotesClean(auditId);
    }
    // 3. evidence uploads
    for (final m in await _db.media(auditId, includeDeleted: true)) {
      if (m.uploaded || m.deleted) continue;
      final f = File(m.path);
      if (!await f.exists()) {
        await _db.updateMedia(m.clientUuid, {'last_error': 'File missing on device', 'deleted': 1});
        continue;
      }
      try {
        final r = m.row;
        final res = await _api.upload('/field/audits/$auditId/media', f, m.mime, {
          'client_uuid': m.clientUuid, 'kind': m.kind,
          if (r['question_id'] != null) 'question_id': r['question_id'],
          if (r['section_id'] != null) 'section_id': r['section_id'],
          if (r['captured_at'] != null) 'captured_at': r['captured_at'],
          if (r['lat'] != null) 'latitude': '${r['lat']}',
          if (r['lng'] != null) 'longitude': '${r['lng']}',
          if (r['accuracy'] != null) 'gps_accuracy_m': '${r['accuracy']}',
          'source': r['source'] ?? 'camera',
          if (r['remarks'] != null) 'remarks': r['remarks'],
          if (r['duration'] != null) 'duration_sec': '${r['duration']}',
          if (r['language'] != null) 'language': r['language'],
          if (r['sha256'] != null) 'sha256': r['sha256'],
          'device_meta': jsonEncode({'platform': Platform.operatingSystem}),
        });
        await _db.updateMedia(m.clientUuid, {'uploaded': 1, 'server_id': res['id'], 'last_error': null});
      } on ApiException catch (e) {
        if (e.isNetwork) rethrow;
        await _db.updateMedia(m.clientUuid, {'last_error': e.message});
      }
    }
    // 4. evidence discarded after it was uploaded
    for (final m in await _db.media(auditId, includeDeleted: true)) {
      if (m.deleted && m.uploaded && m.row['delete_synced'] != 1 && m.serverId != null) {
        try {
          await _api.delete('/field/audits/$auditId/media/${m.serverId}');
        } on ApiException catch (e) {
          if (e.isNetwork) rethrow;
        }
        await _db.updateMedia(m.clientUuid, {'delete_synced': 1});
      }
    }
    // 5. submit, only when nothing else is waiting
    final waiting = (await _db.dirtyAnswers(auditId)).length +
        (await _db.media(auditId)).where((m) => !m.uploaded && m.lastError == null).length;
    for (final op in (await _db.pendingOps(auditId)).where((o) => o['op'] == 'submit')) {
      if (waiting > 0) break;
      try {
        final res = await _api.post('/field/audits/$auditId/submit', jsonDecode(op['payload'] as String));
        await _db.opDone(op['id'] as int);
        await _db.setStatus(auditId, res['status'], submitPending: false, submissionCode: res['submission_code']);
      } on ApiException catch (e) {
        if (e.isNetwork) rethrow;
        await _db.opFailed(op['id'] as int, e.message);
        if (e.status == 422 || e.isConflict) {
          // Server rejected it (e.g. incomplete, or audit no longer editable): hand back to the auditor.
          await _db.opDone(op['id'] as int);
          await _db.setStatus(auditId, e.isConflict ? 'submitted' : 'in_progress', submitPending: false);
          lastError = 'Submission not accepted: ${e.message}';
        }
      }
    }
  }
}
