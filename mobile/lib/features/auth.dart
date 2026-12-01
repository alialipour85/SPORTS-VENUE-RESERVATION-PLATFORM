// ignore: deprecated_member_use
import 'package:flutter/material.dart';

import '../app/session.dart';
import '../core/network/api.dart';
import '../core/presentation.dart';

class EntryPage extends StatefulWidget {
  const EntryPage(this.session, {super.key});
  final Session session;
  @override
  State<EntryPage> createState() => _EntryPageState();
}

class _EntryPageState extends State<EntryPage> {
  final username = TextEditingController();
  final password = TextEditingController();
  final confirmation = TextEditingController();
  bool register = false;
  bool busy = false;
  String? error;

  @override
  void dispose() {
    username.dispose();
    password.dispose();
    confirmation.dispose();
    super.dispose();
  }

  Future<void> submit() async {
    setState(() {
      busy = true;
      error = null;
    });
    try {
      if (register) {
        await widget.session.register({
          'username': username.text.trim(),
          'password': password.text,
          'password_confirm': confirmation.text,
        });
      }
      await widget.session.login(username.text.trim(), password.text);
      if (mounted) Navigator.of(context).pop(true);
    } catch (failure) {
      if (mounted) setState(() => error = errorText(failure));
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: Text(register ? 'ثبت‌نام' : 'ورود به ورزش‌یار')),
    body: ListView(
      padding: const EdgeInsets.all(20),
      children: [
        const Icon(Icons.sports_soccer, color: teal, size: 58),
        const SizedBox(height: 16),
        SectionCard(
          title: register ? 'ساخت حساب مشتری' : 'حساب مشتری',
          child: AutofillGroup(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                TextField(
                  controller: username,
                  textDirection: TextDirection.ltr,
                  autofillHints: const [AutofillHints.username],
                  decoration: const InputDecoration(labelText: 'نام کاربری'),
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: password,
                  obscureText: true,
                  textDirection: TextDirection.ltr,
                  autofillHints: [
                    register
                        ? AutofillHints.newPassword
                        : AutofillHints.password,
                  ],
                  decoration: const InputDecoration(labelText: 'گذرواژه'),
                ),
                if (register) ...[
                  const SizedBox(height: 12),
                  TextField(
                    controller: confirmation,
                    obscureText: true,
                    decoration: const InputDecoration(
                      labelText: 'تکرار گذرواژه',
                    ),
                  ),
                ],
                if (error != null)
                  Padding(
                    padding: const EdgeInsets.only(top: 12),
                    child: Text(
                      error!,
                      style: TextStyle(
                        color: Theme.of(context).colorScheme.error,
                      ),
                    ),
                  ),
                const SizedBox(height: 16),
                FilledButton(
                  onPressed: busy ? null : submit,
                  child: Text(
                    busy
                        ? 'در حال ارسال…'
                        : register
                        ? 'ثبت‌نام و ورود'
                        : 'ورود',
                  ),
                ),
                TextButton(
                  onPressed: busy
                      ? null
                      : () => setState(() {
                          register = !register;
                          error = null;
                        }),
                  child: Text(register ? 'حساب دارم' : 'ساخت حساب جدید'),
                ),
              ],
            ),
          ),
        ),
      ],
    ),
  );
}

Future<bool> requireAccount(BuildContext context, Session session) async {
  if (session.account != null) return true;
  final logged = await Navigator.of(
    context,
  ).push<bool>(MaterialPageRoute(builder: (_) => EntryPage(session)));
  return logged == true && session.account != null;
}

class EditAccountPage extends StatefulWidget {
  const EditAccountPage(this.session, {this.password = false, super.key});
  final Session session;
  final bool password;

  @override
  State<EditAccountPage> createState() => _EditAccountPageState();
}

class _EditAccountPageState extends State<EditAccountPage> {
  late final Map<String, (String, TextEditingController)> fields;
  bool waiting = false;
  String? error;

  @override
  void initState() {
    super.initState();
    final account = widget.session.account!;
    fields = widget.password
        ? {
            'old_password': ('گذرواژهٔ فعلی', TextEditingController()),
            'new_password': ('گذرواژهٔ جدید', TextEditingController()),
            'new_password_confirm': (
              'تکرار گذرواژهٔ جدید',
              TextEditingController(),
            ),
          }
        : {
            'first_name': ('نام', TextEditingController(text: account.first)),
            'last_name': (
              'نام خانوادگی',
              TextEditingController(text: account.last),
            ),
            'phone': ('تلفن', TextEditingController(text: account.phone)),
            'email': ('ایمیل', TextEditingController(text: account.email)),
          };
  }

  @override
  void dispose() {
    for (final field in fields.values) {
      field.$2.dispose();
    }
    super.dispose();
  }

  Future<void> save() async {
    setState(() {
      waiting = true;
      error = null;
    });
    try {
      final Json values = fields.map(
        (name, field) => MapEntry(name, field.$2.text),
      );
      if (widget.password) {
        await widget.session.changePassword(values);
      } else {
        await widget.session.updateProfile(values);
      }
      if (mounted) Navigator.of(context).pop();
    } catch (failure) {
      if (mounted) setState(() => error = errorText(failure));
    } finally {
      if (mounted) setState(() => waiting = false);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: Text(widget.password ? 'تغییر گذرواژه' : 'ویرایش حساب'),
    ),
    body: ListView(
      padding: const EdgeInsets.all(18),
      children: [
        for (final field in fields.entries)
          Padding(
            padding: const EdgeInsets.only(bottom: 12),
            child: TextField(
              controller: field.value.$2,
              obscureText: widget.password,
              textDirection:
                  widget.password || ['phone', 'email'].contains(field.key)
                  ? TextDirection.ltr
                  : null,
              keyboardType: switch (field.key) {
                'phone' => TextInputType.phone,
                'email' => TextInputType.emailAddress,
                _ => null,
              },
              decoration: InputDecoration(labelText: field.value.$1),
            ),
          ),
        if (error != null) Text(error!),
        FilledButton(
          onPressed: waiting ? null : save,
          child: Text(waiting ? 'در حال ذخیره…' : 'ذخیره'),
        ),
      ],
    ),
  );
}
