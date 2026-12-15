# Experiment 13.5 — Extension reliability

Device-tested baseline: Beta #19 (e78d55d1c7db2eceb8d95a08324df51eee118984).
Anime and manga update checks are isolated: an ordinary error in one no longer skips the other, while coroutine cancellation remains effective. Three regression tests are included. No extension installation, source compatibility, security or native dependency changes. This independent review branch requires CI and device testing before integration. No distribution or production approval.
