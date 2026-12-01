import 'dart:async';

// ignore: deprecated_member_use
import 'package:flutter/material.dart';

import '../app/session.dart';
import '../core/presentation.dart';
import '../models/data.dart';
import 'auth.dart';

class BookingListPage extends StatelessWidget {
  const BookingListPage(this.session, {super.key});
  final Session session;
  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('رزروهای من')),
    body: BookingList(session),
  );
}

class BookingList extends StatefulWidget {
  const BookingList(this.session, {super.key});
  final Session session;
  @override
  State<BookingList> createState() => _BookingListState();
}

class _BookingListState extends State<BookingList> {
  late Future<ApiPage<Booking>> future;
  late Future<bool> recovery;
  int page = 1;
  bool recovering = false;

  @override
  void initState() {
    super.initState();
    update();
  }

  void update() {
    future = widget.session.repo.bookings(page);
    recovery = hasIntent();
  }

  Future<bool> hasIntent() async {
    final account = widget.session.account;
    return account != null &&
        await widget.session.intents.pending(account.id) != null;
  }

  void load([int? next]) => setState(() {
    page = next ?? page;
    update();
  });

  Future<void> recover() async {
    setState(() => recovering = true);
    try {
      final booking = await widget.session.intents.send(
        widget.session.account!.id,
      );
      if (!mounted) return;
      await Navigator.push(
        context,
        MaterialPageRoute(
          builder: (_) => BookingPage(widget.session, booking.id),
        ),
      );
    } catch (error) {
      if (mounted) showNotice(context, errorText(error));
    } finally {
      if (mounted) {
        setState(() => recovering = false);
        load(1);
      }
    }
  }

  @override
  Widget build(BuildContext context) => Column(
    children: [
      FutureBuilder<bool>(
        future: recovery,
        builder: (context, result) => result.data == true
            ? Padding(
                padding: const EdgeInsets.all(12),
                child: SectionCard(
                  title: 'پیگیری درخواست قبلی',
                  child: FilledButton.tonal(
                    onPressed: recovering ? null : recover,
                    child: Text(
                      recovering ? 'در حال بررسی…' : 'بررسی نتیجهٔ رزرو',
                    ),
                  ),
                ),
              )
            : const SizedBox.shrink(),
      ),
      Expanded(
        child: AsyncPanel<ApiPage<Booking>>(
          future: future,
          retry: load,
          builder: (result) => RefreshIndicator(
            onRefresh: () async {
              load(1);
              try {
                await future;
              } catch (_) {}
            },
            child: ListView(
              physics: const AlwaysScrollableScrollPhysics(),
              padding: const EdgeInsets.all(16),
              children: [
                if (result.items.isEmpty)
                  const SectionCard(child: Text('هنوز رزروی ثبت نشده است.')),
                for (final booking in result.items)
                  Card(
                    child: ListTile(
                      leading: const Icon(Icons.event_available, color: teal),
                      title: Text(booking.facility),
                      subtitle: Text(
                        '${calendar(booking.starts)}\n${bookingLabel(booking.state)} · ${money(booking.amount)}',
                      ),
                      isThreeLine: true,
                      trailing: const Icon(Icons.chevron_left),
                      onTap: () async {
                        await Navigator.push(
                          context,
                          MaterialPageRoute(
                            builder: (_) =>
                                BookingPage(widget.session, booking.id),
                          ),
                        );
                        if (mounted) load();
                      },
                    ),
                  ),
                if (page > 1 || result.hasNext)
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      TextButton(
                        onPressed: page > 1 ? () => load(page - 1) : null,
                        child: const Text('قبلی'),
                      ),
                      Text(digits(page)),
                      TextButton(
                        onPressed: result.hasNext ? () => load(page + 1) : null,
                        child: const Text('بعدی'),
                      ),
                    ],
                  ),
              ],
            ),
          ),
        ),
      ),
    ],
  );
}

class BookingPage extends StatefulWidget {
  const BookingPage(this.session, this.id, {super.key});
  final Session session;
  final String id;
  @override
  State<BookingPage> createState() => _BookingPageState();
}

class _BookingPageState extends State<BookingPage> with WidgetsBindingObserver {
  Booking? booking;
  Timer? ticks;
  final clockAge = Stopwatch();
  int polls = 0;
  bool loading = false, acting = false, refreshedAtExpiry = false;
  String? error;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    unawaited(refresh());
  }

  @override
  void dispose() {
    ticks?.cancel();
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      unawaited(refresh());
      startTicks();
    } else {
      ticks?.cancel();
    }
  }

  bool get foreground {
    final state = WidgetsBinding.instance.lifecycleState;
    return state == null || state == AppLifecycleState.resumed;
  }

  void startTicks() {
    ticks?.cancel();
    if (!foreground || booking?.state != BookingState.held) return;
    ticks = Timer.periodic(const Duration(seconds: 1), (timer) {
      if (!mounted || !foreground) {
        timer.cancel();
        return;
      }
      setState(() {});
      final ended = booking!.remaining(clockAge.elapsed) == Duration.zero;
      if ((ended && !refreshedAtExpiry) ||
          (timer.tick % 15 == 0 && polls < 40)) {
        if (ended) refreshedAtExpiry = true;
        polls++;
        unawaited(refresh());
      }
    });
  }

  void apply(Booking value) {
    clockAge
      ..reset()
      ..start();
    setState(() {
      booking = value;
      error = null;
    });
    if (value.state != BookingState.held) {
      ticks?.cancel();
    } else if (ticks == null || !ticks!.isActive) {
      startTicks();
    }
  }

  Future<void> refresh() async {
    if (loading || acting) return;
    setState(() => loading = true);
    try {
      if (widget.session.account == null) {
        if (!mounted ||
            !await requireAccount(context, widget.session) ||
            !mounted) {
          return;
        }
      }
      final value = await widget.session.repo.booking(widget.id);
      if (mounted) apply(value);
    } catch (failure) {
      if (mounted) setState(() => error = errorText(failure));
    } finally {
      if (mounted) setState(() => loading = false);
    }
  }

  Future<void> take(String action, {String? attempt}) async {
    if (acting || loading) return;
    if (action == 'cancel') {
      final confirmed = await confirmAction(
        context,
        'لغو رزرو',
        'با لغو رزرو نوبت آزاد می‌شود. در صورت پرداخت، مبلغ مشمول بازپرداخت به کیف پول برمی‌گردد.',
      );
      if (!mounted || !confirmed || acting || loading) return;
    }
    setState(() => acting = true);
    try {
      final value = await widget.session.repo.action(
        widget.id,
        action,
        attempt: attempt,
      );
      if (!mounted) return;
      apply(value);
      for (final payment in value.payments) {
        if (payment.id != attempt) continue;
        if (payment.state == 'succeeded' || payment.state == 'failed') {
          await showPaymentOutcome(
            context,
            success: payment.state == 'succeeded',
          );
        }
        break;
      }
    } catch (failure) {
      if (mounted) setState(() => error = errorText(failure));
    } finally {
      if (mounted) {
        setState(() => acting = false);
        if (error != null && widget.session.account != null) {
          final message = error!;
          await refresh();
          if (mounted) showNotice(context, message);
        }
      }
    }
  }

  Widget buildBooking(Booking value) {
    final remaining = value.remaining(clockAge.elapsed);
    final held = value.state == BookingState.held;
    final enabled = !acting && !loading && error == null;
    final canPay =
        held &&
        remaining.inSeconds > 0 &&
        value.actions.contains('retry_payment');
    final seconds = remaining.inSeconds;
    return RefreshIndicator(
      onRefresh: refresh,
      child: ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.all(16),
        children: [
          if (loading || acting) const LinearProgressIndicator(),
          if (error != null) SectionCard(child: Text(error!)),
          SectionCard(
            title: value.facility,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(value.venue),
                if (value.address.isNotEmpty) Text(value.address),
                Text(
                  '${calendar(value.starts)} · ${clock(value.starts)} تا ${clock(value.ends)}',
                ),
                Text(
                  '${bookingLabel(value.state)} · ${money(value.amount)}',
                  style: Theme.of(context).textTheme.titleMedium,
                ),
                Text(methodLabel(value.method)),
                if (value.collectionState == 'due')
                  const Text('وجه در محل هنوز دریافت نشده است.'),
                if (value.collectionState == 'collected')
                  const Text('دریافت وجه در محل ثبت شد.'),
                if (value.notes.isNotEmpty) Text(value.notes),
                if (held)
                  Text(
                    remaining == Duration.zero
                        ? 'مهلت برآوردی تمام شد. وضعیت را از سرور بررسی کنید.'
                        : 'زمان تقریبی پرداخت: ${digits((seconds ~/ 60).toString().padLeft(2, '0'))}:${digits((seconds % 60).toString().padLeft(2, '0'))}',
                  ),
                if (value.state == BookingState.expired)
                  const Text(
                    'مهلت پرداخت پایان یافت. برای رزرو دوباره، نوبت‌های آزاد را بررسی کنید.',
                  ),
              ],
            ),
          ),
          if (value.payments.isNotEmpty)
            SectionCard(
              title: 'پرداخت‌های آزمایشی',
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  for (final attempt in value.payments) ...[
                    Text(
                      '${attemptLabel(attempt.state)} · ${money(attempt.amount)}',
                    ),
                    if (attempt.refund != null)
                      Text('بازپرداخت آزمایشی: ${money(attempt.refund!)}'),
                    if (attempt.state == 'pending' && canPay)
                      Wrap(
                        spacing: 8,
                        children: [
                          FilledButton.tonal(
                            onPressed: enabled
                                ? () => take('success', attempt: attempt.id)
                                : null,
                            child: const Text('شبیه‌سازی موفق'),
                          ),
                          OutlinedButton(
                            onPressed: enabled
                                ? () => take('failure', attempt: attempt.id)
                                : null,
                            child: const Text('شبیه‌سازی ناموفق'),
                          ),
                          TextButton(
                            onPressed: enabled
                                ? () => take(
                                    'payment_cancel',
                                    attempt: attempt.id,
                                  )
                                : null,
                            child: const Text('انصراف از پرداخت'),
                          ),
                        ],
                      ),
                    const Divider(),
                  ],
                  if (canPay &&
                      !value.payments.any((p) => p.state == 'pending'))
                    FilledButton.tonal(
                      onPressed: enabled ? () => take('retry_payment') : null,
                      child: const Text('تلاش مجدد در همین رزرو'),
                    ),
                ],
              ),
            ),
          SectionCard(
            title: 'شرایط لغو',
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'مهلت لغو رزرو تأییدشده: ${calendar(value.cutoff)}، ${clock(value.cutoff)}',
                ),
                for (final tier in value.policy)
                  Text(
                    'حداقل ${digits(tier.hours)} ساعت قبل · ${digits(tier.percent)}٪ بازپرداخت',
                  ),
                if (value.actions.contains('cancel'))
                  OutlinedButton(
                    onPressed: enabled ? () => take('cancel') : null,
                    child: const Text('لغو رزرو'),
                  ),
              ],
            ),
          ),
          if (value.timeline.isNotEmpty)
            SectionCard(
              title: 'تاریخچه',
              child: Column(
                children: [
                  for (final item in value.timeline)
                    ListTile(
                      contentPadding: EdgeInsets.zero,
                      leading: const Icon(Icons.timeline),
                      title: Text(
                        bookingLabel(
                          BookingState.values.byNameOrUnknown(
                            item.state == 'no_show' ? 'noShow' : item.state,
                            BookingState.unknown,
                          ),
                        ),
                      ),
                      subtitle: Text(
                        '${calendar(item.date)}، ${clock(item.date)}${item.reason.isEmpty ? '' : '\n${item.reason}'}',
                      ),
                    ),
                ],
              ),
            ),
          if (value.state == BookingState.completed)
            FilledButton.tonal(
              onPressed: () => Navigator.push(
                context,
                MaterialPageRoute(
                  builder: (_) => ReviewPage(widget.session, value.id),
                ),
              ),
              child: const Text('ثبت یا ویرایش نظر'),
            ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: const Text('جزئیات رزرو'),
      actions: [
        IconButton(
          tooltip: 'به‌روزرسانی از سرور',
          onPressed: loading || acting ? null : refresh,
          icon: const Icon(Icons.refresh),
        ),
      ],
    ),
    body: booking != null
        ? buildBooking(booking!)
        : Center(
            child: loading
                ? const CircularProgressIndicator()
                : Padding(
                    padding: const EdgeInsets.all(16),
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Text(error ?? 'جزئیات رزرو بارگیری نشده است.'),
                        OutlinedButton(
                          onPressed: refresh,
                          child: const Text('تلاش دوباره'),
                        ),
                      ],
                    ),
                  ),
          ),
  );
}

String attemptLabel(String state) => switch (state) {
  'succeeded' => 'موفق',
  'failed' => 'ناموفق',
  'cancelled' => 'لغوشده',
  'pending' => 'در انتظار',
  _ => 'نامشخص',
};

Future<bool> confirmAction(
  BuildContext context,
  String title,
  String text,
) async =>
    await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(title),
        content: Text(text),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('بازگشت'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('تأیید'),
          ),
        ],
      ),
    ) ??
    false;

class ReviewPage extends StatefulWidget {
  const ReviewPage(this.session, this.id, {super.key});
  final Session session;
  final String id;
  @override
  State<ReviewPage> createState() => _ReviewPageState();
}

class _ReviewPageState extends State<ReviewPage> {
  final text = TextEditingController();
  late Future<bool> initial;
  Review? existing;
  int rating = 5;
  bool busy = false;
  String? error;

  @override
  void initState() {
    super.initState();
    initial = load();
  }

  Future<bool> load() async {
    final result = await widget.session.repo.ownReview(widget.id);
    if (!mounted) return true;
    existing = result;
    if (result != null) {
      rating = result.rating;
      text.text = result.comment;
    }
    return true;
  }

  @override
  void dispose() {
    text.dispose();
    super.dispose();
  }

  Future<void> save({bool withdraw = false}) async {
    if (withdraw &&
        !await confirmAction(
          context,
          'حذف نظر',
          'نظر از نمایش عمومی خارج می‌شود.',
        )) {
      return;
    }
    if (!mounted || busy) return;
    setState(() {
      busy = true;
      error = null;
    });
    try {
      if (withdraw) {
        await widget.session.repo.withdraw(widget.id);
      } else {
        await widget.session.repo.review(widget.id, rating, text.text.trim());
      }
      if (mounted) Navigator.pop(context);
    } catch (failure) {
      if (mounted) setState(() => error = errorText(failure));
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('نظر دربارهٔ رزرو')),
    body: AsyncPanel<bool>(
      future: initial,
      retry: () => setState(() => initial = load()),
      builder: (_) {
        final editable = existing?.published != false;
        return ListView(
          padding: const EdgeInsets.all(16),
          children: [
            if (!editable)
              SectionCard(
                child: Text(
                  existing!.reason.isEmpty
                      ? 'این نظر منتشر نیست.'
                      : existing!.reason,
                ),
              ),
            Wrap(
              children: [
                for (var i = 1; i <= 5; i++)
                  IconButton(
                    tooltip: 'امتیاز ${digits(i)}',
                    color: const Color(0xff946010),
                    iconSize: 31,
                    icon: Icon(i <= rating ? Icons.star : Icons.star_border),
                    onPressed: editable && !busy
                        ? () => setState(() => rating = i)
                        : null,
                  ),
              ],
            ),
            TextField(
              controller: text,
              maxLength: 1500,
              maxLines: 5,
              enabled: editable && !busy,
              decoration: const InputDecoration(labelText: 'متن نظر'),
            ),
            if (existing?.reply.isNotEmpty == true)
              SectionCard(title: 'پاسخ مجموعه', child: Text(existing!.reply)),
            if (error != null) Text(error!),
            if (editable)
              FilledButton(
                onPressed: busy ? null : () => save(),
                child: const Text('ذخیره'),
              ),
            if (existing?.published == true)
              OutlinedButton(
                onPressed: busy ? null : () => save(withdraw: true),
                child: const Text('خارج کردن از نمایش عمومی'),
              ),
          ],
        );
      },
    ),
  );
}
