// ignore: deprecated_member_use
import 'package:flutter/material.dart';

import '../app/session.dart';
import '../core/network/api.dart';
import '../core/presentation.dart';
import '../models/data.dart';
import 'auth.dart';
import 'bookings.dart';

class FacilityPage extends StatefulWidget {
  const FacilityPage(this.session, this.id, this.venue, {super.key});
  final Session session;
  final String id;
  final Venue venue;
  @override
  State<FacilityPage> createState() => _FacilityPageState();
}

class _FacilityPageState extends State<FacilityPage> {
  late Future<Facility> facility;
  Future<Schedule>? schedule;
  DateTime? day;
  int? selecting;

  @override
  void initState() {
    super.initState();
    facility = widget.session.repo.facility(widget.id);
  }

  void loadDay([DateTime? chosen]) {
    setState(() {
      day = chosen ?? day;
      schedule = widget.session.repo.schedule(
        widget.id,
        day: day == null ? null : isoDay(day!),
      );
    });
  }

  Future<void> pickDate(Schedule result, DateTime selected) async {
    final now = tehran(result.server);
    final today = DateTime.utc(now.year, now.month, now.day, 12);
    final chosen = await showModalBottomSheet<DateTime>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (context) => SafeArea(
        child: SizedBox(
          height: MediaQuery.sizeOf(context).height * .64,
          child: Column(
            children: [
              Text(
                'انتخاب تاریخ شمسی',
                style: Theme.of(context).textTheme.titleLarge,
              ),
              Expanded(
                child: ListView.builder(
                  itemCount: 181,
                  itemBuilder: (_, index) {
                    final date = today.add(Duration(days: index));
                    return ListTile(
                      selected: isoDay(date) == isoDay(selected),
                      leading: const Icon(Icons.calendar_today_outlined),
                      title: Text(calendar(date)),
                      subtitle: index == 0 ? const Text('امروز') : null,
                      onTap: () => Navigator.pop(context, date),
                    );
                  },
                ),
              ),
            ],
          ),
        ),
      ),
    );
    if (mounted && chosen != null) loadDay(chosen);
  }

  Future<void> select(Facility court, Slot slot) async {
    setState(() => selecting = slot.id);
    try {
      if (!await requireAccount(context, widget.session) || !mounted) return;
      final existing = await widget.session.intents.pending(
        widget.session.account!.id,
      );
      if (!mounted) return;
      if (existing != null) {
        showNotice(
          context,
          'یک درخواست قبلی در انتظار بررسی است. آن را در «رزروهای من» پیگیری کنید.',
        );
        await Navigator.push(
          context,
          MaterialPageRoute(builder: (_) => BookingListPage(widget.session)),
        );
        return;
      }
      final quote = await widget.session.repo.quote(court.id, slot.id);
      if (!mounted) return;
      await Navigator.push(
        context,
        MaterialPageRoute(
          builder: (_) => _Confirmation(widget.session, court, quote),
        ),
      );
    } catch (error) {
      if (mounted) showNotice(context, errorText(error));
    } finally {
      if (mounted) {
        setState(() => selecting = null);
        loadDay();
      }
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('زمان‌بندی فضای ورزشی')),
    body: AsyncPanel<Facility>(
      future: facility,
      retry: () =>
          setState(() => facility = widget.session.repo.facility(widget.id)),
      builder: (court) => ListView(
        padding: const EdgeInsets.all(16),
        children: [
          if (court.images.isNotEmpty)
            ClipRRect(
              borderRadius: BorderRadius.circular(22),
              child: RemotePhoto(
                url: widget.session.api.imageUrl(court.images.first.url),
                alt: court.images.first.alt,
              ),
            ),
          const SizedBox(height: 12),
          SectionCard(
            title: court.name,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(widget.venue.name),
                if (widget.venue.address.isNotEmpty) Text(widget.venue.address),
                if (court.description.isNotEmpty) Text(court.description),
                Text(
                  'گنجایش ${digits(court.capacity)} نفر · هر نوبت برای کل فضاست.',
                ),
                if (court.amenities.isNotEmpty)
                  Text('امکانات: ${court.amenities.join('، ')}'),
                if (court.sports.isNotEmpty)
                  Text('ورزش‌ها: ${court.sports.join('، ')}'),
              ],
            ),
          ),
          AsyncPanel<Schedule>(
            future: schedule ??= widget.session.repo.schedule(widget.id),
            retry: loadDay,
            builder: (result) {
              final now = tehran(result.server);
              final today = DateTime.utc(now.year, now.month, now.day, 12);
              final selected = day ?? today;
              return Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  OutlinedButton.icon(
                    onPressed: () => pickDate(result, selected),
                    icon: const Icon(Icons.calendar_month),
                    label: Text(calendar(selected)),
                  ),
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      TextButton(
                        onPressed: selected.isAfter(today)
                            ? () => loadDay(
                                selected.subtract(const Duration(days: 1)),
                              )
                            : null,
                        child: const Text('روز قبل'),
                      ),
                      IconButton(
                        onPressed: loadDay,
                        tooltip: 'به‌روزرسانی',
                        icon: const Icon(Icons.refresh),
                      ),
                      TextButton(
                        onPressed: selected.difference(today).inDays < 180
                            ? () =>
                                  loadDay(selected.add(const Duration(days: 1)))
                            : null,
                        child: const Text('روز بعد'),
                      ),
                    ],
                  ),
                  if (result.slots.isEmpty)
                    const SectionCard(
                      child: Text('در این تاریخ نوبتی ثبت نشده است.'),
                    ),
                  for (final slot in result.slots)
                    SectionCard(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          Text(
                            '${clock(slot.starts)} تا ${clock(slot.ends)} · ${digits(slot.duration)} دقیقه',
                          ),
                          Text(
                            '${slotLabel(slot.status)} · ${money(slot.amount)}',
                          ),
                          if (slot.bookable)
                            Align(
                              alignment: AlignmentDirectional.centerEnd,
                              child: FilledButton.tonal(
                                onPressed: selecting == null
                                    ? () => select(court, slot)
                                    : null,
                                child: Text(
                                  selecting == slot.id
                                      ? 'در حال بررسی…'
                                      : 'انتخاب نوبت',
                                ),
                              ),
                            ),
                        ],
                      ),
                    ),
                ],
              );
            },
          ),
        ],
      ),
    ),
  );
}

class _Confirmation extends StatefulWidget {
  const _Confirmation(this.session, this.court, this.quote);
  final Session session;
  final Facility court;
  final Quote quote;
  @override
  State<_Confirmation> createState() => _ConfirmationState();
}

class _ConfirmationState extends State<_Confirmation> {
  final notes = TextEditingController();
  String? method;
  bool busy = false, refreshNeeded = false, uncertain = false;
  String? error;

  Iterable<String> get paymentMethods =>
      widget.quote.methods.where(const {'at_venue', 'demo', 'wallet'}.contains);

  @override
  void initState() {
    super.initState();
    method = paymentMethods.firstOrNull;
  }

  @override
  void dispose() {
    notes.dispose();
    super.dispose();
  }

  Future<void> confirm() async {
    if (!await requireAccount(context, widget.session) || !mounted) return;
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final booking = await widget.session.intents.send(
        widget.session.account!.id,
        draft: {
          'slot_id': widget.quote.slot,
          'quote': widget.quote.signed,
          'method': method,
          'notes': notes.text.trim(),
        },
      );
      if (mounted &&
          booking.method == 'wallet' &&
          booking.state == BookingState.confirmed) {
        await showPaymentOutcome(context, success: true);
      }
      if (mounted) {
        Navigator.of(context).pushReplacement(
          MaterialPageRoute(
            builder: (_) => BookingPage(widget.session, booking.id),
          ),
        );
      }
    } on ApiFailure catch (failure) {
      if (mounted) {
        setState(() {
          uncertain = failure.uncertain;
          refreshNeeded = failure.unavailable || failure.status == 400;
          error =
              failure.display +
              (uncertain ? '\nبرای پیگیری همین درخواست دوباره تلاش کنید.' : '');
        });
      }
    } catch (failure) {
      if (mounted) setState(() => error = errorText(failure));
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final quote = widget.quote;
    return Scaffold(
      appBar: AppBar(title: const Text('بازبینی رزرو')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          SectionCard(
            title: widget.court.name,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(calendar(quote.starts)),
                Text(
                  '${clock(quote.starts)} تا ${clock(quote.ends)} · ${digits(quote.duration)} دقیقه',
                ),
                Text(
                  money(quote.amount),
                  style: Theme.of(context).textTheme.titleLarge,
                ),
                Text('اعتبار قیمت تا ${clock(quote.expiry)}'),
                const Text('نوبت پس از ثبت موفق رزرو نگه داشته می‌شود.'),
              ],
            ),
          ),
          SectionCard(
            title: 'شرایط لغو',
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'مهلت لغو ${calendar(quote.cutoff)}، ${clock(quote.cutoff)}',
                ),
                for (final tier in quote.policy)
                  Text(
                    'حداقل ${digits(tier.hours)} ساعت قبل · بازپرداخت ${digits(tier.percent)}٪',
                  ),
              ],
            ),
          ),
          SectionCard(
            title: 'روش پرداخت',
            child: Column(
              children: [
                for (final value in paymentMethods)
                  ListTile(
                    selected: method == value,
                    enabled: !busy && !uncertain && !refreshNeeded,
                    leading: Icon(
                      method == value
                          ? Icons.radio_button_checked
                          : Icons.radio_button_off,
                    ),
                    title: Text(methodLabel(value)),
                    subtitle: value == 'wallet' && quote.walletBalance != null
                        ? Text('موجودی کیف پول: ${money(quote.walletBalance!)}')
                        : null,
                    onTap: () => setState(() => method = value),
                  ),
                TextField(
                  controller: notes,
                  enabled: !busy && !uncertain && !refreshNeeded,
                  maxLength: 250,
                  decoration: const InputDecoration(
                    labelText: 'یادداشت اختیاری',
                  ),
                ),
              ],
            ),
          ),
          if (error != null) SectionCard(child: Text(error!)),
          if (refreshNeeded)
            OutlinedButton(
              onPressed: () => Navigator.pop(context),
              child: const Text('به‌روزرسانی نوبت‌ها'),
            ),
          FilledButton(
            onPressed: busy || refreshNeeded || method == null ? null : confirm,
            child: Text(
              busy
                  ? 'در حال بررسی…'
                  : uncertain
                  ? 'پیگیری همین درخواست'
                  : 'ثبت رزرو',
            ),
          ),
        ],
      ),
    );
  }
}
