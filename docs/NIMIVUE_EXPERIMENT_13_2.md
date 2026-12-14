# Experiment 13.2 — Startup readiness

Baseline: device-tested Beta #17 (bd9ac124f3f8304a85adc657a71826e424fffef7).

The normal launcher action can return false from handleIntentAction without setting
the readiness flag. Previously this could keep the splash visible until the
five-second fallback timeout even after normal initial navigation had finished.

This experiment marks initial launch complete after the existing intent handling
and incognito reset complete, independently of whether a special intent was handled.
The minimum 500 ms splash, maximum five-second fallback, exit animation, migration
ordering, and shortcut handling remain intact. The splash timer uses Android
monotonic uptime instead of the adjustable wall clock.

Six new unit tests cover regular launch, shortcut launch, action ordering, error
propagation and the minimum/maximum timeout boundaries. The beta workflow requires
both the six prior Discovery regression tests and the six startup tests before APK
generation. No dependency, native library, signing or production changes.

This is a targeted startup correction, not a measured performance or RAM claim.
Actual startup time and memory require device profiling; no speculative memory
changes have been included. Test normal launches, shortcuts, incognito reset, and
updating/launching after migrations. Existing security and licensing findings
remain open; this is a maintainer beta, not production approval.
