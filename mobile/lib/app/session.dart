import 'package:flutter/foundation.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import '../core/network/api.dart';
import '../models/data.dart';
import '../repositories/customer.dart';
import '../repositories/intents.dart';

class DeviceStore implements PrivateStore {
  const DeviceStore();
  static const _secure = FlutterSecureStorage(
    aOptions: AndroidOptions(encryptedSharedPreferences: true),
  );

  @override
  Future<String?> read(String key) => _secure.read(key: key);
  @override
  Future<void> write(String key, String value) =>
      _secure.write(key: key, value: value);
  @override
  Future<void> delete(String key) => _secure.delete(key: key);
}

class Session extends ChangeNotifier {
  Session(this.api, this.storage) : repo = CustomerRepository(api) {
    intents = BookingIntents(
      storage,
      lookup: repo.findIntent,
      submit: repo.createBooking,
    );
    api.onInvalidSession = expire;
  }

  final ApiClient api;
  final PrivateStore storage;
  final CustomerRepository repo;
  late final BookingIntents intents;
  Account? account;
  bool loading = true;
  String? restoreProblem;
  String? notice;

  Future<void> restore() async {
    loading = true;
    restoreProblem = null;
    notifyListeners();
    try {
      api.token = await storage.read('token');
      if (api.token != null) {
        final user = await repo.account();
        if (user.role != 'customer') {
          notice = 'این اپ برای حساب مشتری است.';
          await _clear();
        } else {
          account = user;
        }
      }
    } on ApiFailure catch (error) {
      if (!error.invalidSession) restoreProblem = error.display;
    } catch (_) {
      restoreProblem = 'بازیابی حساب ممکن نبود. دوباره تلاش کنید.';
    } finally {
      loading = false;
      notifyListeners();
    }
  }

  Future<void> login(String username, String password) async {
    final result = await api.request(
      'auth/login/',
      method: 'POST',
      body: {'username': username, 'password': password},
    );
    final user = Account.fromJson(Json.from(result['user'] as Map));
    final token = result['token'] as String;
    if (user.role != 'customer') {
      throw const ApiFailure(
        'forbidden',
        'این اپ برای حساب مشتری است. برای مدیریت از وب‌سایت استفاده کنید.',
        status: 403,
      );
    }
    await storage.write('token', token);
    api.token = token;
    account = user;
    restoreProblem = null;
    notice = null;
    notifyListeners();
  }

  Future<void> register(Json values) async {
    await api.request('auth/register/', method: 'POST', body: values);
  }

  Future<void> updateProfile(Json values) async {
    account = Account.fromJson(
      await api.request(
        'me/',
        method: 'PATCH',
        body: values,
        authenticated: true,
      ),
    );
    notifyListeners();
  }

  Future<void> changePassword(Json values) async {
    await api.request(
      'me/change-password/',
      method: 'POST',
      body: values,
      authenticated: true,
    );
    await expire();
  }

  Future<void> logout() async {
    await api.request('auth/logout/', method: 'POST', authenticated: true);
    await _clear();
  }

  Future<void> expire() async {
    notice = 'نشست حساب پایان یافته است. دوباره وارد شوید.';
    await _clear();
  }

  Future<void> _clear() async {
    api.token = null;
    account = null;
    await storage.delete('token');
    notifyListeners();
  }
}
