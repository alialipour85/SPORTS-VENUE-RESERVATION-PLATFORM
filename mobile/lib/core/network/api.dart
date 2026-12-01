import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/foundation.dart';

typedef Json = Map<String, dynamic>;

class ApiFailure implements Exception {
  const ApiFailure(
    this.code,
    this.message, {
    this.status,
    this.fields = const {},
  });
  final String code;
  final String message;
  final int? status;
  final Json fields;

  bool get uncertain => status == null || status! >= 500;
  bool get invalidSession => status == 401 && code != 'invalid_credentials';
  bool get unavailable => status == 409 || code == 'booking_conflict';

  String get display {
    final parts = <String>[message];
    for (final value in fields.values) {
      final errors = value is List ? value : [value];
      for (final error in errors) {
        final detail = error is Map ? error['message'] : error;
        if (detail is String && detail.isNotEmpty) parts.add(detail);
      }
    }
    return parts.join('\n');
  }

  factory ApiFailure.fromJson(int status, Json data) => ApiFailure(
    data['code'] as String? ?? 'server_error',
    data['message'] as String? ?? 'درخواست انجام نشد. دوباره تلاش کنید.',
    status: status,
    fields: data['fields'] is Map ? Json.from(data['fields'] as Map) : const {},
  );
}

class ApiClient {
  ApiClient(String address, {bool debug = kDebugMode})
    : base = Uri.tryParse(address) ?? Uri(),
      _http = HttpClient()..connectionTimeout = const Duration(seconds: 8) {
    final local = const {'127.0.0.1', 'localhost', '10.0.2.2'};
    if (!base.hasAuthority ||
        base.host.isEmpty ||
        base.userInfo.isNotEmpty ||
        base.hasQuery ||
        base.hasFragment ||
        (base.scheme != 'https' &&
            !(debug && base.scheme == 'http' && local.contains(base.host)))) {
      throw const ApiFailure(
        'configuration',
        'نشانی API باید HTTPS باشد. HTTP فقط برای اتصال توسعهٔ محلی مجاز است.',
      );
    }
  }

  final Uri base;
  final HttpClient _http;
  String? token;
  Future<void> Function()? onInvalidSession;

  Future<Json> request(
    String path, {
    String method = 'GET',
    Json? body,
    Map<String, String>? query,
    bool authenticated = false,
  }) async {
    final issuedToken = token;
    if (authenticated && issuedToken == null) {
      throw const ApiFailure(
        'authentication_required',
        'ابتدا وارد حساب شوید.',
        status: 401,
      );
    }
    final uri = base.replace(path: '/api/v1/$path', queryParameters: query);
    try {
      return await (() async {
        final req = await _http.openUrl(method, uri);
        req.followRedirects = false;
        req.headers.set(HttpHeaders.acceptHeader, 'application/json');
        if (authenticated) {
          req.headers.set(
            HttpHeaders.authorizationHeader,
            'Token $issuedToken',
          );
        }
        if (body != null) {
          final payload = utf8.encode(jsonEncode(body));
          req.headers.contentType = ContentType.json;
          req.contentLength = payload.length;
          req.add(payload);
        }
        final response = await req.close();
        final raw = await utf8.decoder.bind(response).join();
        Json data = {};
        if (raw.isNotEmpty) {
          try {
            final decoded = jsonDecode(raw);
            if (decoded is Map) data = Json.from(decoded);
          } on FormatException {
            if (response.statusCode < 400) {
              throw const ApiFailure(
                'bad_response',
                'پاسخ سرور قابل خواندن نیست.',
              );
            }
          }
        }
        if (response.statusCode < 200 || response.statusCode >= 300) {
          final failure = ApiFailure.fromJson(response.statusCode, data);
          if (authenticated && failure.invalidSession && token == issuedToken) {
            token = null;
            await onInvalidSession?.call();
          }
          throw failure;
        }
        return data;
      })().timeout(Duration(seconds: base.scheme == 'https' ? 45 : 14));
    } on TimeoutException {
      throw const ApiFailure(
        'timeout',
        'پاسخ سرور طول کشید. دوباره تلاش کنید.',
      );
    } on IOException {
      throw const ApiFailure(
        'offline',
        'ارتباط با سرور برقرار نشد. اتصال را بررسی کنید.',
      );
    }
  }

  String? imageUrl(String? source) {
    if (source == null || source.isEmpty) return null;
    final uri = base.resolve(source);
    if (uri.origin != base.origin) return null;
    return uri.toString();
  }
}
