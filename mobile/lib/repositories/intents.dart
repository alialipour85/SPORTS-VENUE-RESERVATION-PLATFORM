import 'dart:convert';
import 'dart:math';

import '../core/network/api.dart';
import '../models/data.dart';

abstract interface class PrivateStore {
  Future<String?> read(String key);
  Future<void> write(String key, String value);
  Future<void> delete(String key);
}

class BookingIntents {
  BookingIntents(this.storage, {required this.lookup, required this.submit});
  final PrivateStore storage;
  final Future<Booking?> Function(String) lookup;
  final Future<Booking> Function(Json) submit;
  bool _busy = false;

  String _key(int owner) => 'pending-booking-$owner';

  Future<Json?> pending(int owner) async {
    final stored = await storage.read(_key(owner));
    return stored == null ? null : Json.from(jsonDecode(stored) as Map);
  }

  Future<Booking> send(int owner, {Json? draft}) async {
    if (_busy) throw const ApiFailure('busy', 'درخواست رزرو در حال بررسی است.');
    _busy = true;
    try {
      final original = await pending(owner);
      if (original == null && draft == null) {
        throw const ApiFailure(
          'empty_intent',
          'درخواست در انتظار بررسی وجود ندارد.',
        );
      }
      final intent = original ?? {...draft!, 'key': _newKey()};
      if (original == null) {
        await storage.write(_key(owner), jsonEncode(intent));
      }
      try {
        final known = original == null
            ? null
            : await lookup(intent['key'] as String);
        final booking = known ?? await submit(intent);
        await storage.delete(_key(owner));
        return booking;
      } on ApiFailure catch (error) {
        // A definitive rejected checkout can be replaced with a new quote.
        if (error.status == 400 || error.status == 409) {
          await storage.delete(_key(owner));
        }
        rethrow;
      }
    } finally {
      _busy = false;
    }
  }

  static String _newKey() {
    final random = Random.secure();
    return List.generate(
      24,
      (_) => random.nextInt(256).toRadixString(16).padLeft(2, '0'),
    ).join();
  }
}
