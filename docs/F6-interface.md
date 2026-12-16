# F6 資料儲存與載入：模組函式介面表

模組：`src/f6_storage.py`｜負責：B（存取）、E（測試）｜依據：資料格式書第 7、9 章、需求規格 F6

回傳一律是 `{ok, data, errors}`；業務錯誤不拋例外。F6 依賴共用層的 `State`、`make_error`／`make_result`、`validate_room`／`validate_course`／`validate_student`／`validate_activity`，不依賴 F2～F5。

## 公開函式

| 函式 | 輸入 | 輸出 | 說明 |
| --- | --- | --- | --- |
| `save_all(state, folder)` | `state`：State；`folder`：資料夾路徑（str 或 Path） | `ok`、`data={"folder": str, "files": [已寫入檔名]}`、`errors` | 資料夾不存在就建立；寫出五個 JSON，每檔先寫 `.tmp` 再用 `os.replace` 取代。不修改 `state` |
| `load_all(folder)` | `folder`：資料夾路徑 | `ok`、`data=State`、`errors` | 依 rooms → courses → students → activities → enrollments 載入；有任何錯誤時 `ok=False`，但 `data` 仍是可用的 State，程式不中止 |

`save_all` 與 `load_all` 往返後 State 相等（空資料集也可以）。

## 檔案格式

| 檔名 | 內容 |
| --- | --- |
| `rooms.json`、`courses.json`、`students.json`、`activities.json` | `{"version": 1, "records": [記錄…]}`，依代號排序 |
| `enrollments.json` | `{"version": 1, "course_enrollments": [{student_id, course_id}…], "activity_signups": [{student_id, activity_id}…]}`，依 (學號, 代號) 排序 |

UTF-8、`ensure_ascii=False`、`indent=2`、`sort_keys=True`，檔尾有換行。

## 錯誤碼與 detail

| 錯誤碼 | 發生函式 | 發生情況 | detail | 處理 |
| --- | --- | --- | --- | --- |
| `INVALID_FILE` | save_all | 無法建立資料夾 | `{file, reason: "WRITE_FAILED", os_error}` | `data=None`，不寫任何檔 |
| `INVALID_FILE` | save_all | 某檔寫入失敗 | `{file, reason: "WRITE_FAILED", os_error}` | 其他檔照常寫，`data.files` 只列成功的 |
| `FILE_NOT_FOUND` | load_all | 檔案不存在（資料夾不存在時五個檔都缺） | `{file}` | 該檔以空資料載入 |
| `INVALID_FILE` | load_all | 檔案無法讀取、不是合法 JSON、結構不對 | `{file, reason}`，`reason` 為 `READ_FAILED`、`NOT_JSON`、`BAD_STRUCTURE` | 該檔以空資料載入，其他檔照常 |
| `INVALID_RECORD` | load_all | 單筆驗證失敗；選課／報名紀錄欄位缺漏或型態不對、指向已取消課程（detail.errors 內為 `COURSE_CANCELLED`）、重複（detail.errors 內為 `DUPLICATE_ID`） | `{file, index, errors}`，`errors` 為該筆的錯誤清單 | 跳過該筆 |
| `REFERENCE_MISSING` | load_all | 課程或活動引用的教室不存在；選課／報名引用的學生、課程、活動不存在 | `{file, record_id, field, ref_id}`；選課報名的 `record_id` 為 `"學號:課號或活動代號"` | 跳過該筆，每個缺少的引用各一筆 |

## 載入規則補充

- 只做欄位與引用驗證，不做衝堂、學分、人數上限檢查（資料格式書 9.2）。
- 驗證與 F1 共用同一組函式，`is_new=True`，所以重複代號也會被跳過並記為 `INVALID_RECORD`。
- 單筆記錄若同時有 `NOT_FOUND` 與其他欄位錯誤，只記 `INVALID_RECORD`（`NOT_FOUND` 不列入 detail.errors）；只有 `NOT_FOUND` 才記 `REFERENCE_MISSING`。
- 測試比對 `code` 與 `detail`，不比對 `message`。

## 呼叫範例

```python
result = load_all("data")
state = result["data"]          # 即使有錯誤也可用
for error in result["errors"]:  # 由 main 顯示
    print(error["code"], error["detail"])

save_all(state, "data")
```

## main.py 的接法

| 函式 | 說明 |
| --- | --- |
| `load_state(folder="data")` | 呼叫 `load_all`，用 `print_load_report` 顯示錯誤後回傳 `data`；有問題只提示，程式不中止 |
| `print_load_report(errors)` | `FILE_NOT_FOUND` 只印一行「找不到 xxx.json，以空資料載入」，其餘錯誤用統一格式 `print_errors` 印出 |
| `save_state(state, folder="data")` | 呼叫 `save_all`，用 `show_result` 顯示「資料已存檔」或錯誤 |
| `main(data_dir="data")` | 啟動時 `load_state`，離開選單（含 Ctrl+C、EOF）後一律 `save_state` |

**已知風險（未解決，需組內決定）**：`main` 離開時一律存檔。若啟動時某檔 `INVALID_FILE`（損毀）或單筆被跳過（`INVALID_RECORD`、`REFERENCE_MISSING`），那些內容已被「以空資料載入」或丟掉，離開時 `save_all` 會把原檔覆蓋成不含它們的版本，原始壞資料就無法人工修復。實測：把 `rooms.json` 改成 `{broken` 後啟動再離開，`rooms.json` 被覆蓋成空資料。可行的對策：載入有 `INVALID_FILE` 時先把原檔備份成 `.bak`，或離開時詢問是否存檔。

## 測試對應

| 類型 | 檔案 |
| --- | --- |
| 空資料集往返、壞 JSON、缺檔、壞記錄、引用缺失 | `tests/test_f6_additional.py`（其餘 F6 測試檔請 E 補列） |
| `main.py` 的 `load_state`／`save_state`、離開自動存檔 | `tests/test_main_f6.py` |
| F8 候選資料可被 `load_all` 載入 | `tests/test_f8_fixtures.py` |

## 修改紀錄

| 版本 | 日期 | 內容 | 修改者 |
| --- | --- | --- | --- |
| v1 | 2026-12-（待填） | 第 11 週補 F6 介面表，依 `f6_storage.py` 現況整理 | B |
