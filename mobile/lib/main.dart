// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:timezone/data/latest.dart' as tzdata;

import 'app/app.dart';
import 'app/session.dart';
import 'core/network/api.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  tzdata.initializeTimeZones();
  const base = String.fromEnvironment('API_BASE_URL');
  try {
    final session = Session(ApiClient(base), const DeviceStore());
    runApp(VarzeshYarApp(session: session));
  } on ApiFailure catch (error) {
    runApp(VarzeshYarApp(configurationError: error.message));
  }
}
