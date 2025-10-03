import json


def resolve_target(
    target_id,
    is_to_screen_start,
    screen,
    id_to_cm,
    id_to_cond_num,
    flow_map,
    start_to_screen,
):
    if target_id is None:
        return "INVALID"
    if is_to_screen_start:
        if target_id in start_to_screen:
            return f"screen {target_id}"
        else:
            return "INVALID"
    # Follow chain in same screen
    current_id = target_id
    visited = set()
    while current_id not in visited:
        visited.add(current_id)
        if current_id not in screen["merged"]:
            return "INVALID"
        cm = id_to_cm.get(current_id)
        if cm is None:
            return "INVALID"
        action = flow_map.get(current_id, {}).get("action")
        if action in ["branch", "read", "write"]:
            return id_to_cond_num.get(current_id, "INVALID")
        if cm.get("exits_screen", False):
            if cm.get("to_screen_start", False):
                to_id = cm.get("to_id")
                if to_id:
                    return f"screen {to_id}"
                else:
                    return "INVALID"
            else:
                return "INVALID"
        else:
            next_id = cm.get("next_id") or cm.get("to_id")
            if next_id is None:
                return "INVALID"
            current_id = next_id
    return "INVALID"  # Loop detected


def generate_screen_conditions(flow_file, screen_file, output_file=None):
    with open(flow_file, "r") as f:
        flow_json = json.load(f)
    with open(screen_file, "r") as f:
        screen_json = json.load(f)

    flow_map = {step["id"]: step for step in flow_json["flow"]}
    screens = screen_json["screens"]
    start_to_screen = {s["screen_start"]: s for s in screens}

    output = "# Screen Conditions\n\n"

    for screen_idx, screen in enumerate(screens, 1):
        output += (
            f"## Screen {screen_idx} (screen_start: \"{screen['screen_start']}\")\n"
        )
        control_map = screen["control_map"]
        id_to_cm = {cm["id"]: cm for cm in control_map}

        cond_list = []
        cond_num = 1
        id_to_cond_num = {}
        for cm in control_map:
            step_id = cm["id"]
            action = flow_map.get(step_id, {}).get("action")
            if action in ["branch", "read", "write"]:
                cond_list.append(cm)
                cond_str = f"step{cond_num:03d}"
                id_to_cond_num[step_id] = cond_str
                cond_num += 1

        if not cond_list:
            output += "No conditions\n\n"
            continue

        output += f"- **Total Conditions**: {len(cond_list)}\n"

        for cm in cond_list:
            step_id = cm["id"]
            flow_step = flow_map[step_id]
            name = flow_step["title"]
            if not name:
                name = "Untitled"
            cond_str = id_to_cond_num[step_id]
            action = flow_step["action"]

            if action == "branch":
                true_target_init = flow_step["if_true_goto"]
                false_target_init = flow_step["if_false_goto"]
                true_to_screen_start = cm["true_to_screen_start"]
                false_to_screen_start = cm["false_to_screen_start"]
                true_out = resolve_target(
                    true_target_init,
                    true_to_screen_start,
                    screen,
                    id_to_cm,
                    id_to_cond_num,
                    flow_map,
                    start_to_screen,
                )
                false_out = resolve_target(
                    false_target_init,
                    false_to_screen_start,
                    screen,
                    id_to_cm,
                    id_to_cond_num,
                    flow_map,
                    start_to_screen,
                )
            else:  # read or write
                target_init = cm.get("next_id") or cm.get("to_id")
                to_screen_start = cm.get("to_screen_start", False)
                true_out = resolve_target(
                    target_init,
                    to_screen_start,
                    screen,
                    id_to_cm,
                    id_to_cond_num,
                    flow_map,
                    start_to_screen,
                )
                false_out = "INVALID"

            output += (
                f"- {cond_str}: {name} {{ true: {true_out}, false: {false_out} }}\n"
            )

        output += "\n"

    if output_file:
        with open(output_file, "w") as f:
            f.write(output)
    else:
        print(output)

    return output


# Example usage:
generate_screen_conditions(
    "json\\21eti_UDS_RU_HVAC_PN_42_Actuator_Calibration_cleaned.json",
    "ui_analysis\\screen_analysis_output_actua_calib.json",
    "json\\output.txt",
)
