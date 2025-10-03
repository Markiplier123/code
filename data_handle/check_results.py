#!/usr/bin/env python3

import json

with open("extracted_command_data.json", "r") as f:
    data = json.load(f)

print(f"Total rows: {len(data)}")

# Count labels
label_counts = {}
for row in data:
    label = row.get("Label", "unknown")
    label_counts[label] = label_counts.get(label, 0) + 1

print("\nLabel distribution:")
for label, count in sorted(label_counts.items()):
    print(f"  {label}: {count}")

# Check NON_DEC entries for correct formula assignment
print("\nNON_DEC entries:")
for row in data:
    label = row.get("Label", "")
    if label.startswith("read_NON_DEC"):
        print(f"\nLabel: {label}")
        print(f'  Message Name: {row.get("Message_Name", "null")}')
        print(f'  Formula ID: {row.get("Res_Formula_ID", "null")}')
        print(f'  Formula: {row.get("Res_Formula", "null")}')
        print(f'  Item Name: {row.get("Item_Name(LiveData)", "null")}')

# Check DEC entries
print("\nDEC entries:")
for row in data:
    label = row.get("Label", "")
    if label.startswith("read_DEC"):
        print(f"\nLabel: {label}")
        print(f'  Message Name: {row.get("Message_Name", "null")}')
        print(f'  Formula ID: {row.get("Res_Formula_ID", "null")}')
        print(f'  Formula: {row.get("Res_Formula", "null")}')
        print(f'  Item Name: {row.get("Item_Name(LiveData)", "null")}')
