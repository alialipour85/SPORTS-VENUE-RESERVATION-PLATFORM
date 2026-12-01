// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:shamsi_date/shamsi_date.dart';
import 'package:timezone/timezone.dart' as tz;

import '../models/data.dart';
import 'network/api.dart';

const navy = Color(0xff142f49);
const teal = Color(0xff087c72);
const blue = Color(0xff215da0);

String digits(Object value) => value.toString().replaceAllMapped(
  RegExp('[0-9]'),
  (match) => '۰۱۲۳۴۵۶۷۸۹'[int.parse(match[0]!)],
);
String ascii(String value) =>
    value.replaceAllMapped(RegExp('[۰-۹٠-٩]'), (match) {
      final unit = match[0]!.codeUnitAt(0);
      return (unit - (unit >= 1776 ? 1776 : 1632)).toString();
    });
String money(int amount) =>
    '${digits(amount.toString().replaceAllMapped(RegExp(r'(?<=\d)(?=(\d{3})+(?!\d))'), (_) => '٬'))} تومان';

DateTime tehran(DateTime time) =>
    tz.TZDateTime.from(time, tz.getLocation('Asia/Tehran'));
String clock(DateTime time) {
  final local = tehran(time);
  return digits(
    '${local.hour.toString().padLeft(2, '0')}:${local.minute.toString().padLeft(2, '0')}',
  );
}

String calendar(DateTime time) {
  final local = tehran(time);
  final f = Gregorian(local.year, local.month, local.day).toJalali().formatter;
  return '${f.wN} ${digits(f.d)} ${f.mN} ${digits(f.yyyy)}';
}

String isoDay(DateTime day) =>
    '${day.year}-${day.month.toString().padLeft(2, '0')}-${day.day.toString().padLeft(2, '0')}';

String bookingLabel(BookingState value) => switch (value) {
  BookingState.held => 'در انتظار پرداخت',
  BookingState.confirmed => 'تأییدشده',
  BookingState.expired => 'منقضی‌شده',
  BookingState.cancelled => 'لغوشده',
  BookingState.completed => 'انجام‌شده',
  BookingState.noShow => 'عدم حضور',
  BookingState.unknown => 'وضعیت نامشخص',
};
String methodLabel(String value) => switch (value) {
  'at_venue' => 'پرداخت در محل',
  'demo' => 'پرداخت آنلاین آزمایشی',
  'wallet' => 'پرداخت از کیف پول',
  _ => value,
};
String slotLabel(SlotStatus status) => switch (status) {
  SlotStatus.available => 'آزاد',
  SlotStatus.held => 'در انتظار پرداخت',
  SlotStatus.occupied => 'رزروشده',
  SlotStatus.disabled => 'غیرفعال',
  SlotStatus.past => 'گذشته',
  SlotStatus.unknown => 'نامشخص',
};
String errorText(Object error) => error is ApiFailure
    ? error.display
    : 'بارگذاری انجام نشد. دوباره تلاش کنید.';

class AsyncPanel<T> extends StatelessWidget {
  const AsyncPanel({
    super.key,
    required this.future,
    required this.builder,
    required this.retry,
  });
  final Future<T> future;
  final Widget Function(T) builder;
  final VoidCallback retry;

  @override
  Widget build(BuildContext context) => FutureBuilder<T>(
    future: future,
    builder: (context, snapshot) {
      if (snapshot.connectionState != ConnectionState.done) {
        return const Center(child: CircularProgressIndicator());
      }
      if (snapshot.hasError) {
        return Center(
          child: Padding(
            padding: const EdgeInsets.all(24),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Icon(Icons.cloud_off_outlined, size: 38, color: blue),
                const SizedBox(height: 12),
                Text(errorText(snapshot.error!), textAlign: TextAlign.center),
                const SizedBox(height: 12),
                OutlinedButton(
                  onPressed: retry,
                  child: const Text('تلاش دوباره'),
                ),
              ],
            ),
          ),
        );
      }
      return builder(snapshot.data as T);
    },
  );
}

class SectionCard extends StatelessWidget {
  const SectionCard({super.key, required this.child, this.title});
  final Widget child;
  final String? title;

  @override
  Widget build(BuildContext context) => Card(
    margin: const EdgeInsets.only(bottom: 12),
    child: Padding(
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          if (title != null) ...[
            Text(title!, style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: 10),
          ],
          child,
        ],
      ),
    ),
  );
}

class RemotePhoto extends StatelessWidget {
  const RemotePhoto({super.key, this.url, this.alt = '', this.height = 157});
  final String? url;
  final String alt;
  final double height;
  @override
  Widget build(BuildContext context) {
    final placeholder = ColoredBox(
      color: const Color(0xffe3f3ee),
      child: Center(
        child: Icon(
          Icons.sports_tennis,
          color: teal.withValues(alpha: .65),
          size: 42,
        ),
      ),
    );
    return SizedBox(
      height: height,
      width: double.infinity,
      child: Semantics(
        label: alt.isEmpty ? null : alt,
        image: true,
        child: url == null
            ? placeholder
            : Image.network(
                url!,
                fit: BoxFit.cover,
                errorBuilder: (_, _, _) => placeholder,
              ),
      ),
    );
  }
}

void showNotice(BuildContext context, String text) {
  ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));
}

Future<void> showPaymentOutcome(
  BuildContext context, {
  required bool success,
}) async {
  final label = success ? 'پرداخت موفق بود' : 'پرداخت ناموفق بود';
  await showDialog<void>(
    context: context,
    builder: (context) => AlertDialog(
      title: Text(label),
      content: MediaQuery.disableAnimationsOf(context)
          ? Icon(success ? Icons.check_circle_outline : Icons.error_outline)
          : ClipRRect(
              borderRadius: BorderRadius.circular(12),
              child: Image.asset(
                success
                    ? 'assets/payment-celebration.gif'
                    : 'assets/payment-failure.gif',
                width: 240,
                height: 190,
                fit: BoxFit.contain,
                excludeFromSemantics: true,
              ),
            ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context),
          child: const Text('باشه'),
        ),
      ],
    ),
  );
}
