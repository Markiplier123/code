import json

with open("results_improved.json", "r") as f:
    data = json.load(f)

print(f'Logical definitions: {len(data["logical_definitions"])}')
print(f'XMIT definitions: {len(data["xmit_definitions"])}')

if data["xmit_definitions"]:
    print("\nFirst few XMIT definitions:")
    for i, xmit_def in enumerate(data["xmit_definitions"][:3]):
        print(f'  {i+1}. XMIT: {xmit_def.get("xmit", "N/A")}')
        print(f'     Service: {xmit_def.get("service", "N/A")}')
        print(f'     Data Type: {xmit_def.get("data_type", "N/A")}')
        print(f'     Payload: {xmit_def.get("payload_hex", "N/A")}')
        print(f'     Variable: {xmit_def.get("value_to_write_variable", "N/A")}')
        print()

# Compare to original results
with open("results.json", "r") as f:
    original = json.load(f)

print(f"\nComparison:")
print(f'Original XMIT definitions: {len(original["xmit_definitions"])}')
print(f'Improved XMIT definitions: {len(data["xmit_definitions"])}')
print(
    f'Reduction in duplicates: {len(original["xmit_definitions"]) - len(data["xmit_definitions"])}'
)
