import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:varzeshyar/core/network/api.dart';
import 'package:varzeshyar/models/data.dart';
import 'package:varzeshyar/repositories/intents.dart';

const bookingJson = <String, dynamic>{
  'id': 'fbebf1a0-511d-43ef-81a8-3fe096273547',
  'complex_name': 'مجموعهٔ آفتاب',
  'facility_name': 'زمین تنیس',
  'address': 'تهران',
  'amount': 250000,
  'currency': 'TOMAN',
  'state': 'held',
  'payment_method': 'demo',
  'starts_at': '2026-11-30T19:00:00+03:30',
  'ends_at': '2026-11-30T20:00:00+03:30',
  'cancellation_cutoff_at': '2026-11-30T07:00:00+03:30',
  'server_time': '2026-11-29T10:00:00Z',
  'hold_expires_at': '2026-11-29T10:10:00Z',
  'actions': ['retry_payment', 'cancel'],
};

class MemoryStore implements PrivateStore {
  final values = <String, String>{};
  @override
  Future<String?> read(String key) async => values[key];
  @override
  Future<void> write(String key, String value) async {
    values[key] = value;
  }

  @override
  Future<void> delete(String key) async {
    values.remove(key);
  }
}

void main() {
  test('typed slot, pagination and money fields follow the wire format', () {
    final venue = ApiPage<Venue>.fromJson({
      'next': '/api/v1/complexes/?page=2',
      'results': [
        {
          'id': '3c5723e8-2de5-4c2a-9d8b-55c46ffd5c58',
          'name': 'آفتاب',
          'city': 'تهران',
          'area': '',
          'address': '',
          'phone': '',
          'description': '',
          'rules': '',
          'starting_price': 245000,
        },
      ],
    }, Venue.fromJson);
    expect(venue.hasNext, isTrue);
    expect(venue.items.single.startingPrice, 245000);
    final slot = Slot.fromJson({
      'id': 11,
      'starts_at': '2026-11-29T17:00:00+03:30',
      'ends_at': '2026-11-29T18:00:00+03:30',
      'price': 250000,
      'currency': 'TOMAN',
      'duration_minutes': 60,
      'bookable': false,
      'status': 'held',
    });
    expect(slot.status, SlotStatus.held);
    expect(slot.starts.hour, 13);
    expect(slot.starts.minute, 30);
    expect(slot.currency, 'TOMAN');
    expect(slot.bookable, isFalse);
  });

  test('remaining time is based on server time and elapsed duration', () {
    final active = Booking.fromJson(bookingJson);
    expect(active.state, BookingState.held);
    expect(
      active.remaining(const Duration(minutes: 2)),
      const Duration(minutes: 8),
    );
    expect(active.remaining(const Duration(minutes: 10)), Duration.zero);
    final expired = Booking.fromJson({
      ...bookingJson,
      'state': 'expired',
      'actions': [],
    });
    expect(expired.state, BookingState.expired);
    expect(expired.actions, isEmpty);
    expect(expired.remaining(Duration.zero), Duration.zero);
    expect(
      Booking.fromJson({...bookingJson, 'state': 'no_show'}).state,
      BookingState.noShow,
    );
  });

  test('conflicts are definitive and field details remain visible', () {
    final failure = ApiFailure.fromJson(409, {
      'code': 'booking_conflict',
      'message': 'نوبت قابل رزرو نیست',
      'fields': {
        'slot': [
          {'message': 'نوبت دیگری انتخاب کنید.'},
        ],
      },
    });
    expect(failure.unavailable, isTrue);
    expect(failure.uncertain, isFalse);
    expect(failure.display, contains('نوبت دیگری انتخاب کنید.'));
    expect(const ApiFailure('offline', '').uncertain, isTrue);
  });

  test(
    'invalid token clears the active API session but login errors do not',
    () async {
      final server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
      addTearDown(() => server.close(force: true));
      server.listen((request) async {
        final code = request.uri.path.endsWith('/login/')
            ? 'invalid_credentials'
            : 'invalid_token';
        request.response.statusCode = 401;
        request.response.write(
          jsonEncode({'code': code, 'message': 'خطای ورود', 'fields': {}}),
        );
        await request.response.close();
      });
      final client = ApiClient('http://127.0.0.1:${server.port}', debug: true);
      client.token = 'test-token';
      var cleared = 0;
      client.onInvalidSession = () async {
        cleared++;
      };
      await expectLater(
        client.request('auth/login/', method: 'POST'),
        throwsA(isA<ApiFailure>()),
      );
      expect(client.token, 'test-token');
      await expectLater(
        client.request('me/', authenticated: true),
        throwsA(isA<ApiFailure>()),
      );
      expect(client.token, isNull);
      expect(cleared, 1);
    },
  );

  test(
    'a timed out checkout persists its key and first reconciles on restart',
    () async {
      final storage = MemoryStore();
      String? key;
      final intents = BookingIntents(
        storage,
        lookup: (_) async => null,
        submit: (payload) async {
          key = payload['key'] as String;
          throw const ApiFailure('timeout', 'timeout');
        },
      );
      await expectLater(
        intents.send(
          7,
          draft: {'slot_id': 12, 'method': 'demo', 'quote': 'signed'},
        ),
        throwsA(isA<ApiFailure>()),
      );
      expect((await intents.pending(7))!['key'], key);
      expect(await intents.pending(8), isNull);
      final restored = BookingIntents(
        storage,
        lookup: (found) async {
          expect(found, key);
          return Booking.fromJson(bookingJson);
        },
        submit: (_) async =>
            throw StateError('A known booking must not be submitted again'),
      );
      final result = await restored.send(7, draft: {'slot_id': 99});
      expect(result.id, bookingJson['id']);
      expect(await restored.pending(7), isNull);
    },
  );

  test(
    'retry sends the original payload and clears a definitive slot conflict',
    () async {
      final storage = MemoryStore();
      final submitted = <Json>[];
      final intents = BookingIntents(
        storage,
        lookup: (_) async => null,
        submit: (payload) async {
          submitted.add(payload);
          throw submitted.length == 1
              ? const ApiFailure('timeout', 'timeout')
              : const ApiFailure(
                  'booking_conflict',
                  'slot unavailable',
                  status: 409,
                );
        },
      );
      await expectLater(
        intents.send(7, draft: {'slot_id': 11, 'quote': 'signed'}),
        throwsA(isA<ApiFailure>()),
      );
      await expectLater(
        intents.send(7, draft: {'slot_id': 12}),
        throwsA(isA<ApiFailure>()),
      );
      expect(submitted[0], submitted[1]);
      expect(await intents.pending(7), isNull);
    },
  );

  test('HTTP opt-in is restricted to approved debug-local Android hosts', () {
    expect(
      () => ApiClient('http://10.0.2.2:8000', debug: false),
      throwsA(isA<ApiFailure>()),
    );
    expect(
      () => ApiClient('http://192.168.1.42:8000', debug: true),
      throwsA(isA<ApiFailure>()),
    );
    expect(ApiClient('https://sports.example').base.scheme, 'https');
  });
}
