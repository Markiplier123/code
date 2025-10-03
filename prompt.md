Here’s the focused diff for **xmit `3339`** and the reason it changed.

# What changed (3339 only)

* In `extracted_data_qualifier.json` there is **one new field** on the 3339 item:

  * `"qualifier": { "kind": "qualifier", "id": 5795, "pattern": "(21EA.7.3.Variable Valve Timing Equipped [0.1] = True AND 21EA.12.0.Exhaust Cam 1 Equipped [0.1] = True)" }`
* Everything else for 3339 (identifier `$39`, label “VVT Exhaust Phaser 1 Routine”, `byte_index: 2`, `size_bytes: 1`, **NGC Routine Status** table, etc.) is unchanged between the two JSONs.

I put a tiny diff table and the qualifier row I found into the side panel:

* **Fields added in qualifier JSON for xmit 3339**
* **Qualifiers row for QualSet ID 5795** (shows the exact pattern)

# Why it changed

Your “qualifier-aware” build scans the Excel **Qualifiers** sheet and, when a pattern references a signal needed to gate a routine/flow, it **attaches that pattern as a `qualifier` object** on the affected xmit.

* In the Excel file `21eti_KWP_PCM-44-D4-005.xlsx` → **Qualifiers** sheet, the row with **QualSet ID = 5795** contains this rule:

  > `(21EA.7.3.Variable Valve Timing Equipped [0.1] = True AND 21EA.12.0.Exhaust Cam 1 Equipped [0.1] = True)`

* That rule says: only if the vehicle has **VVT** and **Exhaust Cam 1** equipped should this branch be considered.

* Since xmit **3339** (“VVT Exhaust Phaser 1 Routine”) is exactly that routine, your pipeline links **QualSet ID 5795** to 3339 and adds the `qualifier` block (so downstream logic/UI can gate availability on those 21EA feature bits).


# TL;DR
