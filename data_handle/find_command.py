import json

# Load the extracted data
with open("extracted_command_data.json", "r") as f:
    data = json.load(f)

# Find commands containing 31030305
commands_31030305 = [cmd for cmd in data if "31030305" in cmd["Message_Name"]]

print("Commands containing 31030305:")
for cmd in commands_31030305:
    print(f"{cmd['Message_Name']}: {cmd['Label']}")

# Also check for serviceStatus
service_status_commands = [
    cmd for cmd in data if "serviceStatus" in cmd["Message_Name"]
]
print("\nCommands containing serviceStatus:")
for cmd in service_status_commands:
    print(f"{cmd['Message_Name']}: {cmd['Label']}")

# Look for the specific command mentioned
specific_command = [
    cmd for cmd in data if cmd["Message_Name"] == "31030305_4_1_0_serviceStatus_1"
]
print(f"\nSpecific command 31030305_4_1_0_serviceStatus_1:")
for cmd in specific_command:
    print(f"Message: {cmd['Message_Name']}")
    print(f"Label: {cmd['Label']}")
    print(f"Item Name: {cmd['Item_Name(LiveData)']}")
    print(f"Action: {cmd['Action']}")
