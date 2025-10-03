import json
from screen_merge_and_controlmap_foldend import ScreenMergeControlMap


def process_json_file(input_file_path, output_file_path):
    """
    Process a JSON file using ScreenMergeControlMap and save results to output JSON

    Args:
        input_file_path (str): Path to input JSON file
        output_file_path (str): Path to output JSON file
    """

    # Create an instance of the processor
    processor = ScreenMergeControlMap()

    # Process the file (this returns a list of screen analysis results)
    results = processor.process_file(input_file_path, debug=True)

    # Create output structure
    output_data = {
        "input_file": input_file_path,
        "total_screens": len(results),
        "screens": results,
    }

    # Save to output JSON file
    with open(output_file_path, "w", encoding="utf-8") as f:
        json.dump(output_data, f, indent=2, ensure_ascii=False)

    print(f"Processing complete!")
    print(f"Input: {input_file_path}")
    print(f"Output: {output_file_path}")
    print(f"Total screens analyzed: {len(results)}")

    return output_data


def main():
    # Define input and output file paths
    input_json = r"d:\Test\Chrysler\code\json\21eti_UDS_RU_HVAC_PN_42_Actuator_Calibration_cleaned.json"
    output_json = (
        r"d:\Test\Chrysler\code\ui_analysis\screen_analysis_output_actua_calib.json"
    )

    try:
        # Process the file
        result = process_json_file(input_json, output_json)

        # Print summary information
        print("\n=== SUMMARY ===")
        for i, screen in enumerate(result["screens"]):
            print(f"Screen {i+1}:")
            print(f"  Start ID: {screen['screen_start']}")
            print(f"  Is End Screen: {screen['is_end_screen']}")
            print(f"  Number of paths: {len(screen['paths'])}")
            print(f"  Merged steps: {len(screen['merged'])}")
            print(f"  Control map entries: {len(screen['control_map'])}")

            # Show first few control map entries
            if screen["control_map"]:
                print(f"  First control entry: {screen['control_map'][0]}")
            print()

    except FileNotFoundError as e:
        print(f"Error: File not found - {e}")
    except json.JSONDecodeError as e:
        print(f"Error: Invalid JSON format - {e}")
    except Exception as e:
        print(f"Error: {e}")


if __name__ == "__main__":
    main()
