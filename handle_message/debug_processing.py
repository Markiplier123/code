import sys
import json
import re

sys.path.append("..")
from handle_message import process_json_messages

with open(
    "../json/merged_flow_and_commands_adjusted_suspension.json", "r", encoding="utf-8"
) as f:
    data = json.load(f)

result = process_json_messages(data)
print("=== DEBUGGING ===")

# Check for static variables
flow = data.get("flow", [])
static_vars = {}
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
            print(f"JavaScript action found: {var_name} = {var_value}")
            # Only include if it looks like a simple static value (number or simple string)
            if (
                var_value.replace(".", "").replace("-", "").isdigit()
                or var_value.startswith('"')
                or var_value.startswith("'")
            ):
                static_vars[var_name] = var_value
                print(f"  -> Added as static variable")

print(f"Static variables found: {static_vars}")

# Check for display actions
display_steps = [
    step for step in flow if step.get("action") == "display" and "message" in step
]
print(f"Number of display steps: {len(display_steps)}")

for step in display_steps:
    message = step["message"]
    potential_vars = re.findall(r"\$[^ \n\t\r,.;:]+", message)
    static_vars_in_msg = [v for v in potential_vars if v in static_vars]
    print(f'Step {step["id"]}: {message[:50]}...')
    print(f"  Potential vars: {potential_vars}")
    print(f"  Static vars in message: {static_vars_in_msg}")
    print()
