# Known limitations

- The bundle is ARM64 and debug-signed. The local API build needs an authorized ADB connection to the machine serving Django. A distributable installation needs an HTTPS API origin and independent release signing.
- Online payments, refunds and top-ups are simulated. No live gateway, banking connection or settlement is configured. Wallet amounts are internal ledger credit.
- The native app is for customers. Manager and platform administration workflows use the website. Wallet charging and administrative adjustments are available on the website.
- PostgreSQL is required for slot exclusion and the tested concurrency semantics. SQLite cannot provide the verified constraints or locking model.
- Authentication throttles are application-level controls. A production deployment still needs host-level abuse controls, logging, backups, monitoring and separate production media serving.
- The audit build produced an Android NDK version advisory from the dependency plugins. The debug APK did build and verify with the installed NDK 27.2. Production signing and a production-hosted API were outside this delivery.
