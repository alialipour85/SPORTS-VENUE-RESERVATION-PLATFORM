import 'package:flutter_test/flutter_test.dart';
import 'package:varzeshyar/app/session.dart';
import 'package:varzeshyar/core/network/api.dart';
import 'package:varzeshyar/models/data.dart';

import 'customer_contract_test.dart' show MemoryStore;

void main() {
  const address = String.fromEnvironment('TEST_API_URL');
  const venueId = String.fromEnvironment('TEST_VENUE_ID');
  const day = String.fromEnvironment('TEST_BOOKING_DAY');
  test('customer journey against a Django/PostgreSQL test server', () async {
    final session = Session(ApiClient(address, debug: true), MemoryStore());
    addTearDown(session.dispose);
    final username = 'mobile-smoke-${DateTime.now().microsecondsSinceEpoch}';
    final password =
        'Navy-Tennis-Window-${DateTime.now().millisecondsSinceEpoch}';
    await session.register({
      'username': username,
      'password': password,
      'password_confirm': password,
    });
    await session.login(username, password);
    expect(session.account!.username, username);
    final venue = await session.repo.venue(venueId);
    final facility = await session.repo.facility(venue.facilities.single.id);
    final slots = (await session.repo.schedule(facility.id, day: day)).slots;
    final quote = await session.repo.quote(
      facility.id,
      slots.firstWhere((slot) => slot.bookable).id,
    );
    expect(quote.methods, contains('at_venue'));
    final booking = await session.intents.send(
      session.account!.id,
      draft: {
        'slot_id': quote.slot,
        'quote': quote.signed,
        'method': 'at_venue',
        'notes': 'Android contract smoke',
      },
    );
    expect(booking.state, BookingState.confirmed);
    expect(booking.currency, 'TOMAN');
    expect(booking.amount, quote.amount);
    final list = await session.repo.bookings(1);
    expect(list.items.map((item) => item.id), contains(booking.id));
    expect(
      (await session.repo.booking(booking.id)).actions,
      contains('cancel'),
    );
    final secondSlot = slots
        .where((slot) => slot.bookable && slot.id != quote.slot)
        .firstOrNull;
    if (secondSlot != null && quote.methods.contains('demo')) {
      final demoQuote = await session.repo.quote(facility.id, secondSlot.id);
      final hold = await session.intents.send(
        session.account!.id,
        draft: {
          'slot_id': demoQuote.slot,
          'quote': demoQuote.signed,
          'method': 'demo',
        },
      );
      expect(hold.state, BookingState.held);
      final failed = await session.repo.action(
        hold.id,
        'failure',
        attempt: hold.payments.single.id,
      );
      expect(failed.payments.single.state, 'failed');
      final retry = await session.repo.action(hold.id, 'retry_payment');
      expect(retry.expiry, hold.expiry);
      final attempt = retry.payments.firstWhere(
        (item) => item.state == 'pending',
      );
      final paid = await session.repo.action(
        hold.id,
        'success',
        attempt: attempt.id,
      );
      expect(paid.id, hold.id);
      expect(paid.state, BookingState.confirmed);
    }
    await session.logout();
    expect(session.account, isNull);
  }, skip: address.isEmpty || venueId.isEmpty || day.isEmpty);
}
