#!/usr/bin/env python3
"""
Script to fix the issues in cleaned_flow_output.json using the corrected edit_json modules
"""

import json
import sys
import os

# Add edit_json to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "edit_json"))

from edit_json.flow_cleaner import FlowCleaner


def load_original_data():
    """Load the original actua_test.json data"""
    with open("actua_test.json", "r", encoding="utf-8") as f:
        return json.load(f)


def fix_flow_issues():
    """Fix the flow issues and generate corrected output"""
    print("Loading original data...")
    data = load_original_data()

    print("Creating FlowCleaner with corrected logic...")
    cleaner = FlowCleaner(data)

    print("Previewing changes...")
    preview = cleaner.preview_changes()
    print("Preview results:")
    for key, value in preview.items():
        print(f"  {key}: {value}")

    print("\nCleaning flow...")
    cleaned_data = cleaner.clean_flow()

    print("Validating cleaned flow...")
    validation = cleaner.validate_flow()
    print("Validation results:")
    print(f"  Valid: {validation['is_valid']}")
    if validation.get("errors"):
        print(f"  Errors: {validation['errors']}")
    if validation.get("warnings"):
        print(f"  Warnings: {validation['warnings']}")
    if validation.get("duplicate_ids"):
        print(f"  Duplicate IDs: {validation['duplicate_ids']}")

    print("Getting flow statistics...")
    stats = cleaner.get_flow_statistics()
    print("Flow statistics:")
    for key, value in stats.items():
        print(f"  {key}: {value}")

    # Save corrected output
    output_file = "cleaned_flow_output_fixed.json"
    print(f"\nSaving corrected output to {output_file}...")
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(cleaned_data, f, indent=2, ensure_ascii=False)

    print(f"Fixed flow saved to {output_file}")

    return cleaned_data, validation


if __name__ == "__main__":
    try:
        cleaned_data, validation = fix_flow_issues()

        if validation["is_valid"]:
            print("\n✅ Flow cleaning completed successfully with no errors!")
        else:
            print(
                f"\n❌ Flow cleaning completed but with {len(validation.get('errors', []))} errors"
            )

    except Exception as e:
        print(f"\n❌ Error during flow cleaning: {e}")
        import traceback

        traceback.print_exc()
