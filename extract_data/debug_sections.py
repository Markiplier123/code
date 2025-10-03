import re

with open("16eti_UDS_JK_ECM_JKProgram_Variant_Coding_processed.txt", "r") as f:
    processed_text = f.read()

print(f"File length: {len(processed_text)} characters")

sections = re.split(r"\n-----+\n", processed_text)
print(f"Split into {len(sections)} sections:")

for i, section in enumerate(sections):
    section = section.strip()
    print(f"\nSection {i+1} (length: {len(section)}):")
    print(f"  First 100 chars: {section[:100]}...")
    if "Logical Definitions" in section:
        print("  -> Contains Logical Definitions")
    elif "XMIT Definitions" in section:
        print("  -> Contains XMIT Definitions")
    elif section:
        print("  -> Procedure section (no header)")
        # Count lines that contain "Write to logical ID"
        write_count = section.count("Write to logical ID")
        print(f"  -> Contains {write_count} 'Write to logical ID' entries")
    else:
        print("  -> Empty section")
