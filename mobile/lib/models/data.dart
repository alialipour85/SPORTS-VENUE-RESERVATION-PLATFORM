import '../core/network/api.dart';

List<Json> objectList(Object? value) =>
    (value as List? ?? []).map((v) => Json.from(v as Map)).toList();
List<String> strings(Object? value) => (value as List? ?? []).cast<String>();
DateTime? optionalDate(Object? value) =>
    value is String ? DateTime.parse(value) : null;

class ApiPage<T> {
  ApiPage.fromJson(Json value, T Function(Json) parse)
    : items = objectList(value['results']).map(parse).toList(),
      hasNext = value['next'] != null;
  final List<T> items;
  final bool hasNext;
}

class Account {
  Account.fromJson(Json value)
    : id = value['id'] as int,
      username = value['username'] as String,
      role = value['role'] as String,
      walletBalance = value['wallet_balance'] as int?,
      first = value['first_name'] as String,
      last = value['last_name'] as String,
      phone = value['phone'] as String,
      email = value['email'] as String;
  final int id;
  final int? walletBalance;
  final String username, role, first, last, phone, email;
  String get name =>
      '$first $last'.trim().isEmpty ? username : '$first $last'.trim();
}

class VenueImage {
  VenueImage.fromJson(Json value)
    : url = value['image'] as String?,
      alt = value['alt_text'] as String? ?? '';
  final String? url;
  final String alt;
}

class Venue {
  Venue.fromJson(Json value)
    : id = value['id'] as String,
      name = value['name'] as String,
      city = value['city'] as String,
      area = value['area'] as String,
      address = value['address'] as String,
      phone = value['phone'] as String,
      description = value['description'] as String,
      rules = value['rules'] as String,
      startingPrice = value['starting_price'] as int?,
      rating = (value['rating_average'] as num?)?.toDouble(),
      reviews = value['review_count'] as int? ?? 0,
      images = objectList(value['images']).map(VenueImage.fromJson).toList(),
      facilities = objectList(
        value['facilities'],
      ).map(Facility.fromJson).toList();
  final String id, name, city, area, address, phone, description, rules;
  final int? startingPrice;
  final int reviews;
  final double? rating;
  final List<VenueImage> images;
  final List<Facility> facilities;
}

class Facility {
  Facility.fromJson(Json value)
    : id = value['id'] as String,
      complexId = value['complex_id'] as String,
      name = value['name'] as String,
      description = value['description'] as String,
      capacity = value['capacity'] as int,
      sports = strings(value['sports']),
      amenities = strings(value['amenities']),
      images = objectList(value['images']).map(VenueImage.fromJson).toList();
  final String id, complexId, name, description;
  final int capacity;
  final List<String> sports, amenities;
  final List<VenueImage> images;
}

enum SlotStatus { available, held, occupied, disabled, past, unknown }

class Slot {
  Slot.fromJson(Json value)
    : id = value['id'] as int,
      starts = DateTime.parse(value['starts_at'] as String),
      ends = DateTime.parse(value['ends_at'] as String),
      amount = value['price'] as int,
      duration = value['duration_minutes'] as int,
      currency = value['currency'] as String,
      bookable = value['bookable'] == true,
      status = SlotStatus.values.byNameOrUnknown(
        value['status'] as String,
        SlotStatus.unknown,
      );
  final int id, amount, duration;
  final DateTime starts, ends;
  final bool bookable;
  final String currency;
  final SlotStatus status;
}

extension EnumParsing<T extends Enum> on List<T> {
  T byNameOrUnknown(String name, T fallback) {
    for (final item in this) {
      if (item.name == name) return item;
    }
    return fallback;
  }
}

class Schedule {
  Schedule.fromJson(Json value)
    : server = DateTime.parse(value['server_time'] as String),
      slots = objectList(value['results']).map(Slot.fromJson).toList();
  final DateTime server;
  final List<Slot> slots;
}

class Tier {
  Tier.fromJson(Json value)
    : hours = value['hours'] as int,
      percent = value['percent'] as int;
  final int hours, percent;
}

class Quote {
  Quote.fromJson(Json value)
    : signed = value['quote'] as String,
      slot = value['slot'] as int,
      amount = value['price'] as int,
      currency = value['currency'] as String,
      methods = strings(value['payment_methods']),
      walletBalance = value['wallet_balance'] as int?,
      starts = DateTime.parse(value['starts_at'] as String),
      ends = DateTime.parse(value['ends_at'] as String),
      expiry = DateTime.parse(value['expires_at'] as String),
      cutoff = DateTime.parse(value['cancellation_cutoff_at'] as String),
      duration = value['duration_minutes'] as int,
      policy = objectList(
        value['cancellation_policy'],
      ).map(Tier.fromJson).toList();
  final String signed, currency;
  final int slot, amount, duration;
  final int? walletBalance;
  final DateTime starts, ends, expiry, cutoff;
  final List<Tier> policy;
  final List<String> methods;
}

enum BookingState {
  held,
  confirmed,
  expired,
  cancelled,
  completed,
  noShow,
  unknown,
}

class Booking {
  Booking.fromJson(Json value)
    : id = value['id'] as String,
      venue = value['complex_name'] as String,
      facility = value['facility_name'] as String,
      address = value['address'] as String,
      amount = value['amount'] as int,
      currency = value['currency'] as String,
      notes = value['notes'] as String? ?? '',
      method = value['payment_method'] as String,
      collectionState = value['collection_state'] as String?,
      starts = DateTime.parse(value['starts_at'] as String),
      ends = DateTime.parse(value['ends_at'] as String),
      cutoff = DateTime.parse(value['cancellation_cutoff_at'] as String),
      server = DateTime.parse(value['server_time'] as String),
      expiry = optionalDate(value['hold_expires_at']),
      state = BookingState.values.byNameOrUnknown(
        value['state'] == 'no_show' ? 'noShow' : value['state'] as String,
        BookingState.unknown,
      ),
      actions = strings(value['actions']).toSet(),
      payments = objectList(value['payments']).map(Attempt.fromJson).toList(),
      timeline = objectList(
        value['timeline'],
      ).map(Transition.fromJson).toList(),
      policy = objectList(
        value['cancellation_policy'],
      ).map(Tier.fromJson).toList();
  final String id, venue, facility, address, currency, method, notes;
  final String? collectionState;
  final int amount;
  final DateTime starts, ends, cutoff, server;
  final DateTime? expiry;
  final BookingState state;
  final Set<String> actions;
  final List<Attempt> payments;
  final List<Transition> timeline;
  final List<Tier> policy;

  Duration remaining(Duration elapsed) {
    final end = expiry;
    if (state != BookingState.held || end == null) return Duration.zero;
    final remaining = end.difference(server) - elapsed;
    return remaining.isNegative ? Duration.zero : remaining;
  }
}

class Attempt {
  Attempt.fromJson(Json value)
    : id = value['id'] as String,
      state = value['state'] as String,
      amount = value['amount'] as int,
      refund = (value['refund'] as Map?)?['amount'] as int?;
  final String id, state;
  final int amount;
  final int? refund;
}

class Transition {
  Transition.fromJson(Json value)
    : state = value['to_state'] as String,
      reason = value['reason'] as String,
      date = DateTime.parse(value['created_at'] as String);
  final String state, reason;
  final DateTime date;
}

class Review {
  Review.fromJson(Json value)
    : rating = value['rating'] as int,
      comment = value['comment'] as String,
      published = value['published'] as bool? ?? true,
      reply = value['reply'] as String? ?? '',
      reason = value['moderation_reason'] as String? ?? '';
  final int rating;
  final String comment, reply, reason;
  final bool published;
}
