import json
import re


def debug_height_level_status_usage():
    """Debug specifically the HeightLevelStatus variable usage detection."""

    # Load the JSON data
    with open("../adjusted_suspension_adjust_split.json", "r") as f:
        data = json.load(f)

    print("=== DEBUGGING $HeightLevelStatus USAGE ===")

    variable = "$HeightLevelStatus"
    item_name = "31030305_4_1_0_serviceStatus_1"

    usage_flags = {"has_livedata": False, "has_compare": False, "has_message": False}

    # Manual scan of all flow steps
    for i, step in enumerate(data["flow"]):
        step_str = json.dumps(step)
        action = step.get("action", "")
        step_id = step.get("id", f"step_{i}")

        # Check if the variable appears in this step
        if variable in step_str:
            print(f"\nStep {step_id}: {action}")

            # Show where it appears
            if action == "branch":
                condition = step.get("condition", "")
                if variable in condition:
                    usage_flags["has_compare"] = True
                    print(f"  -> FOUND in CONDITION: {condition}")

            elif action == "livedata":
                usage_flags["has_livedata"] = True
                print(f"  -> FOUND in LIVEDATA")

            elif action == "display" or action == "choice":
                message = step.get("message", "")
                if variable in message:
                    usage_flags["has_message"] = True
                    print(f"  -> FOUND in MESSAGE")

            # Also check if it's in the store_as field (command that creates the variable)
            store_as = step.get("store_as", "")
            if store_as == variable:
                print(f"  -> This step CREATES the variable")

    print(f"\nFinal usage flags for {variable}:")
    print(f"  has_livedata: {usage_flags['has_livedata']}")
    print(f"  has_compare: {usage_flags['has_compare']}")
    print(f"  has_message: {usage_flags['has_message']}")

    # Determine classification
    if (
        usage_flags["has_compare"]
        and not usage_flags["has_livedata"]
        and not usage_flags["has_message"]
    ):
        classification = "read_NON_DEC_compare"
    elif (
        usage_flags["has_livedata"]
        and not usage_flags["has_compare"]
        and not usage_flags["has_message"]
    ):
        classification = "read_NON_DEC_livedata"
    elif (
        usage_flags["has_message"]
        and not usage_flags["has_livedata"]
        and not usage_flags["has_compare"]
    ):
        classification = "read_NON_DEC_message"
    else:
        classification = "read_NON_DEC_default"  # multi-use or no usage

    print(f"\nExpected classification: {classification}")


if __name__ == "__main__":
    debug_height_level_status_usage()
