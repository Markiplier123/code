import json

with open("extracted_command_data.json", "r") as f:
    data = json.load(f)

# Check if any entries still have the old read_live_data label
old_labels = [row for row in data if row.get("Label") == "read_live_data"]
print(f"Found {len(old_labels)} entries with old read_live_data label:")
for row in old_labels:
    print(f'  - {row["Message_Name"]}')

if old_labels:
    print("\nThis indicates the classification logic needs to be debugged.")
else:
    print("\nGood! No old read_live_data labels found in the newly generated file.")
