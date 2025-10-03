#!/usr/bin/env python3

import json

# Load the JSON file to examine logical definitions
with open("../adjusted_suspension_adjust_split.json", "r") as f:
    json_data = json.load(f)

logical_definitions = json_data.get("commands", {}).get("logical_definitions", [])

print("=== LOGICAL DEFINITIONS FOR 22A00A ===")
target_xmit = "22A00A"
for i, ld in enumerate(logical_definitions):
    if ld.get("xmit") == target_xmit:
        print(f"LD {i}:")
        print(f"  xmit: {ld.get('xmit')}")
        print(f"  byte_index: {ld.get('byte_index')}")
        print(f"  bit_index: {ld.get('bit_index')}")
        print(f"  size_bits: {ld.get('size_bits')}")
        print(f"  label: {ld.get('label')}")
        print(f"  conversion.kind: {ld.get('conversion', {}).get('kind')}")
        print()

# Check the item name components
item_name = "22A00A_7_0_0_1_leftFrontLevelAdjustingStatus"
print(f"=== PARSING ITEM NAME: {item_name} ===")

from extract_command_data import parse_name_components

components = parse_name_components(item_name)
if components:
    print("Components:")
    for key, value in components.items():
        print(f"  {key}: {value}")
else:
    print("Failed to parse item name")
