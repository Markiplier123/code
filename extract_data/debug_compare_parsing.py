import re
from data_extractor import DataExtractor

# Read and split the file
with open("16eti_UDS_JK_ECM_JKProgram_Variant_Coding_processed.txt", "r") as f:
    processed_text = f.read()

sections = re.split(r"\n-----+\n", processed_text)
procedure_section = sections[0].strip()
logical_section = sections[1].strip()

print("=== Testing individual section parsing ===")

# Create extractor
extractor = DataExtractor(
    None,
    "../example/16eti_UDS_PCM-16-05-016.xlsx",
    "PCM",
    "16eti_UDS_JK_ECM_JKProgram_Variant_Coding_processed.txt",
)

print("1. Parsing logical definitions first...")
extractor.parse_logical_from_txt(logical_section)
print(f"   Logical ID table: {len(extractor.logical_id_table)} entries")

print("2. Parsing procedure section...")
print(
    f"   Before: word_xmit_table={len(extractor.word_xmit_table)}, procedure_writes={len(extractor.procedure_writes)}"
)

extractor.parse_procedure_from_txt(procedure_section)
print(
    f"   After: word_xmit_table={len(extractor.word_xmit_table)}, procedure_writes={len(extractor.procedure_writes)}"
)

if extractor.word_xmit_table:
    print(f"   Sample XMIT: {list(extractor.word_xmit_table.items())[0]}")

if extractor.procedure_writes:
    print(f"   Sample procedure: {list(extractor.procedure_writes.items())[0]}")

print("\n=== Testing full parse_processed_file method ===")
extractor2 = DataExtractor(
    None,
    "../example/16eti_UDS_PCM-16-05-016.xlsx",
    "PCM",
    "16eti_UDS_JK_ECM_JKProgram_Variant_Coding_processed.txt",
)
extractor2.parse_processed_file(
    "16eti_UDS_JK_ECM_JKProgram_Variant_Coding_processed.txt"
)
print(
    f"Full method: word_xmit_table={len(extractor2.word_xmit_table)}, procedure_writes={len(extractor2.procedure_writes)}"
)

if extractor2.word_xmit_table:
    print(f"Sample XMIT: {list(extractor2.word_xmit_table.items())[0]}")

if extractor2.procedure_writes:
    print(f"Sample procedure: {list(extractor2.procedure_writes.items())[0]}")
