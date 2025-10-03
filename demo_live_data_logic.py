#!/usr/bin/env python3
"""
Demo script for the updated is_live_data logic based on conversion types

This script demonstrates how the multiple_store_splitter.py tool now implements
the algorithm from the new prompt.md for auto-flagging live data based on
table conversions.
"""

import json
from multiple_store_splitter import MultipleStoreSplitter, apply_live_data_flags_only


def demo_new_live_data_logic():
    """Demonstrate the new is_live_data logic based on conversion types"""

    print("=" * 80)
    print("DEMO: Updated is_live_data Logic Based on Conversion Types")
    print("=" * 80)
    print()
    print("New algorithm from prompt.md:")
    print("1. Look at each item displayed in any livedata_show step")
    print("2. Resolve its underlying read item (via the group's from field)")
    print("3. Look up item in logical_definitions by (xmit, byte_index, bit_index)")
    print("4. If conversion.kind == 'table' → set is_live_data: true")
    print("5. Do NOT set is_live_data for numeric values (conversion.kind == 'linear')")
    print()

    # Load and analyze a sample JSON file
    input_file = "json\\adjusted_suspension_adjust.json"

    try:
        print(f"Loading sample file: {input_file}")
        with open(input_file, "r", encoding="utf-8") as f:
            data = json.load(f)

        # Create splitter instance to analyze conversion index
        splitter = MultipleStoreSplitter(data)

        print(f"\n{'='*60}")
        print("CONVERSION INDEX ANALYSIS")
        print(f"{'='*60}")

        print(f"Built conversion index with {len(splitter.conversion_index)} entries")

        # Show conversion types found
        table_conversions = [
            (k, v) for k, v in splitter.conversion_index.items() if v == "table"
        ]
        linear_conversions = [
            (k, v) for k, v in splitter.conversion_index.items() if v == "linear"
        ]

        print(
            f"\nTable conversions (will be flagged as live data): {len(table_conversions)}"
        )
        for (xmit, byte_idx, bit_idx), kind in table_conversions[:5]:
            print(f"  - {xmit} byte {byte_idx} bit {bit_idx} → {kind}")
        if len(table_conversions) > 5:
            print(f"  ... and {len(table_conversions) - 5} more")

        print(f"\nLinear conversions (will NOT be flagged): {len(linear_conversions)}")
        for (xmit, byte_idx, bit_idx), kind in linear_conversions[:5]:
            print(f"  - {xmit} byte {byte_idx} bit {bit_idx} → {kind}")
        if len(linear_conversions) > 5:
            print(f"  ... and {len(linear_conversions) - 5} more")

        print(f"\n{'='*60}")
        print("EXPECTED LIVE DATA FLAGS")
        print(f"{'='*60}")
        print("Based on the prompt.md example, these items should be flagged:")
        print()
        print("TABLE CONVERSIONS (should be flagged):")
        print("  - 22A00A byte 7 bits 0-3: Level adjusting status bits")
        print("  - 31030305 byte 4 bit 0: Service status")
        print()
        print("LINEAR CONVERSIONS (should NOT be flagged):")
        print("  - 22A002 bytes 3,6,9,12 bit 0: Ride height sensors (mm)")

        print(f"\n{'='*60}")
        print("APPLY LIVE DATA FLAGS")
        print(f"{'='*60}")

        # Apply the live data flags
        original_mutation_count = len(splitter.mutations)
        splitter.apply_live_data_flags_to_livedata_steps()
        flags_applied = len(splitter.mutations) - original_mutation_count

        print(f"✅ Applied {flags_applied} is_live_data flags")

        # Show what was flagged
        if flags_applied > 0:
            print("\nItems that were flagged as live data:")
            for mutation_type, step_id, description in splitter.mutations[
                original_mutation_count:
            ]:
                print(
                    f"  - Step {step_id}: {description.split('Marked item ')[1].split(' as live data')[0]}"
                )

        print(f"\n{'='*60}")
        print("VALIDATION")
        print(f"{'='*60}")

        # Compare with expected results
        expected_flags = [
            "22A00A_7_0_0_1_leftFrontLevelAdjustingStatus",
            "22A00A_7_0_1_1_rightFrontLevelAdjustingStatus",
            "22A00A_7_0_2_1_leftRearLevelAdjustingStatus",
            "22A00A_7_0_3_1_rightRearLevelAdjustingStatus",
            "31030305_4_1_0_serviceStatus",
        ]

        flagged_items = []
        for mutation_type, step_id, description in splitter.mutations[
            original_mutation_count:
        ]:
            if "Marked item" in description:
                item_name = description.split("'")[1]
                flagged_items.append(item_name)

        print(f"Expected flags: {len(expected_flags)}")
        print(f"Actual flags: {len(flagged_items)}")

        matches = set(expected_flags) & set(flagged_items)
        print(f"Matches: {len(matches)}")

        if len(matches) == len(expected_flags):
            print("✅ All expected items were correctly flagged!")
        else:
            print("⚠️  Some items were not flagged as expected")
            missing = set(expected_flags) - set(flagged_items)
            if missing:
                print(f"Missing: {missing}")
            extra = set(flagged_items) - set(expected_flags)
            if extra:
                print(f"Extra: {extra}")

    except FileNotFoundError:
        print(f"Sample file not found: {input_file}")
        print("Please make sure the JSON files are in the correct location.")
    except Exception as e:
        print(f"Error during demo: {str(e)}")
        import traceback

        traceback.print_exc()


def show_usage_examples():
    """Show usage examples for the new functionality"""

    print(f"\n{'='*80}")
    print("USAGE EXAMPLES")
    print(f"{'='*80}")
    print()
    print("1. Apply only live data flags (without splitting multiple stores):")
    print(
        "   python multiple_store_splitter.py --live-data-only input.json output.json"
    )
    print()
    print("2. Full functionality (split multiple stores AND apply live data flags):")
    print("   python multiple_store_splitter.py input.json output.json")
    print()
    print("3. Test with sample files:")
    print("   python multiple_store_splitter.py --test --live-data-only")
    print("   python multiple_store_splitter.py --test")
    print()
    print("ALGORITHM SUMMARY:")
    print("- Builds conversion index from logical_definitions")
    print("- Finds livedata items with table conversions")
    print("- Sets is_live_data: true for boolean/status bits")
    print("- Skips numeric/linear conversions")
    print("- Maintains all existing functionality")


if __name__ == "__main__":
    demo_new_live_data_logic()
    show_usage_examples()

    print(f"\n{'='*80}")
    print("Ready to use the updated tool with new is_live_data logic!")
    print(f"{'='*80}")
