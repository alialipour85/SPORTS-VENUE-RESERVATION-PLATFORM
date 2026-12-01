# VarzeshYar Android customer app

Native Flutter UI. The app uses repository objects for API access and one session `ChangeNotifier`. Feature pages use local widget state. Prices, permissions, payment methods, cancellation policy and booking outcomes come from Django. Date selection sends Gregorian dates to the API and shows Jalali dates and Tehran time. Token and pending checkout data use Android encrypted storage. A pending intent is scoped by account and its original payload is reconciled before a new reservation.

The home app bar offers light and dark themes. The app follows the device appearance until a theme is selected, then remembers the choice on the device. Payment result dialogs use locally bundled animations after Django records a successful or failed payment attempt, with static icons when the device requests reduced motion.

## Test against Django

Unit tests run without a backend. To run the live client smoke test, provide an HTTP development origin, an approved test complex with one active facility, and a date with an enabled unoccupied slot at least 12 hours away. Use an isolated test database because the test registers an account and creates a reservation. With demo payments enabled and a second available slot, it also tests failure, retry and success without renewing the hold.

```powershell
$venueId = Read-Host 'Approved test complex UUID'
$bookingDay = Read-Host 'Test booking day (YYYY-MM-DD)'
flutter test test/backend_live_test.dart --dart-define=TEST_API_URL=http://127.0.0.1:8000 "--dart-define=TEST_VENUE_ID=$venueId" "--dart-define=TEST_BOOKING_DAY=$bookingDay"
```

## Build and verify

The demo APK was built with Flutter 3.50.1, Dart 3.14.0, JDK 17, Android SDK 36 (plus SDK 34 for the secure-storage plugin), and NDK 27.2.12479018. The application ID is `ir.varzeshyar.varzeshyar`, version `1.0.0+1`, with Android 7.0 (API 24) as the minimum.

From this directory:

```powershell
flutter pub get
flutter analyze
flutter test
flutter build apk --debug --dart-define=API_BASE_URL=http://127.0.0.1:8000
```

The debug-signed `build/app-demo-arm64.apk` supports `arm64-v8a` and was built with `--target-platform android-arm64`. The earlier `build/app-demo.apk` supports `armeabi-v7a` and `x86_64`.

Use `DJANGO_DEBUG=1`, `MOBILE_AUTH_ALLOW_HTTP=1` and optionally `BOOKING_DEMO_ENABLED=1` for a local backend. Keep Django running on port 8000.

### Physical Android device over USB

Enable USB debugging and authorize the development machine on the device. Set up reverse port forwarding and install the debug build:

```powershell
adb reverse tcp:8000 tcp:8000
adb install -r build/app-demo-arm64.apk
```

For a fresh build, use `build/app/outputs/flutter-apk/app-debug.apk`. Reverse forwarding must remain active when connecting over USB.

### Android emulator

Either use `adb reverse` as above or rebuild with `--dart-define=API_BASE_URL=http://10.0.2.2:8000`. For the second option, add `10.0.2.2` to `DJANGO_ALLOWED_HOSTS` and restart Django. Android allows cleartext only in the debug variant for the configured local hostnames. The app also enforces that restriction before opening a connection.

### Release signing

Use an HTTPS API origin and `flutter build apk --release --dart-define=API_BASE_URL=https://your-server.example`. Configure an external signing file at `android/key.properties` with `storeFile`, `storePassword`, `keyAlias`, and `keyPassword`. Keep the keystore outside the repository. Debug signing is used only for the demonstration artifact. Demo server operations are disabled in production.

References: [Flutter Android deployment](https://docs.flutter.dev/deployment/android), [secure storage](https://pub.dev/packages/flutter_secure_storage/versions/9.2.4), [Jalali date conversion](https://pub.dev/packages/shamsi_date/versions/1.1.1).
