import json
from typing import List, Dict, Optional, Tuple, Set


class ScreenMergeControlMap:
    """
    Screen merge and control map generator
    """
    
    def __init__(self):
        self.UI_ACTIONS = {"display", "display_progress_bar", "livedata", "choice", "end"}
        self.CUT_DELAY_MS = 3000  # ngắt màn nếu delay >= this
        self.FOLD_END_INTO_PREV = True  # True: gộp 'end' vào màn trước để tránh path chỉ có 'end'
        self.SHOW_UI_ON_EXIT = True

    def load_json_flow(self, file_path: str) -> Dict:
        with open(file_path, "r", encoding="utf-8") as f:
            return json.load(f)

    def index_flow(self, flow_items: List[Dict]) -> Dict[str, Dict]:
        return {it["id"]: it for it in flow_items}

    def is_ui_cut(self, step: Dict) -> bool:
        action = step.get("action", "")
        if action in self.UI_ACTIONS:
            return True
        if action == "delay_ms" and isinstance(step.get("delay_ms"), int) and step["delay_ms"] >= self.CUT_DELAY_MS:
            return True
        return False

    def find_next_sequential(self, flow_items: List[Dict], current_id: str) -> Optional[str]:
        for i, it in enumerate(flow_items):
            if it["id"] == current_id:
                if i + 1 < len(flow_items):
                    return flow_items[i+1]["id"]
                return None
        return None

    def next_candidates(self, step: Dict, flow_items: List[Dict], current_id: str) -> List[str]:
        action = step.get("action", "")
        if action == "branch":
            out = []
            if step.get("if_true_goto"):  out.append(step["if_true_goto"])
            if step.get("if_false_goto"): out.append(step["if_false_goto"])
            return out  # KHÔNG thêm next tuần tự ở đây
        if action == "goto":
            tgt = step.get("target")
            return [tgt] if tgt else []
        if action == "end":
            return []
        ns = self.find_next_sequential(flow_items, current_id)
        return [ns] if ns else []

    def trace_until_next_ui(self, flow_items: List[Dict], start_id: str) -> List[List[str]]:
        flow_idx = self.index_flow(flow_items)
        results: List[List[str]] = []

        def dfs(current_id: str, path: List[str], seen: Set[str]):
            step = flow_idx.get(current_id)
            if not step:
                results.append(path.copy())
                return

            cands = self.next_candidates(step, flow_items, current_id)

            # 1) Khép vòng: ghi nhận và KHÔNG mở rộng từ cạnh đó
            for nxt in cands:
                if nxt is None:
                    continue
                if nxt in seen:
                    results.append(path + [nxt])

            # 2) Phân loại candidate
            ui_next, non_ui_next = [], []
            for nxt in cands:
                if nxt is None:
                    continue
                st_next = flow_idx.get(nxt, {})
                if self.is_ui_cut(st_next):
                    ui_next.append(nxt)
                else:
                    if nxt not in seen:
                        non_ui_next.append(nxt)

            # 3) Có UI kế → PHẢI hiện nó ra trước khi nhảy:
            #    đẩy path + [ui_node] vào kết quả (mỗi UI candidate một list riêng)
            if self.SHOW_UI_ON_EXIT == True:
                for ui in ui_next:
                    results.append(path + [ui])

            # 4) Nếu không còn non-UI để đi tiếp → dừng (đừng thêm path trống nữa vì ta đã add ở (3))
            if not non_ui_next:
                if not ui_next and not cands:
                    # Trường hợp thật sự cụt (không có candidate nào)
                    results.append(path.copy())
                return

            # 5) Vào các nhánh không phải UI
            for nxt in non_ui_next:
                dfs(nxt, path + [nxt], seen | {nxt})

        dfs(start_id, [start_id], {start_id})

        # 6) Unique kết quả
        uniq, seen_paths = [], set()
        for p in results:
            t = tuple(p)
            if t not in seen_paths:
                uniq.append(p); seen_paths.add(t)
        return uniq

    def detect_screens(self, flow_items: List[Dict]) -> List[Tuple[str, List[List[str]]]]:
        screens = []
        for i, it in enumerate(flow_items):
            if self.is_ui_cut(it):
                start_id = it["id"]
                paths = self.trace_until_next_ui(flow_items, start_id)
                if it.get("action") == "end" and self.FOLD_END_INTO_PREV:
                    paths = []  # bỏ path chỉ có end
                screens.append((start_id, paths))
        return screens

    def longest_common_prefix(self, paths: List[List[str]]) -> List[str]:
        if not paths:
            return []
        min_len = min(len(p) for p in paths)
        lcp = []
        for i in range(min_len):
            tok = paths[0][i]
            if all(p[i] == tok for p in paths):
                lcp.append(tok)
            else:
                break
        return lcp

    def _edges_from_paths(self, paths: List[List[str]]) -> Set[Tuple[str, str]]:
        edges: Set[Tuple[str, str]] = set()
        for p in paths:
            for a, b in zip(p, p[1:]):
                edges.add((a, b))
        return edges

    def merge_paths_for_one_screen(self, paths: List[List[str]], flow_items: List[Dict]) -> List[str]:
        """
        Sắp thứ tự step trong 1 màn:
        - Gặp branch: đi TRỌN VẸN nhánh True trước, sau đó TRỌN VẸN nhánh False.
        - Không xen kẽ giữa hai nhánh → dễ đánh số step_no.
        - Chỉ đi trong tập node 'allowed' (hợp các path).
        """
        if not paths:
            return []

        allowed: Set[str] = set()
        for p in paths:
            allowed.update(p)

        flow_idx = self.index_flow(flow_items)

        def is_ui(sid: Optional[str]) -> bool:
            if not sid: return False
            return self.is_ui_cut(flow_idx.get(sid, {}))

        def nexts_in_allowed(sid: str) -> List[str]:
            st = flow_idx.get(sid, {})
            cands = self.next_candidates(st, flow_items, sid)
            return [c for c in cands if c in allowed]

        merged: List[str] = []
        seen: Set[str] = set()

        def add(sid: Optional[str]):
            if sid and sid in allowed and sid not in seen:
                merged.append(sid)
                seen.add(sid)

        def walk(sid: Optional[str]):
            """Đi tuyến tính; gặp branch thì True trước, rồi False; gặp UI thì dừng."""
            if sid is None or sid not in allowed or sid in seen:
                return
            st = flow_idx.get(sid, {})
            if not st:
                add(sid); return

            if is_ui(sid):
                add(sid); return

            act = st.get("action", "")
            if act == "branch":
                add(sid)
                t = st.get("if_true_goto")
                f = st.get("if_false_goto")
                # TRUE trước
                if t in allowed:
                    if is_ui(t): add(t)
                    else:        walk(t)
                # FALSE sau
                if f in allowed:
                    if is_ui(f): add(f)
                    else:        walk(f)
                return

            # node thường
            add(sid)
            cands = nexts_in_allowed(sid)
            if not cands: return
            nxt = cands[0]
            if is_ui(nxt): add(nxt)
            else:          walk(nxt)

        # UI-start của màn
        start_id = paths[0][0]
        add(start_id)
        nxts = nexts_in_allowed(start_id)
        if nxts:
            walk(nxts[0])

        # Quét nốt nếu còn node thuộc màn chưa đi (phòng case rời rạc)
        for sid in list(allowed):
            if sid not in seen:
                walk(sid)

        return merged


    def build_control_map_ids(self, merged: List[str], flow_items: List[Dict]) -> List[Dict]:
        """
        Sinh control-map cho 1 màn:
        - UI mở màn có entry; UI-điểm-đến KHÔNG có entry.
        - CHỈ gắn exits_screen/next_id dựa trên next_candidates(step, …) của chính step đó.
        - Branch: bỏ exits_screen tổng quát; chỉ để cờ theo outcome (true/false).
        """
        flow_idx = self.index_flow(flow_items)
        id_pos = {sid: i for i, sid in enumerate(merged)}
        cm: List[Dict] = []

        def is_ui_start(xid: Optional[str]) -> bool:
            if not xid:
                return False
            st = flow_idx.get(xid, {})
            return self.is_ui_cut(st)

        for i, sid in enumerate(merged):
            step = flow_idx.get(sid, {})
            action = step.get("action", "")
            delay_ms = step.get("delay_ms")

            # 1) UI node
            if action in self.UI_ACTIONS:
                if i == 0:
                    cm.append({
                        "id": sid,
                        "step_no": len(cm) + 1,
                        "type": "ui" if action != "end" else "end",
                        "exits_screen": False,
                        "delay_ms": None
                    })
                else:
                    # Gắn thoát màn cho bước trước CHỈ khi UI này thật sự là next của bước trước
                    if cm and cm[-1].get("type") != "branch":
                        prev_id = merged[i-1]
                        prev_step = flow_idx.get(prev_id, {})
                        valid_nexts = set(self.next_candidates(prev_step, flow_items, prev_id))
                        if sid in valid_nexts:
                            cm[-1]["exits_screen"] = True
                            cm[-1]["to_id"] = sid
                            cm[-1]["to_screen_start"] = True
                            # Phân biệt exit_reason: "end" nếu action="end", "ui" nếu là UI khác
                            cm[-1]["exit_reason"] = "end" if action == "end" else "ui"
                continue

            # 2) CUT delay
            if action == "delay_ms" and isinstance(delay_ms, int) and delay_ms >= self.CUT_DELAY_MS:
                cm.append({
                    "id": sid,
                    "step_no": len(cm) + 1,
                    "type": "cut_delay",
                    "exits_screen": True,
                    "delay_ms": delay_ms,
                    "exit_reason": "cut_delay"
                })
                continue

            # 3) BRANCH (không đặt exits_screen chung)
            if action == "branch":
                t = step.get("if_true_goto")
                f = step.get("if_false_goto")
                cm.append({
                    "id": sid,
                    "step_no": len(cm) + 1,
                    "type": "branch",
                    "delay_ms": None,
                    "true_id": t,
                    "false_id": f,
                    "true_exits_screen": bool(t and (t not in id_pos or is_ui_start(t))),
                    "false_exits_screen": bool(f and (f not in id_pos or is_ui_start(f))),
                    "true_to_screen_start": bool(t and is_ui_start(t)),
                    "false_to_screen_start": bool(f and is_ui_start(f)),
                })
                continue

            # 4) GOTO
            if action == "goto":
                tgt = step.get("target")
                entry = {
                    "id": sid,
                    "step_no": len(cm) + 1,
                    "type": "goto",
                    "exits_screen": bool(tgt and is_ui_start(tgt)),
                    "delay_ms": None,
                    "to_id": tgt,
                    "to_screen_start": bool(tgt and is_ui_start(tgt)),
                }
                # Nếu đích là non-UI và vẫn thuộc màn hiện tại, có thể bổ sung next_id cho tiện đọc:
                if tgt and not is_ui_start(tgt) and tgt in id_pos:
                    entry["next_id"] = tgt
                cm.append(entry)
                continue

            # 5) SEQ (mặc định) — LẤY ĐÍCH THẬT TỪ next_candidates
            entry = {
                "id": sid,
                "step_no": len(cm) + 1,
                "type": "seq",
                "exits_screen": False,
                "delay_ms": None,
                "next_id": None
            }

            cands = self.next_candidates(step, flow_items, sid)
            if cands:
                # Ưu tiên UI (thoát màn)
                ui_cands = [x for x in cands if is_ui_start(x)]
                if ui_cands:
                    entry["exits_screen"] = True
                    entry["to_id"] = ui_cands[0]
                    entry["to_screen_start"] = True
                    # Kiểm tra nếu target là step có action="end" thì exit_reason="end"
                    target_step = flow_idx.get(ui_cands[0], {})
                    entry["exit_reason"] = "end" if target_step.get("action") == "end" else "ui"
                else:
                    # Non-UI trong cùng màn
                    in_screen = next((x for x in cands if x in id_pos), None)
                    if in_screen:
                        entry["next_id"] = in_screen

            cm.append(entry)

        return cm

    def analyze_and_merge_screens(self, flow_items: List[Dict]) -> List[Dict]:
        screens = self.detect_screens(flow_items)
        out = []
        for start_id, paths in screens:
            merged = self.merge_paths_for_one_screen(paths, flow_items) if paths else []
            cm = self.build_control_map_ids(merged, flow_items) if merged else []
            it = {
                "screen_start": start_id,
                "paths": paths,
                "merged": merged,
                "control_map": cm,
                "is_end_screen": (next((s for s in flow_items if s["id"] == start_id), {}).get("action") == "end")
            }
            out.append(it)
        return out

    def process_file(self, file_path: str, debug: bool = False) -> List[Dict]:
        """Main method to process JSON file and return results"""
        data = self.load_json_flow(file_path)
        flow_items = data.get("flow", [])
        
        if debug:
            print(f"Processing file: {file_path}")
            print(f"Total flow items: {len(flow_items)}")
            
        results = self.analyze_and_merge_screens(flow_items)
        
        if debug:
            print(f"Total screens detected: {len(results)}")
            for i, screen in enumerate(results):
                print(f"Screen {i+1}: start_id={screen['screen_start']}, paths_count={len(screen['paths'])}, merged_count={len(screen['merged'])}")
                if len(screen['paths']) > 0:
                    print(f"  First path: {screen['paths'][0] if screen['paths'] else 'None'}")
                    
        return results
    
    def debug_paths_for_screen(self, start_id: str, flow_items: List[Dict]) -> Dict:
        paths = self.trace_until_next_ui(flow_items, start_id)
        merged = self.merge_paths_for_one_screen(paths, flow_items) if paths else []
        edges = list(self._edges_from_paths(paths)) if paths else []
        return {
            "start_id": start_id,
            "raw_paths": paths,
            "merged_path": merged,
            "edges_count": len(edges),
            "paths_count": len(paths),
            "unique_nodes": len(set().union(*paths)) if paths else 0
        }
