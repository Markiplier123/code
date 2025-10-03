import json
from extract_command_data import scan_flow_for_variable_usage


def test_scan_function():
    """Test the scan_flow_for_variable_usage function specifically."""

    # Load the JSON data
    with open("../adjusted_suspension_adjust_split.json", "r") as f:
        data = json.load(f)

    variable = "$HeightLevelStatus"
    flow_steps = data["flow"]

    print(f"Testing scan_flow_for_variable_usage for {variable}")

    usage_flags = scan_flow_for_variable_usage(flow_steps, variable)

    print(f"Result from scan_flow_for_variable_usage:")
    print(f"  has_livedata: {usage_flags['has_livedata']}")
    print(f"  has_compare: {usage_flags['has_compare']}")
    print(f"  has_message: {usage_flags['has_message']}")


if __name__ == "__main__":
    test_scan_function()
