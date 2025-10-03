import json


def find_logical_definition_for_command(command_name):
    # Load the JSON data
    with open("../adjusted_suspension_adjust_split.json", "r") as f:
        data = json.load(f)

    # Parse command name to get xmit, byte, bit info
    parts = command_name.split("_")
    if len(parts) >= 4:
        xmit_base = parts[0]
        byte_pos = int(parts[1])
        bit_pos = int(parts[2])

    print(f"Looking for command: {command_name}")
    print(f"Parsed: xmit={xmit_base}, byte={byte_pos}, bit={bit_pos}")

    # Find in logical_definitions
    for ld in data["commands"]["logical_definitions"]:
        if (
            ld.get("xmit") == xmit_base
            and ld.get("byte_index") == byte_pos
            and ld.get("bit_index") == bit_pos
        ):
            print(f"Found logical definition:")
            print(f"  label: {ld.get('label')}")
            print(f"  byte_index: {ld.get('byte_index')}")
            print(f"  bit_index: {ld.get('bit_index')}")
            if "conversion" in ld:
                print(f"  conversion.kind: {ld['conversion'].get('kind')}")

            # Get store variable name
            store_var = ld.get("store_as")
            if not store_var and ld.get("label"):
                # Convert label to variable name
                var_name = (
                    ld["label"].replace(" ", "").replace("/", "").replace("-", "")
                )
                var_name = var_name[0].lower() + var_name[1:] if var_name else ""
                store_var = f"${var_name}"

            print(f"  store_as: {store_var}")

            # Now check how this variable is used in the flow
            check_variable_usage(data, store_var, command_name)
            return ld

    print("No matching logical definition found")
    return None


def check_variable_usage(data, variable, command_name):
    print(f"\n=== CHECKING USAGE OF {variable} ===")

    has_livedata = False
    has_compare = False
    has_message = False

    for step in data["flow"]:
        step_json = json.dumps(step)

        # Check for variable usage
        if variable in step_json:
            action = step.get("action", "")
            print(f"Step {step.get('id', 'unknown')}: {action}")

            if action == "livedata":
                has_livedata = True
                print(f"  -> Found in LIVEDATA step")
            elif action == "branch":
                condition = step.get("condition", "")
                if variable in condition:
                    has_compare = True
                    print(f"  -> Found in CONDITION: {condition}")
            elif action == "display" or action == "choice":
                message = step.get("message", "")
                if variable in message:
                    has_message = True
                    print(f"  -> Found in MESSAGE")

    print(f"\nUsage summary:")
    print(f"  has_livedata: {has_livedata}")
    print(f"  has_compare: {has_compare}")
    print(f"  has_message: {has_message}")


# Test with the specific command
find_logical_definition_for_command("31030305_4_1_0_serviceStatus_1")
