#!/usr/bin/env python3

import json
from extract_command_data import match_logical_definition, scan_flow_for_variable_usage

# Load the JSON file
with open("../adjusted_suspension_adjust_split.json", "r") as f:
    json_data = json.load(f)

flow = json_data.get("flow", [])
logical_definitions = json_data.get("commands", {}).get("logical_definitions", [])

# Test the matching
item_name = "22A00A_7_0_0_1_leftFrontLevelAdjustingStatus"
xmit = "22A00A"

ld = match_logical_definition(item_name, xmit, logical_definitions)
print(f"Matched logical definition:")
print(f"  label: {ld.get('label') if ld else 'None'}")
print(f"  byte_index: {ld.get('byte_index') if ld else 'None'}")
print(f"  bit_index: {ld.get('bit_index') if ld else 'None'}")
print(f"  conversion.kind: {ld.get('conversion', {}).get('kind') if ld else 'None'}")

if ld:
    # Test store variable determination
    store_var = ld.get("store_as") or ld.get("store_var")
    print(f"  store_as from LD: {store_var}")

    if not store_var and ld.get("label"):
        import re

        camel_label = re.sub(r"[^a-zA-Z0-9]", "", ld.get("label"))
        camel_label = camel_label[0].lower() + camel_label[1:] if camel_label else ""
        store_var = "$" + camel_label if camel_label else None

    print(f"  computed store_var: {store_var}")

    # Manually check if this item appears in livedata steps
    print(f"\n=== MANUAL CHECK FOR LIVEDATA USAGE ===")
    for step in flow:
        action = step.get("action", "")
        if action == "livedata":
            print(f"Step {step.get('id')}: {action}")
            # Check if our item name appears anywhere in this step
            step_str = json.dumps(step).lower()
            if item_name.lower() in step_str:
                print(f"  -> Item {item_name} found in this livedata step!")

    # Test our variable scanning
    print(f"\n=== VARIABLE SCANNING TEST ===")
    print(f"Scanning for variable: {store_var}")
    usage_flags = scan_flow_for_variable_usage(flow, store_var)
    print(f"Usage flags: {usage_flags}")

    # Test scanning for a direct item name match
    print(f"\nScanning for item name directly: {item_name}")
    usage_flags_direct = scan_flow_for_variable_usage(flow, item_name)
    print(f"Usage flags (direct): {usage_flags_direct}")
