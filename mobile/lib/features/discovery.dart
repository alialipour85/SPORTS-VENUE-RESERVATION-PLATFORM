// ignore: deprecated_member_use
import 'package:flutter/material.dart';

import '../app/session.dart';
import '../core/presentation.dart';
import '../models/data.dart';
import 'schedule.dart';

class Discovery extends StatefulWidget {
  const Discovery(this.session, {this.search = false, super.key});
  final Session session;
  final bool search;
  @override
  State<Discovery> createState() => _DiscoveryState();
}

class _DiscoveryState extends State<Discovery> {
  final inputs = <String, TextEditingController>{};
  late Future<ApiPage<Venue>> future;
  Map<String, String> filters = const {};
  int page = 1;
  static const labels = {
    'q': 'نام مجموعه یا ورزش',
    'city': 'شهر',
    'sport': 'رشتهٔ ورزشی',
    'amenity': 'امکانات',
    'max_price': 'سقف قیمت (تومان)',
  };

  @override
  void initState() {
    super.initState();
    for (final key in labels.keys) {
      inputs[key] = TextEditingController();
    }
    future = widget.session.repo.discover(1, filters);
  }

  @override
  void dispose() {
    for (final controller in inputs.values) {
      controller.dispose();
    }
    super.dispose();
  }

  void load([int? next]) {
    setState(() {
      page = next ?? page;
      future = widget.session.repo.discover(page, filters);
    });
  }

  void search() {
    final values = inputs.map((key, value) => MapEntry(key, value.text.trim()))
      ..removeWhere((_, value) => value.isEmpty);
    if (values.containsKey('max_price')) {
      final numeric = ascii(
        values['max_price']!,
      ).replaceAll(RegExp('[,٬]'), '');
      if (!RegExp(r'^\d{1,18}$').hasMatch(numeric)) {
        showNotice(context, 'سقف قیمت را به صورت عدد صحیح به تومان وارد کنید.');
        return;
      }
      values['max_price'] = numeric;
    }
    filters = values;
    load(1);
  }

  Widget heading() => widget.search
      ? SectionCard(
          title: 'جست‌وجوی مجموعه‌ها',
          child: Column(
            children: [
              for (final entry in labels.entries)
                Padding(
                  padding: const EdgeInsets.only(bottom: 9),
                  child: TextField(
                    controller: inputs[entry.key],
                    textInputAction: TextInputAction.search,
                    onSubmitted: (_) => search(),
                    keyboardType: entry.key == 'max_price'
                        ? TextInputType.number
                        : TextInputType.text,
                    decoration: InputDecoration(labelText: entry.value),
                  ),
                ),
              Row(
                children: [
                  FilledButton.icon(
                    onPressed: search,
                    icon: const Icon(Icons.search),
                    label: const Text('جست‌وجو'),
                  ),
                  TextButton(
                    onPressed: () {
                      for (final input in inputs.values) {
                        input.clear();
                      }
                      search();
                    },
                    child: const Text('پاک کردن'),
                  ),
                ],
              ),
            ],
          ),
        )
      : ClipRRect(
          borderRadius: BorderRadius.circular(24),
          child: SizedBox(
            height: 196,
            child: Stack(
              fit: StackFit.expand,
              children: [
                Image.asset(
                  'assets/court.webp',
                  fit: BoxFit.cover,
                  excludeFromSemantics: true,
                ),
                const DecoratedBox(
                  decoration: BoxDecoration(
                    gradient: LinearGradient(
                      begin: Alignment.bottomCenter,
                      end: Alignment.topCenter,
                      colors: [Color(0xee142f49), Color(0x04142f49)],
                    ),
                  ),
                ),
                const Align(
                  alignment: AlignmentDirectional.bottomStart,
                  child: Padding(
                    padding: EdgeInsets.all(18),
                    child: Text(
                      'زمین بازی‌ات را رزرو کن',
                      style: TextStyle(
                        color: Colors.white,
                        fontSize: 22,
                        fontWeight: FontWeight.w800,
                      ),
                    ),
                  ),
                ),
              ],
            ),
          ),
        );

  @override
  Widget build(BuildContext context) => Column(
    children: [
      Expanded(
        child: AsyncPanel<ApiPage<Venue>>(
          future: future,
          retry: load,
          builder: (result) => RefreshIndicator(
            onRefresh: () async {
              load();
              try {
                await future;
              } catch (_) {}
            },
            child: ListView(
              physics: const AlwaysScrollableScrollPhysics(),
              padding: const EdgeInsets.all(16),
              children: [
                heading(),
                const SizedBox(height: 16),
                if (!widget.search)
                  Text(
                    'مجموعه‌های ورزشی',
                    style: Theme.of(context).textTheme.titleLarge,
                  ),
                if (result.items.isEmpty)
                  const SectionCard(
                    child: Text('مجموعه‌ای مطابق جست‌وجو پیدا نشد.'),
                  ),
                for (final venue in result.items)
                  _VenueCard(venue, session: widget.session),
                if (page > 1 || result.hasNext)
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      TextButton(
                        onPressed: page > 1 ? () => load(page - 1) : null,
                        child: const Text('صفحهٔ قبل'),
                      ),
                      Text(digits(page)),
                      TextButton(
                        onPressed: result.hasNext ? () => load(page + 1) : null,
                        child: const Text('صفحهٔ بعد'),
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

class _VenueCard extends StatelessWidget {
  const _VenueCard(this.venue, {required this.session});
  final Venue venue;
  final Session session;
  @override
  Widget build(BuildContext context) {
    final image = venue.images.firstOrNull;
    return Card(
      clipBehavior: Clip.antiAlias,
      margin: const EdgeInsets.only(top: 10, bottom: 8),
      child: InkWell(
        onTap: () => Navigator.of(
          context,
        ).push(MaterialPageRoute(builder: (_) => VenuePage(session, venue.id))),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            RemotePhoto(
              url: session.api.imageUrl(image?.url),
              alt: image?.alt ?? venue.name,
            ),
            Padding(
              padding: const EdgeInsets.all(12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    venue.name,
                    style: Theme.of(context).textTheme.titleMedium,
                  ),
                  Text(
                    [
                      venue.city,
                      venue.area,
                    ].where((text) => text.isNotEmpty).join('، '),
                  ),
                  Text(
                    venue.startingPrice == null
                        ? 'ساعت آزاد ثبت نشده'
                        : 'از ${money(venue.startingPrice!)}',
                  ),
                  if (venue.reviews > 0)
                    Text(
                      '★ ${digits(venue.rating!.toStringAsFixed(1))} · ${digits(venue.reviews)} نظر',
                    ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class VenuePage extends StatefulWidget {
  const VenuePage(this.session, this.id, {super.key});
  final Session session;
  final String id;
  @override
  State<VenuePage> createState() => _VenuePageState();
}

class _VenuePageState extends State<VenuePage> {
  late Future<Venue> future;
  @override
  void initState() {
    super.initState();
    future = widget.session.repo.venue(widget.id);
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('مجموعهٔ ورزشی')),
    body: AsyncPanel<Venue>(
      future: future,
      retry: () =>
          setState(() => future = widget.session.repo.venue(widget.id)),
      builder: (venue) => ListView(
        padding: const EdgeInsets.all(16),
        children: [
          if (venue.images.isNotEmpty)
            ClipRRect(
              borderRadius: BorderRadius.circular(22),
              child: RemotePhoto(
                url: widget.session.api.imageUrl(venue.images.first.url),
                alt: venue.images.first.alt,
              ),
            ),
          const SizedBox(height: 12),
          SectionCard(
            title: venue.name,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  [
                    venue.city,
                    venue.area,
                    venue.address,
                  ].where((s) => s.isNotEmpty).join('، '),
                ),
                if (venue.phone.isNotEmpty) Text('تلفن: ${venue.phone}'),
                if (venue.description.isNotEmpty) Text(venue.description),
                if (venue.rules.isNotEmpty) Text(venue.rules),
              ],
            ),
          ),
          Text(
            'فضاهای قابل رزرو',
            style: Theme.of(context).textTheme.titleLarge,
          ),
          if (venue.facilities.isEmpty)
            const SectionCard(
              child: Text('فضای فعالی برای این مجموعه موجود نیست.'),
            ),
          for (final court in venue.facilities)
            Card(
              child: ListTile(
                leading: const Icon(Icons.sports_tennis, color: teal),
                title: Text(court.name),
                subtitle: Text(court.sports.join('، ')),
                trailing: const Icon(Icons.chevron_left),
                onTap: () => Navigator.of(context).push(
                  MaterialPageRoute(
                    builder: (_) =>
                        FacilityPage(widget.session, court.id, venue),
                  ),
                ),
              ),
            ),
          TextButton.icon(
            onPressed: () => Navigator.of(context).push(
              MaterialPageRoute(
                builder: (_) => _ReviewList(widget.session, venue.id),
              ),
            ),
            icon: const Icon(Icons.star_outline),
            label: const Text('نظرهای تأییدشده'),
          ),
        ],
      ),
    ),
  );
}

class _ReviewList extends StatefulWidget {
  const _ReviewList(this.session, this.id);
  final Session session;
  final String id;
  @override
  State<_ReviewList> createState() => _ReviewListState();
}

class _ReviewListState extends State<_ReviewList> {
  late Future<ApiPage<Review>> future;
  int page = 1;
  @override
  void initState() {
    super.initState();
    future = widget.session.repo.venueReviews(widget.id, page);
  }

  void load(int next) => setState(() {
    page = next;
    future = widget.session.repo.venueReviews(widget.id, page);
  });

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('نظرهای تأییدشده')),
    body: AsyncPanel<ApiPage<Review>>(
      future: future,
      retry: () => load(page),
      builder: (result) => ListView(
        padding: const EdgeInsets.all(16),
        children: [
          if (result.items.isEmpty) const Text('هنوز نظری منتشر نشده است.'),
          for (final review in result.items)
            SectionCard(
              title: 'امتیاز ${digits(review.rating)} از ۵',
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(review.comment),
                  if (review.reply.isNotEmpty)
                    Text('پاسخ مجموعه: ${review.reply}'),
                ],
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
                TextButton(
                  onPressed: result.hasNext ? () => load(page + 1) : null,
                  child: const Text('بعدی'),
                ),
              ],
            ),
        ],
      ),
    ),
  );
}
