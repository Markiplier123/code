import re

# Test parsing logic
test_line = "7.1.1\tElectric Fan`Write to logical ID`ECU:\tPCM`Logical ID(s):\t15183`Value(s) to write:\t$VarString2"

print("Test line:", repr(test_line))
print("Contains 'Write to logical ID':", "Write to logical ID" in test_line)

if "Write to logical ID" in test_line:
    parts = test_line.split("`")
    logical_id = None
    value_to_write = None

    print(f"Split into {len(parts)} parts:")
    for i, part in enumerate(parts):
        print(f"  Part {i}: {repr(part)}")

    for part in parts:
        if "Logical ID(s):" in part:
            match = re.search(r"Logical ID\(s\):\s*(\d+)", part)
            if match:
                logical_id = match.group(1)
                print(f"Found logical ID: {logical_id}")
        elif "Value(s) to write:" in part:
            match = re.search(r"Value\(s\) to write:\s*([0-9A-F$]\w*)", part)
            if match:
                value_to_write = match.group(1)
                print(f"Found value: {value_to_write}")

    print(f"Final results: logical_id={logical_id}, value_to_write={value_to_write}")
