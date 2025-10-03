import json
import re
from typing import Dict, List, Any


def process_html_tags(message: str) -> str:
    """
    Process common HTML-like tags in the message for markdown readability.
    """
    # Replace <br/> with new lines
    message = message.replace("<br/>", "\n")
    # Replace <b> and </b> with ** for bold
    message = re.sub(r"<b>(.*?)</b>", r"**\1**", message)
    # Replace &#9899; with bullet point
    message = message.replace("&#9899;", "•")
    return message


def process_json_messages(json_data: Dict[str, Any]) -> str:
    """
    Process the JSON flow to generate processed display messages.

    Args:
        json_data: The loaded JSON dictionary.

    Returns:
        Markdown string with processed messages.
    """
    flow = json_data.get("flow", [])
    metadata = json_data.get("metadata", {})
    main_title = metadata.get("main_title", "Unknown Procedure")

    # Step 1: Collect static variables from resolve_text_string actions
    # and also from javascript actions with simple string values
    static_vars: Dict[str, str] = {}
    for step in flow:
        if step.get("action") == "resolve_text_string" and "store_as" in step:
            var_name = step["store_as"]
            var_value = step.get("message", "")
            static_vars[var_name] = var_value
        elif step.get("action") == "javascript" and "store_as" in step:
            # For javascript actions, try to extract simple static values
            js_expr = step.get("Javascript Expression", [])
            if js_expr and len(js_expr) == 1:
                # If it's a simple value (not a complex expression)
                var_name = step["store_as"]
                var_value = str(js_expr[0])
                # Only include if it looks like a simple static value (number or simple string)
                if (
                    var_value.replace(".", "").replace("-", "").isdigit()
                    or var_value.startswith('"')
                    or var_value.startswith("'")
                ):
                    static_vars[var_name] = var_value

    # Step 2: Find display steps that contain ONLY static variables (no dynamic ones)
    # For simplicity, we check if the message contains any static var and assume all vars are static if present
    # In a full implementation, you could parse for all $vars and verify each is in static_vars
    processed_messages: List[Dict[str, str]] = []
    for step in flow:
        if step.get("action") == "display" and "message" in step:
            message = step["message"]
            # Find all potential variables (starting with $)
            potential_vars = re.findall(r"\$[a-zA-Z_][a-zA-Z0-9_]*", message)
            # Filter to static vars only
            static_vars_in_msg = [v for v in potential_vars if v in static_vars]
            if static_vars_in_msg:  # Has at least one static var
                # All vars must be static; if any potential var not in static_vars, skip (dynamic)
                if len(potential_vars) == len(static_vars_in_msg):
                    # Substitute static variables
                    processed_msg = message
                    for var, value in static_vars.items():
                        if var in processed_msg:
                            processed_msg = processed_msg.replace(var, value)
                    # Process HTML tags
                    processed_msg = process_html_tags(processed_msg)

                    processed_messages.append(
                        {
                            "step_id": step["id"],
                            "title": step.get("title", "Untitled"),
                            "original_message": message,
                            "processed_message": processed_msg,
                            "notes": f"Resolved variables: {', '.join(static_vars_in_msg)} from resolve_text_string steps.",
                        }
                    )

    # Step 3: Generate markdown
    md_content = f"# Processed Display Messages for {main_title}\n\n"
    md_content += "Below are the processed display messages from the JSON file. Only messages with resolved static variables are included. Plain text messages and those with dynamic variables are excluded.\n\n"

    for msg in processed_messages:
        md_content += f"## Step {msg['step_id']}: {msg['title']}\n"
        md_content += f"**Original Message**:\n"
        md_content += f"{msg['original_message']}\n\n"
        md_content += f"**Processed Message**:\n"
        md_content += f"{msg['processed_message']}\n"
        md_content += f"*(Note: {msg['notes']})*\n\n"

    if not processed_messages:
        md_content += "No display messages with resolved static variables were found in the JSON file.\n"

    md_content += "## Additional Notes\n"
    md_content += "- Only messages with resolved static variables are included.\n"
    md_content += (
        "- HTML-like tags (e.g., <br/>, <b>) are processed for markdown readability.\n"
    )

    return md_content


def main(json_file_path: str, output_md_path: str = None):
    """
    Main function to load JSON from file and generate markdown.

    Args:
        json_file_path: Path to the input JSON file.
        output_md_path: Optional path to save the markdown file.
    """
    with open(json_file_path, "r", encoding="utf-8") as f:
        json_data = json.load(f)

    md_output = process_json_messages(json_data)

    if output_md_path:
        with open(output_md_path, "w", encoding="utf-8") as f:
            f.write(md_output)
        print(f"Markdown saved to {output_md_path}")
    else:
        print(md_output)


# Example usage:
# main('path/to/your/json/file.json', 'output.md')

if __name__ == "__main__":
    # For testing with sample data, use the main function to generate markdown file
    sample_json_path = (
        "../json/merged_flow_and_commands_adjusted_suspension.json"  # Path to JSON file
    )
    output_md_path = "processed_messages.md"  # Output markdown file

    # Use the main function to process and save to file
    main(sample_json_path, output_md_path)
