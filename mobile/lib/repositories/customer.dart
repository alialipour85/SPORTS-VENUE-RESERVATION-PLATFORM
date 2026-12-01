import '../core/network/api.dart';
import '../models/data.dart';

class CustomerRepository {
  const CustomerRepository(this.api);
  final ApiClient api;

  Future<Account> account() async =>
      Account.fromJson(await api.request('me/', authenticated: true));

  Future<ApiPage<Venue>> discover(
    int page,
    Map<String, String> filters,
  ) async => ApiPage.fromJson(
    await api.request('complexes/', query: {...filters, 'page': '$page'}),
    Venue.fromJson,
  );
  Future<Venue> venue(String id) async =>
      Venue.fromJson(await api.request('complexes/$id/'));
  Future<Facility> facility(String id) async =>
      Facility.fromJson(await api.request('facilities/$id/'));
  Future<ApiPage<Review>> venueReviews(String id, int page) async =>
      ApiPage.fromJson(
        await api.request('complexes/$id/reviews/', query: {'page': '$page'}),
        Review.fromJson,
      );
  Future<Schedule> schedule(String id, {String? day}) async =>
      Schedule.fromJson(
        await api.request(
          'facilities/$id/slots/',
          query: day == null ? null : {'first': day},
        ),
      );
  Future<Quote> quote(String facility, int slot) async => Quote.fromJson(
    await api.request(
      'facilities/$facility/slots/$slot/quote/',
      method: 'POST',
      authenticated: true,
    ),
  );
  Future<ApiPage<Booking>> bookings(int page) async => ApiPage.fromJson(
    await api.request(
      'me/reservations/',
      query: {'page': '$page'},
      authenticated: true,
    ),
    Booking.fromJson,
  );
  Future<Booking> booking(String id) async => Booking.fromJson(
    await api.request('me/reservations/$id/', authenticated: true),
  );
  Future<Booking> createBooking(Json intent) async => Booking.fromJson(
    await api.request(
      'bookings/',
      method: 'POST',
      body: intent,
      authenticated: true,
    ),
  );
  Future<Booking?> findIntent(String key) async {
    try {
      return Booking.fromJson(
        await api.request(
          'bookings/',
          query: {'key': key},
          authenticated: true,
        ),
      );
    } on ApiFailure catch (error) {
      if (error.status == 404) return null;
      rethrow;
    }
  }

  Future<Booking> action(String id, String action, {String? attempt}) async =>
      Booking.fromJson(
        await api.request(
          'me/reservations/$id/$action/',
          method: 'POST',
          body: {'attempt_id': ?attempt},
          authenticated: true,
        ),
      );

  Future<Review?> ownReview(String id) async {
    try {
      return Review.fromJson(
        await api.request('me/reservations/$id/review/', authenticated: true),
      );
    } on ApiFailure catch (error) {
      if (error.status == 404) return null;
      rethrow;
    }
  }

  Future<Review> review(String id, int rating, String comment) async =>
      Review.fromJson(
        await api.request(
          'me/reservations/$id/review/',
          method: 'PUT',
          body: {'rating': rating, 'comment': comment},
          authenticated: true,
        ),
      );
  Future<void> withdraw(String id) async {
    await api.request(
      'me/reservations/$id/review/',
      method: 'DELETE',
      authenticated: true,
    );
  }
}
