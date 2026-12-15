# Experiment 13.6 — Independent release checker

Device-tested baseline: Beta #19 (e78d55d1c7db2eceb8d95a08324df51eee118984).
Use the existing cancellable network await helper during release metadata retrieval, retain the bounded response and fixed official release-page URL, and test the version policy in five new cases. The checker remains manual; automatic download, signature verification and installation require a separate tested implementation and a permanent signing identity. No production update or release enabled. Independent review only; CI/device checks required.
