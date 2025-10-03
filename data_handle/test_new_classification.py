#!/usr/bin/env python3

import json
from extract_command_data import match_logical_definition, classify_read_item

# Load the JSON file
with open("../adjusted_suspension_adjust_split.json", "r") as f:
    json_data = json.load(f)

flow = json_data.get("flow", [])
logical_definitions = json_data.get("commands", {}).get("logical_definitions", [])

# Test the classification with the updated logic
item_name = "22A00A_7_0_0_1_leftFrontLevelAdjustingStatus"
xmit = "22A00A"

ld = match_logical_definition(item_name, xmit, logical_definitions)
if ld:
    # Get store variable
    store_var = ld.get("store_as") or ld.get("store_var")
    if not store_var and ld.get("label"):
        import re

        camel_label = re.sub(r"[^a-zA-Z0-9]", "", ld.get("label"))
        camel_label = camel_label[0].lower() + camel_label[1:] if camel_label else ""
        store_var = "$" + camel_label if camel_label else None

    print(f"Testing classification for: {item_name}")
    print(f"Store variable: {store_var}")
    print(f"Conversion kind: {ld.get('conversion', {}).get('kind')}")

    # Test the new classification function
    classification = classify_read_item(
        item_name, store_var, ld.get("conversion", {}), flow
    )
    print(f"New classification: {classification}")
else:
    print("No logical definition found")
