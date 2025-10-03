# Merge.py Refactoring Feature Guide

## Overview

The `merge.py` script now includes an optional `--refactor` flag that simplifies the UI flow JSON by:

1. **Splitting multi-byte variables** into numbered variables
2. **Simplifying substring conditions** to direct variable comparisons
3. **Making flows more readable and maintainable**

## Usage

### Basic Merge (No Refactoring)
```bash
python merge\merge.py --flow flow.json --commands commands.json --out output.json
```

### Merge with Refactoring
```bash
python merge\merge.py --flow flow.json --commands commands.json --out output.json --refactor
```

## What Does Refactoring Do?

### 1. Variable Splitting

When a single variable stores multiple bytes of data, the refactoring splits it into numbered variables.

**Before:**
```json
{
  "store_as": "CabinHeaterStatus, noResp, negRespCode, negResp",
  "items": [
    {
      "name": "22B526_3_1_0_0_numberOfResets",
      "byte": 3,
      "store_as": "CabinHeaterStatus"
    },
    {
      "name": "22B526_4_1_0_0_heaterStatus",
      "byte": 4,
      "store_as": "CabinHeaterStatus"
    },
    {
      "name": "22B526_5_0_0_8_statusBits",
      "byte": 5,
      "store_as": "CabinHeaterStatus"
    }
  ]
}
```

**After:**
```json
{
  "store_as": "CabinHeaterStatus1,CabinHeaterStatus2,CabinHeaterStatus3, noResp, negRespCode, negResp",
  "items": [
    {
      "name": "22B526_3_1_0_0_numberOfResets",
      "byte": 3,
      "store_as": "CabinHeaterStatus1"
    },
    {
      "name": "22B526_4_1_0_0_heaterStatus",
      "byte": 4,
      "store_as": "CabinHeaterStatus2"
    },
    {
      "name": "22B526_5_0_0_8_statusBits",
      "byte": 5,
      "store_as": "CabinHeaterStatus3"
    }
  ]
}
```

### 2. Condition Simplification

Substring operations are replaced with direct variable comparisons.

**Before:**
```json
{
  "action": "branch",
  "condition": "$CabinHeaterStatus.substring(8,10) == '03'"
}
```

**After:**
```json
{
  "action": "branch",
  "condition": "$CabinHeaterStatus2 == '03'"
}
```

## Substring Position Mapping

The refactoring uses this mapping to convert substring positions to byte indices:

| Substring Range | Byte Index | Variable Suffix |
|----------------|------------|-----------------|
| substring(6,8)  | 3          | Variable1       |
| substring(8,10) | 4          | Variable2       |
| substring(10,12)| 5          | Variable3       |
| substring(12,14)| 6          | Variable4       |

**Formula:** `byte_index = 3 + ((start_pos - 6) / 2)`

## Benefits

### ✅ **Improved Readability**
- Direct variable comparisons are clearer than substring operations
- Each byte of data has its own named variable

### ✅ **Easier Maintenance**
- Changes to data structure don't require updating substring indices
- Variable names are self-documenting

### ✅ **Better Type Safety**
- Each variable can be properly typed
- Reduces string manipulation errors

### ✅ **Simplified Logic**
- No need for substring calculations
- Conditions are straightforward boolean expressions

## Example: Real-World Usage

### Input Files

**flow.json:**
```json
{
  "flow": [
    {
      "id": "12.2.1",
      "action": "read",
      "store_as": "CabinHeaterStatus, noResp",
      "xmit": "22B526",
      "items": [
        {"byte": 3, "bit": 0, "store_as": "CabinHeaterStatus"},
        {"byte": 4, "bit": 0, "store_as": "CabinHeaterStatus"},
        {"byte": 5, "bit": 0, "store_as": "CabinHeaterStatus"}
      ]
    },
    {
      "id": "13",
      "action": "branch",
      "condition": "$CabinHeaterStatus.substring(8,10) == '03'"
    }
  ]
}
```

**commands.json:**
```json
{
  "logical_definitions": [
    {
      "xmit": "22B526",
      "label": "Number of Resets",
      "byte_index": 3,
      "size_bytes": 1
    },
    {
      "xmit": "22B526",
      "label": "Heater Status",
      "byte_index": 4,
      "size_bytes": 1
    },
    {
      "xmit": "22B526",
      "label": "Status Bits",
      "byte_index": 5,
      "size_bits": 8
    }
  ]
}
```

### Command

```bash
python merge\merge.py --flow flow.json --commands commands.json --out output.json --refactor
```

### Output

```json
{
  "flow": [
    {
      "id": "12.2.1",
      "action": "read",
      "store_as": "CabinHeaterStatus1,CabinHeaterStatus2,CabinHeaterStatus3, noResp",
      "xmit": "22B526",
      "items": [
        {
          "name": "22B526_3_1_0_0_numberOfResets",
          "byte": 3,
          "bit": 0,
          "store_as": "CabinHeaterStatus1"
        },
        {
          "name": "22B526_4_1_0_0_heaterStatus",
          "byte": 4,
          "bit": 0,
          "store_as": "CabinHeaterStatus2"
        },
        {
          "name": "22B526_5_0_0_8_statusBits",
          "byte": 5,
          "bit": 0,
          "store_as": "CabinHeaterStatus3"
        }
      ]
    },
    {
      "id": "13",
      "action": "branch",
      "condition": "$CabinHeaterStatus2 == '03'"
    }
  ]
}
```

## Testing

Run the test script to see a demonstration:

```bash
python test_refactor.py
```

This creates sample files and shows the comparison between normal and refactored outputs.

## When to Use Refactoring

### ✅ Use `--refactor` when:
- Building UI flows for display/interaction
- Variables store multiple bytes that need individual access
- Substring conditions are hard to understand
- You want cleaner, more maintainable code

### ❌ Don't use `--refactor` when:
- You need the original variable structure preserved
- Downstream systems expect substring operations
- You're debugging the original specification
- Backward compatibility is critical

## Implementation Details

The refactoring process has three phases:

1. **Analysis Phase**: Scans the flow to identify variables that store multiple bytes
2. **Splitting Phase**: Renames variables and updates `store_as` fields
3. **Simplification Phase**: Replaces substring conditions with direct comparisons

All phases preserve the original logic while improving readability.

## Notes

- The refactoring is **non-destructive** - it creates new variable names rather than removing the old ones
- `livedata_show` items preserve `rows_hint` with original substring operations for reference
- Variables like `noResp`, `negResp`, `negRespCode` are never split (they're system variables)
- The feature works with both regular steps and sub_steps

## Troubleshooting

### Problem: Variables not splitting

**Check:** Does the step have multiple items with the same `store_as` value?

### Problem: Conditions not simplifying

**Check:** Are the substring positions using the standard format `substring(6,8)`, `substring(8,10)`, etc.?

### Problem: Wrong variable mapping

**Check:** Are byte indices in the command definitions correct (3, 4, 5...)?

## Version History

- **v1.0** (2025-10-02): Initial refactoring feature
  - Variable splitting
  - Substring condition simplification
  - CLI flag `--refactor`
