// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';

import '../core/presentation.dart';
import '../features/auth.dart';
import '../features/bookings.dart';
import '../features/discovery.dart';
import 'session.dart';

class VarzeshYarApp extends StatefulWidget {
  const VarzeshYarApp({this.session, this.configurationError, super.key});
  final Session? session;
  final String? configurationError;

  @override
  State<VarzeshYarApp> createState() => _VarzeshYarAppState();
}

class _VarzeshYarAppState extends State<VarzeshYarApp> {
  static const themeKey = 'appearance.theme';
  ThemeMode mode = ThemeMode.system;

  @override
  void initState() {
    super.initState();
    restoreTheme();
  }

  Future<void> restoreTheme() async {
    try {
      final saved = await widget.session?.storage.read(themeKey);
      if (!mounted || mode != ThemeMode.system) return;
      if (saved == 'light' || saved == 'dark') {
        setState(
          () => mode = saved == 'dark' ? ThemeMode.dark : ThemeMode.light,
        );
      }
    } catch (error) {
      debugPrint('Appearance preference could not be loaded.');
    }
  }

  Future<void> setTheme(bool dark) async {
    final selected = dark ? ThemeMode.dark : ThemeMode.light;
    setState(() => mode = selected);
    try {
      await widget.session?.storage.write(themeKey, selected.name);
    } catch (error) {
      debugPrint('Appearance preference could not be saved.');
    }
  }

  ThemeData appTheme(Brightness brightness) {
    final dark = brightness == Brightness.dark;
    final scheme = ColorScheme.fromSeed(
      brightness: brightness,
      seedColor: teal,
      primary: dark ? const Color(0xff77dbce) : teal,
      secondary: dark ? const Color(0xffaacaff) : blue,
    );
    final background = dark ? const Color(0xff101923) : const Color(0xfff3f7fa);
    final panel = dark ? const Color(0xff1a2734) : Colors.white;
    return ThemeData(
      useMaterial3: true,
      fontFamily: 'Vazirmatn',
      colorScheme: scheme,
      scaffoldBackgroundColor: background,
      appBarTheme: AppBarTheme(
        backgroundColor: background,
        foregroundColor: dark ? scheme.onSurface : navy,
      ),
      cardTheme: CardThemeData(
        elevation: 0,
        color: panel,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(19),
          side: BorderSide(
            color: dark ? scheme.outlineVariant : const Color(0xffe0e9f0),
          ),
        ),
      ),
      inputDecorationTheme: InputDecorationTheme(
        border: OutlineInputBorder(borderRadius: BorderRadius.circular(13)),
        filled: true,
        fillColor: panel,
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(minimumSize: const Size(44, 46)),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(minimumSize: const Size(44, 46)),
      ),
    );
  }

  @override
  Widget build(BuildContext context) => MaterialApp(
    debugShowCheckedModeBanner: false,
    title: 'ورزش‌یار',
    locale: const Locale('fa'),
    supportedLocales: const [Locale('fa')],
    // ignore: deprecated_member_use
    localizationsDelegates: GlobalMaterialLocalizations.delegates,
    theme: appTheme(Brightness.light),
    darkTheme: appTheme(Brightness.dark),
    themeMode: mode,
    home: widget.session == null
        ? Scaffold(
            body: Center(
              child: Padding(
                padding: const EdgeInsets.all(24),
                child: Text(
                  widget.configurationError ?? 'تنظیم اتصال لازم است.',
                  textAlign: TextAlign.center,
                ),
              ),
            ),
          )
        : HomeShell(widget.session!, onThemeChanged: setTheme),
  );
}

class HomeShell extends StatefulWidget {
  const HomeShell(this.session, {required this.onThemeChanged, super.key});
  final Session session;
  final ValueChanged<bool> onThemeChanged;
  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> {
  int tab = 0;
  bool loggingOut = false;

  @override
  void initState() {
    super.initState();
    widget.session.restore();
  }

  Future<void> logout() async {
    if (loggingOut) return;
    setState(() => loggingOut = true);
    try {
      await widget.session.logout();
    } catch (error) {
      if (mounted) showNotice(context, errorText(error));
    } finally {
      if (mounted) setState(() => loggingOut = false);
    }
  }

  Widget privateBody(Widget Function() body) => widget.session.account != null
      ? body()
      : Center(
          child: Padding(
            padding: const EdgeInsets.all(20),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(
                  tab == 2
                      ? Icons.bookmark_outline
                      : Icons.account_circle_outlined,
                  color: teal,
                  size: 52,
                ),
                const SizedBox(height: 12),
                Text(
                  widget.session.notice ??
                      'برای استفاده از این بخش وارد حساب مشتری شوید.',
                  textAlign: TextAlign.center,
                ),
                const SizedBox(height: 12),
                FilledButton(
                  onPressed: () => requireAccount(context, widget.session),
                  child: const Text('ورود یا ثبت‌نام'),
                ),
              ],
            ),
          ),
        );

  Widget account() {
    final user = widget.session.account!;
    final theme = Theme.of(context);
    final contact = [
      user.phone,
      user.email,
    ].where((value) => value.isNotEmpty).join(' · ');
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Container(
          padding: const EdgeInsets.all(22),
          decoration: BoxDecoration(
            gradient: const LinearGradient(
              colors: [Color(0xff14324f), Color(0xff075b59)],
              begin: AlignmentDirectional.topStart,
              end: AlignmentDirectional.bottomEnd,
            ),
            borderRadius: BorderRadius.circular(22),
          ),
          child: Row(
            children: [
              const CircleAvatar(radius: 26, child: Icon(Icons.person_outline)),
              const SizedBox(width: 14),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      user.name,
                      style: theme.textTheme.titleLarge?.copyWith(
                        color: Colors.white,
                      ),
                    ),
                    Text(
                      user.username,
                      style: theme.textTheme.bodyMedium?.copyWith(
                        color: const Color(0xffc2e9e4),
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 14),
        SectionCard(
          child: ListTile(
            contentPadding: EdgeInsets.zero,
            leading: CircleAvatar(
              child: Icon(
                Icons.account_balance_wallet_outlined,
                color: theme.colorScheme.primary,
              ),
            ),
            title: const Text('کیف پول'),
            subtitle: const Text('مشاهدهٔ موجودی به تومان'),
            trailing: const Icon(Icons.chevron_right),
            onTap: () => Navigator.of(context).push(
              MaterialPageRoute<void>(
                builder: (_) => _WalletPage(widget.session),
              ),
            ),
          ),
        ),
        SectionCard(
          title: 'تنظیمات حساب',
          child: Column(
            children: [
              ListTile(
                leading: const Icon(Icons.edit_outlined),
                title: const Text('ویرایش اطلاعات'),
                subtitle: Text(
                  contact.isEmpty ? 'نام و اطلاعات تماس' : contact,
                ),
                onTap: () => Navigator.push(
                  context,
                  MaterialPageRoute(
                    builder: (_) => EditAccountPage(widget.session),
                  ),
                ),
              ),
              ListTile(
                leading: const Icon(Icons.lock_outline),
                title: const Text('تغییر گذرواژه'),
                onTap: () => Navigator.push(
                  context,
                  MaterialPageRoute(
                    builder: (_) =>
                        EditAccountPage(widget.session, password: true),
                  ),
                ),
              ),
              ListTile(
                leading: const Icon(Icons.logout),
                title: Text(loggingOut ? 'در حال خروج…' : 'خروج از حساب'),
                onTap: loggingOut ? null : logout,
              ),
            ],
          ),
        ),
      ],
    );
  }

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: widget.session,
    builder: (context, _) {
      if (widget.session.loading) {
        return const Scaffold(body: Center(child: CircularProgressIndicator()));
      }
      final problem = widget.session.restoreProblem;
      if (problem != null) {
        return Scaffold(
          appBar: AppBar(title: const Text('ورزش‌یار')),
          body: Center(
            child: Padding(
              padding: const EdgeInsets.all(24),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Text(problem, textAlign: TextAlign.center),
                  OutlinedButton(
                    onPressed: widget.session.restore,
                    child: const Text('تلاش دوباره'),
                  ),
                  TextButton(
                    onPressed: () =>
                        setState(() => widget.session.restoreProblem = null),
                    child: const Text('مرور بدون ورود'),
                  ),
                ],
              ),
            ),
          ),
        );
      }
      return Scaffold(
        appBar: AppBar(
          leading: Icon(
            Icons.sports_soccer,
            color: Theme.of(context).colorScheme.primary,
          ),
          actions: [
            IconButton(
              tooltip: Theme.of(context).brightness == Brightness.dark
                  ? 'فعال‌کردن تم روشن'
                  : 'فعال‌کردن تم تاریک',
              onPressed: () => widget.onThemeChanged(
                Theme.of(context).brightness != Brightness.dark,
              ),
              icon: Icon(
                Theme.of(context).brightness == Brightness.dark
                    ? Icons.light_mode_outlined
                    : Icons.dark_mode_outlined,
              ),
            ),
          ],
          title: Text(
            const ['ورزش‌یار', 'جست‌وجو', 'رزروهای من', 'حساب من'][tab],
          ),
        ),
        body: switch (tab) {
          0 => Discovery(widget.session, key: const ValueKey('home')),
          1 => Discovery(
            widget.session,
            search: true,
            key: const ValueKey('search'),
          ),
          2 => privateBody(() => BookingList(widget.session)),
          _ => privateBody(account),
        },
        bottomNavigationBar: NavigationBar(
          selectedIndex: tab,
          onDestinationSelected: (value) => setState(() => tab = value),
          destinations: const [
            NavigationDestination(
              icon: Icon(Icons.home_outlined),
              selectedIcon: Icon(Icons.home),
              label: 'خانه',
            ),
            NavigationDestination(icon: Icon(Icons.search), label: 'جست‌وجو'),
            NavigationDestination(
              icon: Icon(Icons.calendar_month_outlined),
              label: 'رزروها',
            ),
            NavigationDestination(
              icon: Icon(Icons.person_outline),
              label: 'حساب',
            ),
          ],
        ),
      );
    },
  );
}

class _WalletPage extends StatefulWidget {
  const _WalletPage(this.session);
  final Session session;

  @override
  State<_WalletPage> createState() => _WalletPageState();
}

class _WalletPageState extends State<_WalletPage> {
  late Future<int?> balance = loadBalance();

  Future<int?> loadBalance() async {
    final account = await widget.session.repo.account();
    return account.walletBalance;
  }

  void refresh() => setState(() => balance = loadBalance());

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: const Text('کیف پول'),
      actions: [
        IconButton(
          onPressed: refresh,
          tooltip: 'به‌روزرسانی موجودی',
          icon: const Icon(Icons.refresh),
        ),
      ],
    ),
    body: AsyncPanel<int?>(
      future: balance,
      retry: refresh,
      builder: (amount) => ListView(
        padding: const EdgeInsets.all(16),
        children: [
          SectionCard(
            title: 'موجودی قابل استفاده',
            child: Text(
              amount == null ? 'موجودی در دسترس نیست.' : money(amount),
              style: Theme.of(context).textTheme.headlineSmall,
            ),
          ),
        ],
      ),
    ),
  );
}
