# tests/fixtures/bad/ 壞資料檔

F6 `load_all` 的四種壞資料情境。每個資料夾都是完整的五個 JSON 檔(`rooms`、`courses`、`students`、`activities`、`enrollments`),
**只有一個瑕疵**,所以每個情境的預期錯誤剛好一筆。測試請用 `load_all(資料夾)`,只比對 `ok`、`code`、`detail`。

基底資料:2 間教室(R101、R102)、2 門課(1150001、1150002)、2 名學生(115590001、115590002)、1 個活動(A001)、
選課 (115590001, 1150001) 與報名 (115590001, A001)。

| 資料夾 | 瑕疵 | 預期錯誤 | 載入後 State |
| --- | --- | --- | --- |
| `invalid_record/` | `courses.json` 第 3 筆(index 2)課程 1150003 學分為 0 | 1 筆 `INVALID_RECORD`,detail:`file="courses.json"`、`index=2`、`errors[0].code="INVALID_CREDIT"` | 2 門課,其餘資料完整 |
| `reference_missing/` | `courses.json` 課程 1150003 的 `room_id` 為不存在的 `R999` | 1 筆 `REFERENCE_MISSING`,detail:`file="courses.json"`、`record_id="1150003"`、`field="room_id"`、`ref_id="R999"` | 2 門課,1150003 被跳過 |
| `missing_file/` | 缺少 `students.json` | 1 筆 `FILE_NOT_FOUND`,detail:`file="students.json"` | 學生為空,其餘照常 |
| `corrupt_file/` | `courses.json` 內容不是合法 JSON | 1 筆 `INVALID_FILE`,detail:`file="courses.json"`、`reason="NOT_JSON"` | 課程為空,其餘照常 |

說明:`missing_file/` 與 `corrupt_file/` 的 `enrollments.json` 兩份清單都是空的。因為選課與報名會引用學生與課程,
若檔案缺失或損毀時還有紀錄,會再連帶產生 `REFERENCE_MISSING`(這是載入順序造成的正常行為),為了讓每個情境只對應一種錯誤,這兩個資料夾不放選課紀錄。
