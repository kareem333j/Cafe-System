# 0019 — Ordered extra allowances

An item may opt into named, disjoint groups of ordinary extras in its branch edition. The branch sets explicit minimum, maximum and free unit counts and orders members. Allocate the free units in that displayed order per cup, including repeats, then use the existing integer delta per remaining unit. Changing the order changes the draft. The signed cart, server recalculation and frozen item JSON remain authoritative. No defaults are applied to existing products.

Request order is unstable across JSON serialization. Sorting by price would impose a business policy. Explicit priority requires extra editor work but remains reproducible. Per-item membership avoids cross-branch references at the cost of repeated setup. Roll back by republishing the prior edition before withdrawing support. Retain validation for historical editions and preserve recorded sales.
