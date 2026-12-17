import 'dart:convert';

import 'package:path/path.dart' as p;
import 'package:sqflite/sqflite.dart';

import 'models.dart';

/// On-device SQLite store. Every answer, note and evidence file is written here first,
/// so nothing is lost if the network drops or the app is closed mid-audit.
class LocalDb {
  LocalDb._();
  static final instance = LocalDb._();
  Database? _db;

  Future<Database> get db async => _db ??= await openDatabase(
        p.join(await getDatabasesPath(), 'tsg_auditor.db'),
        version: 1,
        onCreate: (d, _) async {
          await d.execute('''CREATE TABLE audits(id TEXT PRIMARY KEY, card TEXT NOT NULL, package TEXT,
            status TEXT NOT NULL, local_started_at TEXT, submit_pending INTEGER DEFAULT 0,
            submission_code TEXT, downloaded_at TEXT, updated_at TEXT)''');
          await d.execute('''CREATE TABLE responses(audit_id TEXT, question_id TEXT, value TEXT, remarks TEXT,
            answered_at TEXT, dirty INTEGER DEFAULT 1, PRIMARY KEY(audit_id, question_id))''');
          await d.execute('''CREATE TABLE notes(audit_id TEXT, section_id TEXT, text TEXT, dirty INTEGER DEFAULT 1,
            PRIMARY KEY(audit_id, section_id))''');
          await d.execute('''CREATE TABLE media(client_uuid TEXT PRIMARY KEY, audit_id TEXT, question_id TEXT,
            section_id TEXT, kind TEXT, path TEXT, mime TEXT, captured_at TEXT, lat REAL, lng REAL, accuracy REAL,
            source TEXT, remarks TEXT, duration REAL, language TEXT, sha256 TEXT, server_id TEXT,
            uploaded INTEGER DEFAULT 0, deleted INTEGER DEFAULT 0, delete_synced INTEGER DEFAULT 0, last_error TEXT)''');
          await d.execute('''CREATE TABLE outbox(id INTEGER PRIMARY KEY AUTOINCREMENT, audit_id TEXT, op TEXT,
            payload TEXT, created_at TEXT, attempts INTEGER DEFAULT 0, last_error TEXT, done INTEGER DEFAULT 0)''');
        },
      );

  // ---------------- audits ----------------
  Future<void> upsertCard(Map<String, dynamic> card) async {
    final d = await db;
    final existing = await d.query('audits', where: 'id=?', whereArgs: [card['id']]);
    if (existing.isEmpty) {
      await d.insert('audits', {'id': card['id'], 'card': jsonEncode(card), 'status': card['status'],
        'updated_at': DateTime.now().toIso8601String()});
    } else {
      // Keep the local status while work is pending upload, otherwise trust the server.
      final row = existing.first;
      final pending = row['submit_pending'] == 1 || (row['status'] == 'in_progress' && card['status'] == 'assigned');
      await d.update('audits', {'card': jsonEncode(card), if (!pending) 'status': card['status'],
        'updated_at': DateTime.now().toIso8601String()}, where: 'id=?', whereArgs: [card['id']]);
    }
  }

  Future<List<Map<String, dynamic>>> cards() async {
    final rows = await (await db).query('audits');
    return rows.map((r) {
      final c = Map<String, dynamic>.from(jsonDecode(r['card'] as String));
      c['status'] = r['status'];
      c['_downloaded'] = r['package'] != null;
      c['_submit_pending'] = r['submit_pending'] == 1;
      return c;
    }).toList();
  }

  Future<Map<String, Object?>?> auditRow(String id) async {
    final r = await (await db).query('audits', where: 'id=?', whereArgs: [id]);
    return r.isEmpty ? null : r.first;
  }

  Future<void> savePackage(String id, Map<String, dynamic> pkg) async {
    final d = await db;
    await d.transaction((t) async {
      await t.update('audits', {'package': jsonEncode(pkg), 'downloaded_at': DateTime.now().toIso8601String()},
          where: 'id=?', whereArgs: [id]);
      // Seed answers already on the server (e.g. returned audits) without overwriting newer local edits.
      for (final r in (pkg['responses'] as List)) {
        final local = await t.query('responses', where: 'audit_id=? AND question_id=?', whereArgs: [id, r['question_id']]);
        if (local.isEmpty || local.first['dirty'] == 0) {
          await t.insert('responses', {'audit_id': id, 'question_id': r['question_id'], 'value': jsonEncode(r['value']),
            'remarks': r['remarks'], 'answered_at': r['answered_at'], 'dirty': 0}, conflictAlgorithm: ConflictAlgorithm.replace);
        }
      }
      for (final n in (pkg['section_notes'] as List)) {
        final local = await t.query('notes', where: 'audit_id=? AND section_id=?', whereArgs: [id, n['section_id']]);
        if (local.isEmpty || local.first['dirty'] == 0) {
          await t.insert('notes', {'audit_id': id, 'section_id': n['section_id'], 'text': n['text'], 'dirty': 0},
              conflictAlgorithm: ConflictAlgorithm.replace);
        }
      }
      for (final m in (pkg['media'] as List)) {
        await t.insert('media', {'client_uuid': m['client_uuid'], 'audit_id': id, 'question_id': m['question_id'],
          'section_id': m['section_id'], 'kind': m['kind'], 'path': '', 'mime': m['mime_type'], 'captured_at': m['captured_at'],
          'lat': m['latitude'], 'lng': m['longitude'], 'source': m['source'], 'remarks': m['remarks'],
          'duration': m['duration_sec'], 'sha256': m['sha256'], 'server_id': m['id'], 'uploaded': 1},
            conflictAlgorithm: ConflictAlgorithm.ignore);
      }
    });
  }

  Future<AuditPackage?> package(String id) async {
    final r = await auditRow(id);
    final s = r?['package'] as String?;
    return s == null ? null : AuditPackage.fromJson(s);
  }

  Future<void> setStatus(String id, String status, {bool? submitPending, String? startedAt, String? submissionCode}) async {
    await (await db).update('audits', {'status': status, if (submitPending != null) 'submit_pending': submitPending ? 1 : 0,
      if (startedAt != null) 'local_started_at': startedAt, if (submissionCode != null) 'submission_code': submissionCode},
        where: 'id=?', whereArgs: [id]);
  }

  // ---------------- answers ----------------
  Future<Map<String, Answer>> answers(String auditId) async {
    final rows = await (await db).query('responses', where: 'audit_id=?', whereArgs: [auditId]);
    return {
      for (final r in rows)
        r['question_id'] as String: Answer(r['question_id'] as String, Map<String, dynamic>.from(jsonDecode(r['value'] as String)),
            r['remarks'] as String?, DateTime.parse(r['answered_at'] as String))
    };
  }

  Future<void> saveAnswer(String auditId, Answer a) async {
    await (await db).insert('responses', {'audit_id': auditId, 'question_id': a.questionId, 'value': jsonEncode(a.value),
      'remarks': a.remarks, 'answered_at': a.answeredAt.toUtc().toIso8601String(), 'dirty': 1},
        conflictAlgorithm: ConflictAlgorithm.replace);
  }

  Future<void> clearAnswer(String auditId, String questionId) async {
    await (await db).delete('responses', where: 'audit_id=? AND question_id=?', whereArgs: [auditId, questionId]);
  }

  Future<List<Map<String, Object?>>> dirtyAnswers(String auditId) async =>
      (await db).query('responses', where: 'audit_id=? AND dirty=1', whereArgs: [auditId]);

  Future<void> markAnswersClean(String auditId, List<String> qids, Map<String, String> answeredAt) async {
    final d = await db;
    for (final q in qids) {
      // only clear the flag if it was not edited again while the upload was in flight
      await d.update('responses', {'dirty': 0}, where: 'audit_id=? AND question_id=? AND answered_at=?',
          whereArgs: [auditId, q, answeredAt[q]]);
    }
  }

  Future<Map<String, String>> notes(String auditId) async {
    final rows = await (await db).query('notes', where: 'audit_id=?', whereArgs: [auditId]);
    return {for (final r in rows) r['section_id'] as String: (r['text'] as String?) ?? ''};
  }

  Future<void> saveNote(String auditId, String sectionId, String text) async {
    await (await db).insert('notes', {'audit_id': auditId, 'section_id': sectionId, 'text': text, 'dirty': 1},
        conflictAlgorithm: ConflictAlgorithm.replace);
  }

  Future<List<Map<String, Object?>>> dirtyNotes(String auditId) async =>
      (await db).query('notes', where: 'audit_id=? AND dirty=1', whereArgs: [auditId]);

  Future<void> markNotesClean(String auditId) async =>
      (await db).update('notes', {'dirty': 0}, where: 'audit_id=?', whereArgs: [auditId]);

  // ---------------- media ----------------
  Future<void> addMedia(Map<String, Object?> row) async => (await db).insert('media', row);

  Future<List<LocalMedia>> media(String auditId, {bool includeDeleted = false}) async {
    final rows = await (await db).query('media',
        where: includeDeleted ? 'audit_id=?' : 'audit_id=? AND deleted=0', whereArgs: [auditId], orderBy: 'captured_at');
    return rows.map((r) => LocalMedia(Map<String, dynamic>.from(r))).toList();
  }

  Future<void> updateMedia(String clientUuid, Map<String, Object?> values) async =>
      (await db).update('media', values, where: 'client_uuid=?', whereArgs: [clientUuid]);

  // ---------------- outbox (start / submit) ----------------
  Future<void> enqueue(String auditId, String op, Map<String, dynamic> payload) async {
    await (await db).insert('outbox', {'audit_id': auditId, 'op': op, 'payload': jsonEncode(payload),
      'created_at': DateTime.now().toUtc().toIso8601String()});
  }

  Future<List<Map<String, Object?>>> pendingOps(String auditId) async =>
      (await db).query('outbox', where: 'audit_id=? AND done=0', whereArgs: [auditId], orderBy: 'id');

  Future<void> opDone(int id) async => (await db).update('outbox', {'done': 1}, where: 'id=?', whereArgs: [id]);

  Future<void> opFailed(int id, String error) async =>
      (await db).rawUpdate('UPDATE outbox SET attempts=attempts+1, last_error=? WHERE id=?', [error, id]);

  /// Audit ids with anything waiting to upload.
  Future<Set<String>> auditsWithPendingWork() async {
    final d = await db;
    final ids = <String>{};
    for (final q in [
      'SELECT DISTINCT audit_id FROM responses WHERE dirty=1',
      'SELECT DISTINCT audit_id FROM notes WHERE dirty=1',
      'SELECT DISTINCT audit_id FROM media WHERE (uploaded=0 AND deleted=0) OR (deleted=1 AND uploaded=1 AND delete_synced=0)',
      'SELECT DISTINCT audit_id FROM outbox WHERE done=0',
    ]) {
      ids.addAll((await d.rawQuery(q)).map((r) => r['audit_id'] as String));
    }
    return ids;
  }

  Future<int> pendingCount(String auditId) async {
    final d = await db;
    int n(List<Map<String, Object?>> r) => (r.first.values.first as int?) ?? 0;
    return n(await d.rawQuery('SELECT COUNT(*) FROM responses WHERE audit_id=? AND dirty=1', [auditId])) +
        n(await d.rawQuery('SELECT COUNT(*) FROM media WHERE audit_id=? AND uploaded=0 AND deleted=0', [auditId])) +
        n(await d.rawQuery('SELECT COUNT(*) FROM outbox WHERE audit_id=? AND done=0', [auditId]));
  }

  Future<void> wipe() async {
    final d = await db;
    for (final t in ['audits', 'responses', 'notes', 'media', 'outbox']) {
      await d.delete(t);
    }
  }
}
