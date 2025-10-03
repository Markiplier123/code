import json
from extract_command_data import *


def debug_extraction_for_specific_command():
    """Debug the full extraction process for 31030305_4_1_0_serviceStatus_1."""

    # Load data
    with open("../adjusted_suspension_adjust_split.json", "r") as f:
        data = json.load(f)

    command_name = "31030305_4_1_0_serviceStatus_1"
    print(f"=== DEBUGGING EXTRACTION FOR {command_name} ===")

    # Find the logical definition
    parts = command_name.split("_")
    if len(parts) >= 4:
        xmit_base = parts[0]
        byte_pos = int(parts[1])
        bit_pos = int(parts[2])

        print(f"Parsed command: xmit={xmit_base}, byte={byte_pos}, bit={bit_pos}")

        # Find matching logical definition
        ld = None
        for logical_def in data["commands"]["logical_definitions"]:
            if (
                logical_def.get("xmit") == xmit_base
                and logical_def.get("byte_index") == byte_pos
                and logical_def.get("bit_index") == bit_pos
            ):
                ld = logical_def
                break

        if ld:
            print(f"Found logical definition:")
            print(f"  label: {ld.get('label')}")
            print(
                f"  conversion.kind: {ld.get('conversion', {}).get('kind', 'missing')}"
            )

            store_var = ld.get("store_as")
            if not store_var and ld.get("label"):
                var_name = (
                    ld["label"].replace(" ", "").replace("/", "").replace("-", "")
                )
                var_name = var_name[0].lower() + var_name[1:] if var_name else ""
                store_var = f"${var_name}"

            print(f"  store_var: {store_var}")

            # Test the classify function
            conversion = ld.get("conversion", {})
            result = classify_read_item(
                command_name, store_var, conversion, data["flow"]
            )

            print(f"  classify_read_item result: {result}")
        else:
            print("No matching logical definition found")


if __name__ == "__main__":
    debug_extraction_for_specific_command()
