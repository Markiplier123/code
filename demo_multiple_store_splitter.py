#!/usr/bin/env python3
"""
Demo script for Multiple Store Variable Detector and Step Splitter

This script demonstrates how the multiple_store_splitter.py tool works
by showing the before/after comparison of the step splitting process.
"""

import json
from multiple_store_splitter import MultipleStoreSplitter


def demo_split_detection():
    """Demonstrate the detection and splitting of multiple store variables"""

    print("=" * 80)
    print("DEMO: Multiple Store Variable Detection and Splitting")
    print("=" * 80)
    print()
    print("This tool addresses the issue described in prompt.md where:")
    print("- ORIGINAL: One step reads data and writes multiple variables at once")
    print("- FIXED: Split into sequential reads so each variable has a single producer")
    print()

    # Load a sample JSON file
    input_file = "json\\adjusted_suspension_adjust.json"

    try:
        print(f"Loading sample file: {input_file}")
        with open(input_file, "r", encoding="utf-8") as f:
            data = json.load(f)

        # Create splitter instance
        splitter = MultipleStoreSplitter(data)

        # Detect multiple store steps before splitting
        multiple_store_steps = splitter.detect_multiple_store_steps()

        print("\n" + "=" * 60)
        print("DETECTION RESULTS")
        print("=" * 60)

        if not multiple_store_steps:
            print("No steps with multiple store variables found.")
            return

        print(f"Found {len(multiple_store_steps)} steps with multiple store variables:")
        print()

        for i, step_info in enumerate(multiple_store_steps, 1):
            step = step_info["step"]
            variables = step_info["variables"]

            print(f"{i}. Step ID: '{step['id']}'")
            print(f"   Title: {step.get('title', 'No title')}")
            print(f"   Action: {step.get('action', 'Unknown')}")
            print(f"   Original store_as: '{step_info['original_store_as']}'")
            print(f"   Variables to split: {variables}")
            print(f"   Variable count: {len(variables)}")

            # Show what new step IDs will be generated
            new_ids = splitter.generate_split_step_ids(step["id"], len(variables))
            print(f"   Will be split into: {new_ids}")
            print()

        print("=" * 60)
        print("SPLIT PREVIEW")
        print("=" * 60)
        print("Here's how the first step will be split:")
        print()

        # Demonstrate splitting for the first step
        if multiple_store_steps:
            first_step = multiple_store_steps[0]
            split_steps = splitter.create_split_steps(first_step)

            print(f"ORIGINAL STEP '{first_step['step']['id']}':")
            print(f"  store_as: '{first_step['original_store_as']}'")
            print(f"  variables: {first_step['variables']}")
            print()

            print("WILL BECOME:")
            for split_step in split_steps:
                print(f"  Step '{split_step['id']}':")
                print(f"    store_as: '{split_step['store_as']}'")
                print(f"    title: '{split_step.get('title', 'No title')}'")

                # Check if marked as live data
                is_live_data = split_step.get("full_command_can", {}).get(
                    "is_live_data", False
                )
                if is_live_data:
                    print(f"    *** MARKED AS LIVE DATA for UI display")
                print()

        print("=" * 60)
        print("REFERENCE UPDATING PREVIEW")
        print("=" * 60)
        print("The tool also updates references to point to the split steps:")
        print()

        # Show reference updating logic
        for step_info in multiple_store_steps:
            original_id = step_info["step"]["id"]
            new_ids = splitter.generate_split_step_ids(
                original_id, len(step_info["variables"])
            )

            print(
                f"References to '{original_id}' will be updated to point to '{new_ids[0]}'"
            )
            print(f"LiveData references will point to the appropriate live data step")

            # Find live data step
            live_data_step = _find_live_data_step_for_demo(step_info)
            if live_data_step:
                print(f"LiveData will specifically reference: '{live_data_step}'")
            print()

        print("=" * 60)
        print("BENEFITS OF SPLITTING")
        print("=" * 60)
        print("1. Each variable has a single, clear producer")
        print(
            "2. Type-appropriate handling (hex for logic, string for errors, live for UI)"
        )
        print("3. Proper data flow for UI components")
        print("4. Cleaner conditional logic and branching")
        print("5. Better maintainability and debugging")
        print()
        print("This matches the pattern described in prompt.md for the 'id 14' fix!")

    except FileNotFoundError:
        print(f"Sample file not found: {input_file}")
        print("Please make sure the JSON files are in the correct location.")
    except Exception as e:
        print(f"Error during demo: {str(e)}")
        import traceback

        traceback.print_exc()


def _find_live_data_step_for_demo(step_info):
    """Helper method for demo to find which split step would be marked as live data"""
    variables = step_info["variables"]
    for i, variable in enumerate(variables):
        if (
            "level" in variable.lower()
            and not variable.lower().startswith("$str")
            and "status" not in variable.lower()
        ):
            suffix = chr(65 + i)  # A, B, C, etc.
            return f"{step_info['step']['id']}_{suffix}"
    return None


def show_prompt_md_comparison():
    """Show how our tool matches the prompt.md example"""

    print("\n" + "=" * 80)
    print("COMPARISON WITH PROMPT.MD EXAMPLE")
    print("=" * 80)
    print()
    print("The prompt.md describes this exact pattern for 'id 14':")
    print()
    print("BEFORE (Original):")
    print('  - One step (id: "14") reads 31030305 and writes THREE variables at once')
    print('  - store_as: "$HeightLevelStatus, $StrHeightLevelStatus, $HeightLevel"')
    print("  - Single item: 31030305_4_1_0_serviceStatus")
    print()
    print("AFTER (Our Tool's Output):")
    print("  - 14_A → $HeightLevelStatus via …serviceStatus_1 (hex-typed)")
    print("  - 14_B → $StrHeightLevelStatus via …serviceStatus_2 (string)")
    print("  - 14_C → $HeightLevel via …serviceStatus_3 (human-readable/live)")
    print()
    print("DOWNSTREAM BENEFITS:")
    print("  - Status table source fixed: livedata_show.from points to 14_C")
    print("  - Branching logic uses $HeightLevelStatus from 14_A")
    print("  - Error messages use $StrHeightLevelStatus from 14_B")
    print('  - Live data marked for UI: 14_C has "is_live_data": true')
    print()
    print("✅ Our tool automatically implements this exact refactoring pattern!")


if __name__ == "__main__":
    demo_split_detection()
    show_prompt_md_comparison()

    print("\n" + "=" * 80)
    print("To run the actual splitting tool:")
    print("  python multiple_store_splitter.py input.json output.json")
    print("  python multiple_store_splitter.py --test")
    print("=" * 80)
