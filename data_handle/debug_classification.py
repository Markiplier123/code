#!/usr/bin/env python3

import json
from extract_command_data import (
    iterate_all_livedata_names,
    scan_flow_for_variable_usage,
    classify_read_item,
)

# Load the JSON file
with open("../adjusted_suspension_adjust_split.json", "r") as f:
    json_data = json.load(f)

flow = json_data.get("flow", [])

# Find the specific steps we're interested in
step_12A = None
step_13 = None

for step in flow:
    if step.get("id") == "12_A":
        step_12A = step
    elif step.get("id") == "13":
        step_13 = step

if step_12A:
    print("=== STEP 12_A ===")
    print("Action:", step_12A.get("action"))
    names_12A = iterate_all_livedata_names(step_12A)
    print("Names found:", names_12A)

if step_13:
    print("\n=== STEP 13 ===")
    print("Action:", step_13.get("action"))
    names_13 = iterate_all_livedata_names(step_13)
    print("Names found:", names_13)

# Test variable usage detection
target_name = "22A00A_7_0_0_1_leftFrontLevelAdjustingStatus"
print(f"\n=== VARIABLE USAGE FOR {target_name} ===")

# Get the logical definition for this item
logical_definitions = json_data.get("commands", {}).get("logical_definitions", [])
ld = None
for logical_def in logical_definitions:
    if logical_def.get("xmit") == "22A00A" and logical_def.get("byte_index") == 7:
        ld = logical_def
        break

if ld:
    print("Found logical definition:", ld.get("label"))
    print("Conversion kind:", ld.get("conversion", {}).get("kind"))

    # Test store variable determination
    store_var = ld.get("store_as") or ld.get("store_var")
    if not store_var and ld.get("label"):
        import re

        camel_label = re.sub(r"[^a-zA-Z0-9]", "", ld.get("label"))
        camel_label = camel_label[0].lower() + camel_label[1:] if camel_label else ""
        store_var = "$" + camel_label if camel_label else None

    print("Store variable:", store_var)

    # Test usage detection
    usage_flags = scan_flow_for_variable_usage(flow, store_var)
    print("Usage flags:", usage_flags)

    # Test classification
    classification = classify_read_item(
        target_name, store_var, ld.get("conversion", {}), flow
    )
    print("Final classification:", classification)
else:
    print("No logical definition found for this item")
