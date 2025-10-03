"""
Simple usage script for ScreenMergeControlMap

This script shows how to use the ScreenMergeControlMap class to process
a JSON flow file and generate screen analysis output.
"""

import json
import sys
import os
from screen_merge_and_controlmap_foldend import ScreenMergeControlMap

def main():
    # Check command line arguments
    if len(sys.argv) < 2:
        print("Usage: python simple_usage.py <input_json_file> [output_json_file]")
        print("Example: python simple_usage.py ../json/merged_flow_and_commands_adjusted_etc.json output.json")
        return
    
    input_file = sys.argv[1]
    output_file = sys.argv[2] if len(sys.argv) > 2 else "screen_analysis_result.json"
    
    # Check if input file exists
    if not os.path.exists(input_file):
        print(f"Error: Input file '{input_file}' not found!")
        return
    
    try:
        # Create processor instance
        processor = ScreenMergeControlMap()
        
        # Process the JSON file
        print(f"Processing: {input_file}")
        results = processor.process_file(input_file, debug=False)
        
        # Prepare output data
        output_data = {
            "analysis_summary": {
                "input_file": input_file,
                "total_screens_detected": len(results),
                "processing_settings": {
                    "cut_delay_ms": processor.CUT_DELAY_MS,
                    "fold_end_into_prev": processor.FOLD_END_INTO_PREV,
                    "show_ui_on_exit": processor.SHOW_UI_ON_EXIT
                }
            },
            "screens": results
        }
        
        # Save to output file
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(output_data, f, indent=2, ensure_ascii=False)
        
        print(f"✓ Analysis complete! Output saved to: {output_file}")
        print(f"✓ Found {len(results)} screens")
        
        # Print brief summary
        for i, screen in enumerate(results):
            screen_type = "End Screen" if screen['is_end_screen'] else "UI Screen"
            print(f"  Screen {i+1} ({screen_type}): {screen['screen_start']} -> {len(screen['control_map'])} control steps")
        
    except Exception as e:
        print(f"Error processing file: {e}")
        return

if __name__ == "__main__":
    main()