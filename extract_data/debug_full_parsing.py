from data_extractor import DataExtractor
import re

extractor = DataExtractor(
    None,
    "../example/16eti_UDS_PCM-16-05-016.xlsx",
    "PCM",
    "16eti_UDS_JK_ECM_JKProgram_Variant_Coding_processed.txt",
)

# Read the processed file
with open("16eti_UDS_JK_ECM_JKProgram_Variant_Coding_processed.txt", "r") as f:
    content = f.read()

# First, populate logical_id_table
extractor.parse_logical_from_txt(content)
print(f"Logical ID table populated with {len(extractor.logical_id_table)} entries")

# Test procedure parsing on specific lines
lines = content.split("\n")
for i, line in enumerate(lines):
    if "Write to logical ID" in line and "15183" in line:
        print(f"\nLine {i+1}: {line[:100]}...")

        # Test the parsing logic
        if "Write to logical ID" in line:
            parts = line.split("`")
            logical_id = None
            value_to_write = None

            for part in parts:
                if "Logical ID(s):" in part:
                    match = re.search(r"Logical ID\(s\):\s*(\d+)", part)
                    if match:
                        logical_id = match.group(1)
                        print(f"  Found logical ID: {logical_id}")
                elif "Value(s) to write:" in part:
                    match = re.search(r"Value\(s\) to write:\s*([0-9A-F$]\w*)", part)
                    if match:
                        value_to_write = match.group(1)
                        print(f"  Found value: {value_to_write}")

            if logical_id and value_to_write:
                print(
                    f"  Processing write: logical_id={logical_id}, value={value_to_write}"
                )
                if logical_id in extractor.logical_id_table:
                    xmit = extractor.logical_id_table[logical_id].get("xmit", "")
                    print(f"  Mapped to XMIT: {xmit}")
                else:
                    print(f"  Logical ID {logical_id} not found in table")
        break

# Now test the full procedure parsing
print(f"\nBefore procedure parsing:")
print(f"  Procedure writes: {len(extractor.procedure_writes)}")
print(f"  Word XMIT table: {len(extractor.word_xmit_table)}")

extractor.parse_procedure_from_txt(content)

print(f"\nAfter procedure parsing:")
print(f"  Procedure writes: {len(extractor.procedure_writes)}")
print(f"  Word XMIT table: {len(extractor.word_xmit_table)}")

if extractor.procedure_writes:
    print(f"  Sample procedure write: {list(extractor.procedure_writes.items())[0]}")

if extractor.word_xmit_table:
    print(f"  Sample XMIT table entry: {list(extractor.word_xmit_table.items())[0]}")
