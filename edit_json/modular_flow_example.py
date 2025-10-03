"""
Example usage of the modular FlowCleaner package
"""

import json
from edit_json import FlowCleaner


def main():
    """Example of using the modular FlowCleaner"""

    # Load flow data
    with open("actua_test.json", "r") as f:
        data = json.load(f)

    # Create FlowCleaner instance
    cleaner = FlowCleaner(data)

    # Preview changes before applying
    print("=== Preview of Changes ===")
    preview = cleaner.preview_changes()
    print(json.dumps(preview, indent=2))

    # Get current statistics
    print("\n=== Current Flow Statistics ===")
    stats = cleaner.get_flow_statistics()
    print(json.dumps(stats, indent=2))

    # Clean the flow (applies all v2 and v3 transformations)
    print("\n=== Cleaning Flow ===")
    cleaned_data = cleaner.clean_flow()

    # Validate the result
    print("\n=== Validation Results ===")
    validation = cleaner.validate_flow()
    print(f"Is Valid: {validation['is_valid']}")

    if validation["errors"]:
        print("Errors:")
        for error in validation["errors"]:
            print(f"  - {error}")

    if validation["warnings"]:
        print("Warnings:")
        for warning in validation["warnings"]:
            print(f"  - {warning}")

    # Get final statistics
    print("\n=== Final Statistics ===")
    final_stats = cleaner.get_flow_statistics()
    print(json.dumps(final_stats["processing_stats"], indent=2))

    # Save cleaned data
    with open("cleaned_flow_output.json", "w") as f:
        json.dump(cleaned_data, f, indent=2)

    print("\nCleaned flow saved to 'cleaned_flow_output.json'")


def advanced_usage_example():
    """Example of advanced usage with individual components"""

    # Load flow data
    with open("actua_test_refactored.json", "r") as f:
        data = json.load(f)

    flow = data.get("flow", [])

    # Use individual components
    from edit_json.flow_graph import FlowGraph
    from edit_json.condition_decomposer import ConditionDecomposer
    from edit_json.scenario_manager import ScenarioManager
    from edit_json.flow_validator import FlowValidator

    print("=== Advanced Usage: Individual Components ===")

    # Build flow graph
    graph = FlowGraph(flow)
    print(f"Flow graph built with {len(flow)} steps")

    # Analyze conditions
    decomposer = ConditionDecomposer(flow)
    complex_conditions = []
    for step in flow:
        if decomposer.is_condition_step(step):
            condition_info = decomposer.extract_condition_logic(step)
            if condition_info and decomposer.has_complex_or_condition(
                condition_info[0]
            ):
                complex_conditions.append(step["id"])

    print(f"Found {len(complex_conditions)} complex conditions")

    # Analyze scenarios
    scenario_mgr = ScenarioManager(flow, graph)
    scenarios = scenario_mgr.detect_scenarios()
    print(f"Found {len(scenarios)} READ->livedata scenarios")

    # Validate flow
    validator = FlowValidator(flow, graph)
    validation = validator.validate_flow()
    print(f"Flow validation: {'✓ PASS' if validation['is_valid'] else '✗ FAIL'}")

    # Get detailed statistics
    stats = validator.get_flow_statistics()
    print(
        f"Flow statistics: {stats['total_steps']} steps, {stats['total_edges']} edges"
    )


if __name__ == "__main__":
    main()
    print("\n" + "=" * 50)
    advanced_usage_example()
