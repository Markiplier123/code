# Sub-Step Container Flattening Logic

This document describes the implementation of sub-step container flattening logic based on the patterns identified in `prompt.md`.

## Overview

The sub-step container flattening functionality addresses the structural issue where flow steps contain nested `sub_step` arrays that create dead links and complicate referencing. The solution promotes sub-steps to top-level steps while preserving all functionality.

## Problem Description

### Before (Problematic Structure)
```json
{
  "id": "12",
  "title": "",
  "sub_step": [
    {
      "sub_id": "12_A",
      "action": "read",
      "xmit": "22A00A",
      // ... other read step properties
    },
    {
      "sub_id": "12_B", 
      "action": "read",
      "xmit": "22A002",
      // ... other read step properties
    }
  ],
  "on_no_response": {
    "exit": true,
    "failure_message": "Write Suspension Height Values INVALID"
  }
}
```

### Issues with this structure:
1. **Dead Links**: Other steps reference `"12"` but the container itself has no executable action
2. **Poor Error Handling**: Single `on_no_response` covers multiple operations
3. **Complex Livedata Sourcing**: Livedata must reference the container `"12"` rather than specific read operations

## Solution Implementation

### 1. Container Flattening

The container step is removed and its sub-steps are promoted to top-level:

```json
{
  "id": "12_A",
  "action": "read",
  "xmit": "22A00A",
  "on_no_response": {
    "exit": true,
    "failure_message": "Write Suspension Height Values INVALID"
  }
  // ... other properties from sub_step
},
{
  "id": "12_B",
  "action": "read", 
  "xmit": "22A002",
  "on_no_response": {
    "exit": true,
    "failure_message": "Write Suspension Height Values INVALID"
  }
  // ... other properties from sub_step
}
```

### 2. Reference Updates

All references to the removed container are updated to point to the first promoted step:

```json
// Before
{
  "id": "16.1.1",
  "target": "12"  // Dead link
}

// After  
{
  "id": "16.1.1", 
  "target": "12_A"  // Points to executable step
}
```

### 3. Livedata Splitting

Livedata that references the container is split into source-specific blocks:

```json
// Before
{
  "id": "13",
  "action": "livedata",
  "livedata_show": [
    {
      "from": "12",  // Container reference
      "items": [
        // All 8 items mixed together
      ]
    }
  ]
}

// After
{
  "id": "13",
  "action": "livedata", 
  "livedata_show": [
    {
      "from": "12_A",  // Specific read step
      "items": [
        // 4 items from 12_A (adjusting status bits)
      ]
    },
    {
      "from": "12_B",  // Specific read step  
      "items": [
        // 4 items from 12_B (ride height sensors)
      ]
    }
  ]
}
```

## Implementation Details

### Core Method: `flatten_sub_step_containers()`

1. **Identifies containers**: Finds steps with `sub_step` arrays
2. **Generates IDs**: Uses existing `sub_id` or generates `{container_id}_{A,B,C...}`
3. **Promotes steps**: Copies sub-step data to top-level with proper `id`
4. **Inherits properties**: Applies container's `on_no_response` to each promoted step
5. **Updates references**: Rewires `target`, `goto` fields to point to first promoted step
6. **Splits livedata**: Groups items by `logical_id` matching and creates separate source blocks

### Reference Update Strategy

The algorithm updates these fields when they reference flattened containers:
- `if_true_goto`
- `if_false_goto` 
- `true_target`
- `false_target`
- `target`

### Livedata Item Grouping

Items are grouped by matching `logical_id` fields:
1. Create mapping of `logical_id` values to promoted step IDs
2. Assign each livedata item to appropriate promoted step based on `logical_id`
3. Fallback: assign unmatched items to first promoted step

## Benefits

### Structural Improvements
- **Eliminates dead links**: All references point to executable steps
- **Better error isolation**: Each read operation has its own `on_no_response`
- **Clearer execution flow**: Sequential execution `12_A → 12_B → 13 → ...`

### Livedata Improvements  
- **Explicit sourcing**: Clear indication of which read step provides each item
- **Grouped by functionality**: Related items (adjusting status vs. ride height) are grouped
- **Easier maintenance**: Changes to individual read steps don't affect unrelated items

## Usage

### Via FlowCleaner class
```python
from flow_analyzer import FlowCleaner

cleaner = FlowCleaner(json_data)
mutations = cleaner.flatten_sub_step_containers()
```

### Via standalone tool
```bash
python sub_step_adjuster.py input.json output.json
```

### Via enhanced flow analyzer
```python  
# Automatically applied as part of full refactoring
from flow_analyzer import load_and_refactor_json
load_and_refactor_json("input.json", "output.json")
```

## Validation

The implementation preserves:
- ✅ **Data integrity**: All `items`, `logical_id`, and command data unchanged
- ✅ **Execution order**: Maintains `12_A → 12_B` sequence  
- ✅ **Error handling**: Same failure messages, now per-operation
- ✅ **Livedata content**: Same 8 items shown, just better organized

## Example Files

- **Input**: `merged_flow_and_commands_adjusted_suspension.json`
- **Output**: `merged_flow_and_commands_adjusted_suspension_adjust.json`
- **Test Output**: Generated by running the tool

The implementation exactly matches the manual adjustments described in `prompt.md`.