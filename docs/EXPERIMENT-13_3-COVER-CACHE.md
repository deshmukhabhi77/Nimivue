# experiment-13.3-cover-cache

Baseline: device-tested Beta #19 (e78d55d1c7db2eceb8d95a08324df51eee118984).

Respect disk-cache write policy before promoting cached cover files or opening a new disk-cache editor, for anime and manga. No image quality, URL, cache key or dependency changes. Three new policy tests. Actual memory and poster speed require device profiling.

Independent review branch only. Do not merge or release until the signing gate is configured, changes are integrated one at a time, the full regression suite and device checks pass, and security/licensing requirements are satisfied. No CI build or measured performance claim yet. Production and main untouched.
