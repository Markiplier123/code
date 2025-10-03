#!/usr/bin/env python3
"""
Sub-step Container Flattening Tool

This script applies the sub_step container flattening logic from prompt.md
to JSON flow files. It specifically handles:

1. Flattening sub_step containers into top-level steps
2. Updating references to point to promoted sub-steps
3. Splitting livedata 'from' references for better sourcing

Usage:
    python sub_step_adjuster.py input_file.json output_file.json
"""

import json
import sys
import os
from typing import Dict, List, Any, Tuple
from flow_analyzer import FlowCleaner


def flatten_sub_steps_only(input_file: str, output_file: str) -> bool:
    """
    Apply only the sub_step container flattening logic to a JSON file.

    Args:
        input_file: Path to input JSON file
        output_file: Path to output JSON file

    Returns:
        bool: True if successful, False otherwise
    """
    try:
        print(f"Loading {input_file}...")
        with open(input_file, "r", encoding="utf-8") as f:
            data = json.load(f)

        # Create cleaner instance
        cleaner = FlowCleaner(data)

        print(f"Original flow has {len(cleaner.flow)} steps")

        # Find sub_step containers before flattening
        containers_before = [step for step in cleaner.flow if "sub_step" in step]
        print(f"Found {len(containers_before)} sub_step containers:")

        if not containers_before:
            print("No sub_step containers found. File already in correct format.")
            # Still save the file in case there are other minor changes
        else:
            for container in containers_before:
                container_id = container.get("id", "unknown")
                sub_steps = container.get("sub_step", [])
                print(f"  - Container '{container_id}' has {len(sub_steps)} sub-steps")

                # Show sub-step details
                for i, sub_step in enumerate(sub_steps):
                    if isinstance(sub_step, dict):
                        sub_id = sub_step.get("sub_id", f"{container_id}_{chr(65 + i)}")
                        action = sub_step.get("action", "unknown")
                        xmit = sub_step.get("xmit", "")
                        print(f"    - {sub_id}: {action} ({xmit})")

        # Apply flattening
        mutations = cleaner.flatten_sub_step_containers()

        print(f"\nApplied {len(mutations)} mutations:")
        for mutation_type, description, reason in mutations:
            print(f"  [{mutation_type.upper()}] {description}")
            if len(reason) > 80:
                print(f"    {reason}")
            else:
                print(f"    Reason: {reason}")

        # Verify results
        containers_after = [step for step in cleaner.flow if "sub_step" in step]
        print(f"\nAfter flattening:")
        print(f"  - Sub_step containers remaining: {len(containers_after)}")
        print(f"  - Total flow steps: {len(cleaner.flow)}")

        # Check livedata updates
        livedata_steps = [
            step for step in cleaner.flow if step.get("action") == "livedata"
        ]
        if livedata_steps:
            print(f"  - Livedata steps updated: {len(livedata_steps)}")
            for step in livedata_steps:
                livedata_show = step.get("livedata_show", [])
                from_sources = []
                total_items = 0
                for show in livedata_show:
                    if "from" in show:
                        from_sources.append(show["from"])
                        total_items += len(show.get("items", []))

                if from_sources:
                    print(
                        f"    - Step '{step['id']}': {len(from_sources)} sources, {total_items} total items"
                    )
                    for source in from_sources:
                        items_count = sum(
                            len(show.get("items", []))
                            for show in livedata_show
                            if show.get("from") == source
                        )
                        print(f"      From '{source}': {items_count} items")

        # Save result
        cleaner.data["flow"] = cleaner.flow

        print(f"\nSaving to {output_file}...")
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(cleaner.data, f, indent=2, ensure_ascii=False)

        print(f"✅ Successfully flattened sub_step containers!")
        print(f"Output saved to: {output_file}")

        return True

    except Exception as e:
        print(f"❌ Error processing file: {str(e)}")
        import traceback

        traceback.print_exc()
        return False


def main():
    """Main function for command line usage"""
    if len(sys.argv) != 3:
        print("Usage: python sub_step_adjuster.py <input_file.json> <output_file.json>")
        print()
        print("Example:")
        print("  python sub_step_adjuster.py input.json output_adjusted.json")
        sys.exit(1)

    input_file = sys.argv[1]
    output_file = sys.argv[2]

    # Validate input file exists
    if not os.path.exists(input_file):
        print(f"❌ Input file not found: {input_file}")
        sys.exit(1)

    # Create output directory if needed
    output_dir = os.path.dirname(output_file)
    if output_dir and not os.path.exists(output_dir):
        os.makedirs(output_dir)

    print("=" * 60)
    print("SUB-STEP CONTAINER FLATTENING TOOL")
    print("=" * 60)
    print(f"Input:  {input_file}")
    print(f"Output: {output_file}")
    print("-" * 60)

    success = flatten_sub_steps_only(input_file, output_file)

    if success:
        print("=" * 60)
        print("✅ Process completed successfully!")
        sys.exit(0)
    else:
        print("=" * 60)
        print("❌ Process failed!")
        sys.exit(1)


if __name__ == "__main__":
    main()
