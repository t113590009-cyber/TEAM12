# F3 課表模組介面說明

本模組提供 `src/f3_schedule.py` 的核心函式介面，所有函式皆接收 `state` 並回傳 `{"ok": bool, "data": any, "errors": list[dict]}` 結構。

## `build_schedule(state, student_id)`

建立學生一週 7 天、每天 12 節（節次 `1`～`9`、`a`、`b`、`c`）的課表矩陣。

- **課程**：僅納入已選且狀態非取消的課程時段。
- **活動**：僅納入已報名且狀態非取消的活動時段。
- **回傳 `data`**：`{"grid": ..., "stats": {"course_count": ..., "activity_count": ..., "free_slots": ...}}`。

## `find_free_blocks(state, student_id, scope=None, min_len=1)`

依指定星期與節次範圍搜尋至少 `min_len` 節的連續空堂。

- **支援的 `scope` 鍵名**：
  - 星期：`days`（如 `[2]`）、`day`（`1`～`7`），或 `start_day` / `end_day`。
  - 節次：`from_period` / `to_period` 或 `start_period` / `end_period`（預設 `1` 到 `c`）。
- **回傳 `data`**：區段清單，每筆包含 `day`、`start_period`、`end_period`、`length`。