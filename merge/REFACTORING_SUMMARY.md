# Merge.py Enhancement Summary

## What Was Added

I've enhanced the `merge.py` script with UI flow refactoring capabilities to make the merged JSON simpler and more maintainable, matching the structure in `merged_flow_and_commands_adjusted_cabin.json`.

## Key Changes

### 1. New Command-Line Flag

```bash
--refactor    Apply UI flow refactoring: split variables and simplify substring conditions
```

### 2. Three New Functions

#### `refactor_store_as_variables(flow)`
- Analyzes the flow to identify variables that store multiple bytes
- Creates a mapping: `{original_var: {byte_index: new_var_name}}`
- Example: `{'CabinHeaterStatus': {3: 'CabinHeaterStatus1', 4: 'CabinHeaterStatus2', 5: 'CabinHeaterStatus3'}}`

#### `apply_variable_splitting(flow, var_mapping)`
- Updates `store_as` fields to use numbered variables
- Changes: `"CabinHeaterStatus"` → `"CabinHeaterStatus1,CabinHeaterStatus2,CabinHeaterStatus3"`
- Updates individual items with their specific variable name

#### `simplify_substring_conditions(flow, var_mapping)`
- Replaces substring operations with direct variable comparisons
- Changes: `"$CabinHeaterStatus.substring(8,10) == '03'"` → `"$CabinHeaterStatus2 == '03'"`
- Uses formula: `byte_index = 3 + ((substring_start - 6) / 2)`

### 3. Enhanced Pipeline

The `merge_and_adjust()` function now accepts a `refactor` parameter that triggers the three-phase refactoring:

```python
def merge_and_adjust(flow_path, commands_path, out_path, refactor=False):
    # ... existing merge logic ...
    
    if refactor:
        # Phase 1: Analyze
        var_mapping = refactor_store_as_variables(merged["flow"])
        
        # Phase 2: Split
        apply_variable_splitting(merged["flow"], var_mapping)
        
        # Phase 3: Simplify
        simplify_substring_conditions(merged["flow"], var_mapping)
```

## Usage Examples

### Before (Normal Merge)

```bash
python merge\merge.py --flow ui.json --commands cmd.json --out output.json
```

**Result:**
```json
{
  "store_as": "CabinHeaterStatus, noResp",
  "items": [
    {"byte": 3, "store_as": "CabinHeaterStatus"},
    {"byte": 4, "store_as": "CabinHeaterStatus"}
  ]
},
{
  "condition": "$CabinHeaterStatus.substring(8,10) == '03'"
}
```

### After (With Refactoring)

```bash
python merge\merge.py --flow ui.json --commands cmd.json --out output.json --refactor
```

**Result:**
```json
{
  "store_as": "CabinHeaterStatus1,CabinHeaterStatus2, noResp",
  "items": [
    {"byte": 3, "store_as": "CabinHeaterStatus1"},
    {"byte": 4, "store_as": "CabinHeaterStatus2"}
  ]
},
{
  "condition": "$CabinHeaterStatus2 == '03'"
}
```

## Benefits

| Aspect | Without Refactor | With Refactor |
|--------|-----------------|---------------|
| **Variable Names** | `CabinHeaterStatus` (ambiguous) | `CabinHeaterStatus1`, `CabinHeaterStatus2` (specific) |
| **Conditions** | `substring(8,10) == '03'` | `$var2 == '03'` |
| **Maintainability** | Hard to modify | Easy to modify |
| **Readability** | Requires calculation | Self-documenting |
| **Type Safety** | String manipulation | Direct comparison |

## Test Results

I created a test demonstrating the feature:

```
Test files created:
  Flow: test_data/test_flow.json
  Commands: test_data/test_commands.json

Applying UI flow refactoring...
  Found 1 variables to split: ['CabinHeaterStatus']
  Applied variable splitting to store_as fields
  Simplified substring conditions
Done.
```

Comparison shows:
- ✅ Variables split correctly: `CabinHeaterStatus` → `CabinHeaterStatus1,2,3`
- ✅ Conditions simplified: `substring(8,10)` → direct variable
- ✅ Individual items get unique `store_as` values

## Files Modified

1. **`merge/merge.py`** - Added refactoring logic (3 new functions, enhanced pipeline)
2. **`merge/REFACTORING_GUIDE.md`** - Comprehensive documentation
3. **`test_refactor.py`** - Test demonstration script

## How It Works

### Variable Splitting Logic

```python
# Detects patterns like:
store_as = "CabinHeaterStatus, noResp, negResp"
items = [
    {"byte": 3, "store_as": "CabinHeaterStatus"},
    {"byte": 4, "store_as": "CabinHeaterStatus"},
    {"byte": 5, "store_as": "CabinHeaterStatus"}
]

# Transforms to:
store_as = "CabinHeaterStatus1,CabinHeaterStatus2,CabinHeaterStatus3, noResp, negResp"
items = [
    {"byte": 3, "store_as": "CabinHeaterStatus1"},
    {"byte": 4, "store_as": "CabinHeaterStatus2"},
    {"byte": 5, "store_as": "CabinHeaterStatus3"}
]
```

### Condition Simplification Logic

```python
# Maps substring positions to byte indices:
substring(6,8)   → byte 3 → Variable1
substring(8,10)  → byte 4 → Variable2
substring(10,12) → byte 5 → Variable3

# Example:
"$CabinHeaterStatus.substring(8,10) == '03'"
# byte_index = 3 + ((8 - 6) / 2) = 4
# Variable at byte 4 is CabinHeaterStatus2
→ "$CabinHeaterStatus2 == '03'"
```

## Backward Compatibility

- ✅ The `--refactor` flag is **optional** - existing workflows unchanged
- ✅ Without the flag, behavior is identical to before
- ✅ Refactoring preserves all logic, just changes representation
- ✅ System variables (`noResp`, `negResp`, `negRespCode`) are never split

## Next Steps

To use this feature:

1. **Run with refactoring:**
   ```bash
   python merge\merge.py --flow your_flow.json --commands your_commands.json --out output.json --refactor
   ```

2. **Compare outputs:**
   ```bash
   # Without refactoring
   python merge\merge.py --flow flow.json --commands cmd.json --out normal.json
   
   # With refactoring
   python merge\merge.py --flow flow.json --commands cmd.json --out refactored.json --refactor
   
   # Compare
   code -d normal.json refactored.json
   ```

3. **Read the guide:**
   See `merge/REFACTORING_GUIDE.md` for detailed documentation and examples

## Questions?

The refactoring feature is now ready to use! Try it with your real data files to see the simplified UI flow structure.
