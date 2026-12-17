import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:http/http.dart' as http;
import 'package:http_parser/http_parser.dart';

import '../config.dart';

class ApiException implements Exception {
  final int status;
  final String message;
  final dynamic body;
  ApiException(this.status, this.message, [this.body]);
  bool get isNetwork => status == 0;
  bool get isConflict => status == 409;
  @override
  String toString() => message;
}

/// HTTP client with token storage (Android Keystore-backed), automatic refresh and readable errors.
class ApiClient {
  ApiClient._();
  static final instance = ApiClient._();

  final _store = const FlutterSecureStorage(aOptions: AndroidOptions(encryptedSharedPreferences: true));
  final _http = http.Client();
  String? _access;
  String? _refresh;
  Future<bool>? _refreshing;
  void Function()? onSessionExpired;

  String? _serverOverride;
  /// Server address: build-time default, or one set on the login screen (e.g. for a pilot server).
  String get server => _serverOverride ?? AppConfig.apiBaseUrl;
  String get base => '$server/api/v1';

  Future<void> setServer(String? url) async {
    var u = url?.trim().replaceAll(RegExp(r'/+$'), '');
    if (u != null && u.isNotEmpty && !u.contains('://')) u = 'https://$u';
    if (u != null && u.endsWith('/api/v1')) u = u.substring(0, u.length - 7);
    _serverOverride = (u == null || u.isEmpty) ? null : u;
    if (_serverOverride == null) {
      await _store.delete(key: 'server');
    } else {
      await _store.write(key: 'server', value: _serverOverride);
    }
  }
  bool get hasSession => _refresh != null;
  bool get isEmulatorDefault => server.contains('10.0.2.2');

  /// Quick reachability check of the configured server (used from the login screen).
  Future<String?> checkServer() async {
    try {
      final r = await _http.get(Uri.parse('$server/health')).timeout(const Duration(seconds: 12));
      return r.statusCode == 200 ? null : 'Server answered with status ${r.statusCode}';
    } catch (e) {
      return 'Cannot reach $server';
    }
  }

  Future<void> loadTokens() async {
    _access = await _store.read(key: 'access');
    _refresh = await _store.read(key: 'refresh');
    _serverOverride = await _store.read(key: 'server');
  }

  Future<void> saveTokens(String access, String refresh) async {
    _access = access;
    _refresh = refresh;
    await _store.write(key: 'access', value: access);
    await _store.write(key: 'refresh', value: refresh);
  }

  Future<void> clearTokens() async {
    _access = null;
    _refresh = null;
    await _store.delete(key: 'access');
    await _store.delete(key: 'refresh');
  }

  String? get refreshToken => _refresh;

  Map<String, String> _headers([bool json = true]) => {
        if (json) 'Content-Type': 'application/json',
        if (_access != null) 'Authorization': 'Bearer $_access',
      };

  static String _message(dynamic body, int status) {
    final d = body is Map ? body['detail'] : null;
    if (d is String) return d;
    if (d is Map && d['message'] != null) return d['message'];
    if (d is List && d.isNotEmpty) return d.map((e) => e['msg']).join('; ');
    return 'Request failed ($status)';
  }

  Future<dynamic> _send(Future<http.Response> Function() fn, {bool retry = true}) async {
    http.Response r;
    try {
      r = await fn().timeout(const Duration(seconds: 45));
    } on SocketException {
      throw ApiException(0, 'No internet connection');
    } on TimeoutException {
      throw ApiException(0, 'The server took too long to respond');
    } on http.ClientException {
      throw ApiException(0, 'No internet connection');
    }
    if (r.statusCode == 401 && retry && _refresh != null && await _doRefresh()) {
      return _send(fn, retry: false);
    }
    if (r.statusCode == 204) return null;
    dynamic body;
    try {
      body = r.body.isEmpty ? null : jsonDecode(utf8.decode(r.bodyBytes));
    } catch (_) {
      body = r.body;
    }
    if (r.statusCode >= 400) throw ApiException(r.statusCode, _message(body, r.statusCode), body);
    return body;
  }

  Future<bool> _doRefresh() {
    return _refreshing ??= () async {
      try {
        final r = await _http.post(Uri.parse('$base/auth/refresh'),
            headers: {'Content-Type': 'application/json'}, body: jsonEncode({'refresh_token': _refresh}));
        if (r.statusCode != 200) {
          if (r.statusCode == 401) {
            await clearTokens();
            onSessionExpired?.call();
          }
          return false;
        }
        final j = jsonDecode(r.body);
        await saveTokens(j['access_token'], j['refresh_token']);
        return true;
      } catch (_) {
        return false;
      } finally {
        _refreshing = null;
      }
    }();
  }

  Future<dynamic> get(String path) => _send(() => _http.get(Uri.parse('$base$path'), headers: _headers()));
  Future<dynamic> post(String path, [Object? body]) =>
      _send(() => _http.post(Uri.parse('$base$path'), headers: _headers(), body: jsonEncode(body ?? {})));
  Future<dynamic> put(String path, Object body) =>
      _send(() => _http.put(Uri.parse('$base$path'), headers: _headers(), body: jsonEncode(body)));
  Future<dynamic> delete(String path) => _send(() => _http.delete(Uri.parse('$base$path'), headers: _headers()));

  Future<dynamic> upload(String path, File file, String mime, Map<String, String> fields) {
    return _send(() async {
      final req = http.MultipartRequest('POST', Uri.parse('$base$path'))
        ..headers.addAll(_headers(false))
        ..fields.addAll(fields);
      final parts = mime.split('/');
      req.files.add(await http.MultipartFile.fromPath('file', file.path,
          contentType: MediaType(parts[0], parts[1])));
      return http.Response.fromStream(await _http.send(req));
    });
  }

  Future<Map<String, dynamic>> login(String identifier, String password, Map<String, dynamic> device) async {
    final j = await _send(() => _http.post(Uri.parse('$base/auth/login'),
        headers: {'Content-Type': 'application/json'},
        body: jsonEncode({'identifier': identifier, 'password': password, 'device': device})), retry: false);
    await saveTokens(j['access_token'], j['refresh_token']);
    return Map<String, dynamic>.from(j['user']);
  }
}
