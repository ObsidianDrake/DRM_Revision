# MariaDB 資料字典與交易設計

2026-12-22 · Step 1 提案 · [ER 圖與案例](DATA_MODEL.md) · [DDL](schema/step1.sql) · [欄位對照](FIELD_MAPPING.md) · [遷移](MIGRATION.md)

[step1.sql](schema/step1.sql) 列出 25 張表的型別、NULL 條件、主鍵、唯一鍵、索引及外鍵。核心的改版與工作分工只涉及下方第 1 節的前兩組表。其餘表處理設定、選填功能、權限、稽核及移轉證據，可以分階段實作。**草案用於空白測試庫的設計評估，不可套在已有資料的庫上。** Step 2 已建立 [SQLAlchemy 模型](../backend/app/database/models/) 和 [Alembic rev_0001](../backend/migrations/versions/rev_0001.py)。實際建庫使用 [init-db](REVISION_WORKSPACE.md)，由獨立的 revision_schema_version 管理版本。〔OK-03、OK-63、2026-12-22 專案指示〕

[Alembic rev_0002](../backend/migrations/versions/rev_0002.py) 增加原檔分塊表。[rev_0003](../backend/migrations/versions/rev_0003.py) 增加預覽索引表，共 27 張應用資料表。[rev_0004](../backend/migrations/versions/rev_0004.py) 移除 Comment，保留 Note 並簡化主鍵。

## 1. 資料字典

### Project、Revision 與原檔

| 表 | 鍵與欄位 | 寫入規則 |
| --- | --- | --- |
| `projects` | PK id，唯一 (node_id, name, active_marker) | 去除前後空白，提議限制 160 字元並區分大小寫。使用中 active_marker=1，軟刪除時改 NULL 並填 deleted_at。保留舊 ID、每一版和原名，同名新專案有新 ID。 |
| `revisions` | PK id，唯一 (project_id, import_key)，另設 (project_id, id) 供複合參照 | document_ref、from_label、to_label 可空。imported_at 是原匯入時間，recorded_at 是本系統接收時間。archived_at 與內容、完成度分開。version 只管該版管理欄位。 |
| `project_heads` | PK project_id，複合 FK (project_id, revision_id) | Project 預設開啟哪一版，只有指向同一 Project 才有效。預設版切換有自己的 version。 |
| `revision_files` | PK id，FK revision_id，file_role、file_name、byte_size、sha256、file_bytes | 每個上傳原檔與附件一列。檔名僅供顯示。歷史檔案無法取得時不建假檔。 |
| `revision_file_chunks` | PK (file_id, chunk_no)，FK file_id → revision_files.id，data | 新原檔首塊後的資料，由 1 起編號。既有原檔不需轉換。 |
| `revision_file_spans` | PK (file_id, first_row)，索引 (file_id, last_line, first_row)，FK file_id → revision_files.id | 每批記錄原始行號、顯示列號的起訖、byte_offset 和 byte_count。索引可從原檔重建，不含原文，不計入 Legacy 對帳指紋。 |
| `revision_tools` | PK (revision_id, tool_id)，policy_id、tool_label、allow_second、sort_order、due_on | 匯入時固定工具、名稱、順序、2nd 能力及政策。到期日按工具各自更新及稽核。DATE 表示業務日，截止時區與時間待確認。 |

**匯入證據。** `source_manifest` 是有格式版本的 JSON 文字，記錄輸入格式、解析器、前後檔案資訊、來源提供的檢查碼、選項、摘要、附件清單、警告、節錄標記及來源定位方式。固定查詢使用關聯欄位。來源宣告筆數和實際寫入筆數分開。節錄檔不能靠統計數還原未提供內容。〔F2、F10、F13、OQ-A8〕

**內容類別。** `changes` 代表有異動，`empty` 代表已知為零，`incomplete` 代表節錄或已知缺漏。缺漏優先於數量，例如舊版全部子列隔離時仍為 incomplete。三者均不代表 Review 或結案。完整匯入須有明確的原始輸入，舊庫移轉允許只有來源記錄。〔B1、B13、R67〕

**原檔保存。** LONGBLOB 隨資料列一起提交或回滾，避免 NFS 路徑衝突與孤兒檔案。新檔的前 512 KiB 存在 `revision_files.file_bytes`，後續每塊最多 512 KiB，依 `chunk_no` 串流下載。長度與 SHA-256 均以完整檔案計算。舊版整檔欄位仍可直接下載。讀工作區只載入附件資訊。〔OK-32、OQ-D5、OQ-D8〕

### 異動與工作分工

| 表 | 鍵與欄位 | 寫入規則 |
| --- | --- | --- |
| `rule_changes` | PK id，唯一 (revision_id, source_key)，另設 (revision_id, id) 供複合參照 | source_key 為來源提供或首次解析後固化的識別碼，長度至多 128 bytes。sort_order 僅供排序。display_name、item_kind、change_type、is_implicit、source_location 與原文獨立。 |
| `change_sides` | PK (change_id, side_code) | old、new 各一側，body、description、operator_text、value_text、raw_text 保留文字精度和換行。缺標記的舊 Modified 另存 rule_changes.unsplit_text。 |
| `tool_work` | PK id，唯一 (change_id, tool_id) | (revision_id, change_id) 及 (revision_id, tool_id) 同時參照父表，杜絕跨版拼接。second_state、structure_version 管理位置。reviewed、reviewed_by、reviewed_at、review_version 共一份。 |
| `owner_work` | PK (work_id, owner_no)，owner_no 限 1 或 2 | 指派使用 owner_id、owner_label，判定使用 status_code、editor_id、status_at，QA 使用 qa_checked、qa_by、qa_at。三者各有版本。 |
| `annotations` | PK (change_id, target_key) | 每個目標一筆 Note，body 保留原文和換行，version 供並行寫入核對。工作表使用整條 Rule 的 `target_key=change`。 |
| `rule_categories` | PK id，name 唯一，sort_order、enabled | 選填的自訂 Rule Type。改名保留 ID，停用仍能查到舊選擇。選項編輯、排序需稽核。 |
| `change_categories` | PK change_id，FK category_id 可空 | 一條異動可選一種分類。此欄、系統異動類型和 Rule／DER／MTSK 種類互不影響。〔A7、B9〕 |

**狀態邊界。** 原文不可編輯。沒有設定過的分類或備註無資料列，讀取時視為版本 0。首次建立為 1。明確清空保留該列，分類改 NULL，備註改空字串，版本加一。判定回到未處理仍保留更動紀錄。取消勾選時欄位只表示當前事實，前次執行人及時間保留於稽核。〔R5、R6、R20〕

### 設定與身分

| 表 | 鍵與用途 | 邊界 |
| --- | --- | --- |
| `nodes` | PK id，code 唯一，sort_order、enabled、version | 設定入口建立，停用限制後續匯入。側欄可只顯示有使用中 Project 的節點。 |
| `node_aliases` | PK alias_code，FK node_id | 以外部 legacy_node_aliases 指定歷史別名對應。服務同時驗證正式名稱及別名不得互相遮蔽。 |
| `tools` | PK id，code 唯一 | 穩定工具代碼及顯示名稱，增減工具不需增加資料欄。 |
| `node_tools` | PK (node_id, tool_id)，FK policy_id | 每個 Node 可用工具的順序、啟用狀態、2nd 能力及預設政策。 |
| `workflow_policies` | PK id，唯一 (policy_code, policy_version) | definition 是經服務驗證的 JSON 文字，以 format_version 區分結構。修改新增一列，舊版繼續引用原 ID。 |
| `principals` | PK id，唯一 (provider, subject_key) | 區分 human 與 service。顯示名稱可重複。停用保留歷史關聯，操作身分由後端取得。 |
| `principal_aliases` | PK id，唯一 (source_scope, alias_text, principal_id) | 同名可有多位候選。人工確認唯一對應後才用於遷移。別名不作登入憑據。 |
| `teams` | PK id，code 唯一 | 群組和工具各自管理。 |
| `team_members` | PK (team_id, principal_id) | 同一身分可屬多組。 |
| `team_scopes` | PK (team_id, node_id, tool_id, capability) | 表示某組在指定 Node 及 Tool 上允許的操作。權限清單及多人跨組範圍待定，不以 Owner 位置推算群組。 |

政策只接受白名單欄位，例如 QA 是否啟用、依本人或 1st 或全部適用 Owner 判斷、允許狀態集合、Review 是否需 QA、改判後如何處理、完成算法及其版本。未確認時僅允許測試政策或保留歷史結果，不執行任意程式碼、不啟用正式結案。若日後定義完成時間，依確定的狀態轉換記錄結案、重開事件與規則 ID，不能用最後編輯時間替代。〔OK-16、R62～R64、D8、G3〕

### 稽核與遷移

| 表 | 鍵與用途 | 邊界 |
| --- | --- | --- |
| `audit_events` | PK id，唯一 (operation_id, event_no) | 將同一操作的欄位修改連在一起。記錄 happened_at、actor_id、source_kind、action_code、目標、欄位、前後值、result_version。見第 3 節。 |
| `migration_runs` | PK id，唯一 (snapshot_digest, plan_digest) | 固定來源快照及規則、範圍。manifest、run_state、起訖時間供對帳。 |
| `legacy_rows` | PK (run_id, source_table, source_id) | 原始值、問題及 mapped／isolated。成功時只填對應表的外鍵。只有核准別名可將不同舊 Node 對應至同一目標。 |

## 2. 資料庫與後端各自檢查什麼

| 檢查 | MariaDB 草案 | 後端在同一交易提交前檢查 |
| --- | --- | --- |
| 一個版本只屬於一個 Project | FK 及 project_heads 複合參照 | 驗證操作身分、目標未軟刪除、預設版選擇經確認。 |
| 每版設定 | revision_tools 主鍵 | 每版至少一個工具。新匯入需有各工具期限。Legacy 缺值列警告。 |
| 異動原文 | 側別限定 old／new，各至多一列 | New 只有 new、Removed 只有 old、Modified 各一。Legacy 無法拆分才允許 unsplit_text，不能同時寫兩種表示。 |
| 工具工作 | 相同異動與工具只能一列，所屬 Revision 一致 | 每筆異動覆蓋本版每個工具，不得遺漏。空版無工作。 |
| Owner | 每份工作最多 1st、2nd 各一列 | 必須有 1st。第二列依[分工表](DATA_MODEL.md#2-設定角色與歷史)檢查。已存在判定時不得因配置停用而刪除。 |
| 判定與勾選 | 狀態 0～4，勾選 0 或 1，取消時當前執行人和時間為 NULL | 按該工具的規則版本核對依賴。新簽核需已驗證身分及時間。歷史缺失值保持不明。 |
| 稽核 | 事件鍵唯一，外鍵核對 Project、Revision、Change 的歸屬 | 目標字串由服務產生，驗證欄位、前後值及版本，和異動共同提交。 |

## 3. 交易與並行

**匯入。** 串流解析和格式檢查在交易外完成。提交時核對 Project、設定版本與工具期限。一次寫入 Revision、檔案、工具快照、異動與工作、預設版及稽核。全數通過才 commit。若同時新增同名 Project，唯一鍵的失敗方只回報已存在的專案，不能悄悄改成追加新版本。〔R10～R13、R20〕

- **請求重送**使用同一 Project 內的 import_key，搭配正規化請求摘要 request_digest，涵蓋輸入位元組、目標與指定的設定及到期日。同鍵同摘要回傳原 Revision，同鍵不同內容回 409。新建 Project 的重送先核對同名專案及原請求鍵。競寫撞唯一鍵先回滾，再用新交易核對。
- **業務重複**是不同請求是否代表同一份改版。正式判定鍵、baseline 過濾及零異動預設版更新規則待確認。提議對可能重複的來源先提示再確認，不以檔名、版次文字或來源 MD5 設唯一限制。Step 4 試行規則以新檔完整位元組的 SHA-256 作 import_key，Legacy 使用含來源 ID 的獨立鍵。匯入成功後，空版和節錄版也會設為目前版本。檔名或期限變更時禁止藉由重送覆寫。〔B3～B6、R67〕

**編輯。** 先依 Project、Revision 順序取得共享讀鎖，確認仍可寫入。相同工具工作內需要一致判斷的操作，再按 work ID、owner_no 順序鎖定並重讀相關資料。不同工具不共用寫入版號。一般編輯不更新 Project 或 Revision 的共用計數。批次操作依相同順序取得鎖。〔R20、OK-34〕

| 寫入單位 | 預期版本 | 衝突處理 |
| --- | --- | --- |
| Owner 指派、判定、QA | assignment_version、status_version、qa_version 各自核對 | 同一位置的不同欄位可分開提交。若改判會使 QA 失效，同時核對 QA。 |
| 2nd 適用性、Review | structure_version、review_version | 更改位置或勾選時重讀所依賴的 Owner 版本，併發改判須重新檢查規則。 |
| Note | 每個目標各有 version，未建立時為 0 | 取得該異動的排他鎖後讀取內容並比對版號。清空保留空字串與新版號。 |
| 分類、到期日、設定 | 各自的 version | 初次寫入用唯一鍵防競爭，其後條件更新。 |

**註記的並行寫入**　[編輯服務](../backend/app/revisions/editing.py)的每次註記請求使用獨立交易。先以鎖定讀取確認 Revision 可寫並鎖住對應的 `rule_changes` 列，再做該交易的第一次一致性讀取，取得現有註記。這樣同一條異動的寫入可依序核對最新值。對尚不存在的 `annotations` 鍵再執行 `FOR UPDATE` 可能鎖住相鄰鍵之間的空間，讓不同 Rule 的首次新增互相等待。後續擴充時應維持上述讀取順序。

例如更新一位 Owner 的狀態，可在交易內使用下列條件更新。若政策另要求清除 QA 或 Review，相關資料和事件在同一交易內處理。

```sql
UPDATE owner_work
SET status_code = :status, editor_id = :actor, status_at = :now,
    status_version = status_version + 1
WHERE work_id = :work AND owner_no = :position
  AND status_version = :expected;
```

受影響筆數為 0 時回滾並重新查詢，區分目標不存在、無權操作及 HTTP 409。衝突回傳可見的最新值與版本，前端保留草稿。只有 commit 後可回報成功。多欄修改有任一處失敗必須整筆回滾。〔R6、R20〕

**軟刪除。** 一般修改共用 Project 讀鎖，刪除取得排他鎖，等已開始的修改結束。確認畫面讀取 Project 版本及該專案累積的稽核事件筆數。刪除交易取得鎖後用最新已提交資料重算，任何一項改變就要求再確認。此處依賴每次修改同交易追加事件且不刪除舊事件。避免只看最大事件 ID，因為不同交易可能以相反順序提交。刪除僅修改 Project 並寫入稽核，隨後拒絕該專案所有版本的寫入。〔專案刪除需求〕

**稽核。** 所有可寫入服務共用交易。以 `work/21/owner/2`、`status_code`、1 → 2、版本 3 為例，一次改判同時更新編輯人及時間。以 operation_id 分組，對有變動的欄位各留一筆。JSON 文字保留型別，SQL NULL 代表不存在，JSON null 代表欄位為空。大量匯入可記一個 IMPORT 事件，指向不可變的原始輸入和初始內容，非預設初值逐項留證。遷移依來源對照留證，不偽造過往操作。原始附件僅記 ID 與摘要，設定事件可無 Project。例行業務帳號不得更新或刪除稽核。〔R6、E7、D7〕

## 4. 查詢與相容性驗證

- 輸出以 `(sort_order, id)` 穩定分頁。先查命中的 change ID，再批次載入該頁的工作與 Owner。只有需要條文才讀取 change_sides。指定篩選、明細與匯出共用授權和條件。〔A3、C4、R21、R34〕
- `ix_change_page`、`ix_change_type`、`ix_change_name` 支援列表、異動類型及名稱前綴。名稱索引只取前 128 字，完整名稱仍保留。內文包含搜尋另限 Revision 範圍實測。工作佇列使用 `ix_owner_queue`，Review 與期限分別用 `ix_work_review`、`ix_rt_due`。以 EXPLAIN 與真實分布決定取捨。〔C5、D1、R21〕
- 目標 MariaDB 10.2.34、InnoDB、utf8mb4。DDL 以保守的索引長度設計，使用 BIGINT、DATETIME(6)、DATE、LONGTEXT、LONGBLOB。API 將長整數 ID 當字串傳遞。應用層驗證 JSON 結構，不依賴新版 SQL 功能或系統版本表。
- 新操作時間採 UTC，只有日曆期限使用 DATE。可編輯欄位的最後修改及操作者由稽核取得，狀態、QA、Review 另保留當前時間供查詢。遷移原始值和原文僅授權服務可讀。
- Step 2 在指定版本檢查嚴格模式、FK、CHECK、字元排序、封包大小、索引長度、備份還原及死鎖重試。實機驗證前不宣稱達到 100 人並行或相容性驗收。正式部署前由 DBA 確認公司對 MariaDB 10.2.34 的安全修補與維護安排。〔OK-30、OQ-C1～OQ-C3、專案環境限制〕

## 5. Step 1 檢查紀錄

2026-12-22 使用合成資料檢查。未連線到現有服務或公司資料庫。

| 項目 | 實際結果 |
| --- | --- |
| 來源欄位 | 讀取交接包 `legacy/legacy.schema` 的四張表，36 個欄位在對照表均各出現一次。 |
| 結構一致性 | 25 張表皆出現在 ER 圖及字典，39 條外鍵名稱無重複。 |
| Alpha 的兩版 | [合成 SQL](schema/acceptance.sql) 的三組查詢符合預期。第二版 3 筆異動、6 份工具工作、8 個 Owner 位置、6 份 Review 狀態、0 份已勾選。缺漏檢查回傳 0 列。 |
| 邊界 | 允許同版同名異動、跨 Node 同名 Project、軟刪除後同名重建。19 個無效案例均被拒絕，涵蓋跨版參照、重複鍵、Owner 位置、狀態、稽核歸屬和遷移對照。 |

關聯測試使用記憶體 SQLite 作測試替身，移除 MariaDB 的引擎、排序、一般索引和自動遞增語法，保留主鍵、外鍵、唯一及 CHECK 條件。此檢查無法驗證 MariaDB 語法、字元長度、鎖、效能或真實資料。Step 2 應在獨立空白 MariaDB 測試庫驗證 [DDL](schema/step1.sql)，再執行合成 SQL。合成 SQL 最後回滾測試列，先前建立的表仍會留在測試庫。
