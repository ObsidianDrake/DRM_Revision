# Legacy 欄位對照

2026-12-22 · Step 1 · [回資料模型](DATA_MODEL.md) · [建表草案](schema/step1.sql) · [遷移驗收](MIGRATION.md)

範圍是交接包 `29024ed` 的 `legacy/legacy.schema`，共 4 張表、36 個欄位。欄位語意依 `docs/08_legacy_migration.md` 第 3 節與 `legacy/findings.md` 更正表。以下僅對照公司 Legacy 資料與 Revision 工作區。〔OK-03、OK-63、2026-12-22 專案指示〕

## 1. 保留來源的方法

- 每筆納入範圍的來源都記在 `legacy_rows`，鍵為 `(run_id, source_table, source_id)`。下表的「原值」一律指 `legacy_rows.raw_record` 內的同名欄位。即使成功轉換也保留完整原值，例外寫入 `issues`。
- `mapped` 指到一個目標 ID，子記錄依其父層在同一批次的對照取得外鍵。缺父層、無合法目標或未知狀態的資料標為 `isolated`，完整保留且不出現在工作清單。範圍外的資料另計筆數，不複製內容。
- 原值以具型別的 JSON 物件保存，逐欄區分 NULL、空字串、數值與文字。二進位值用明確的 Base64 型別標記。日期保留來源字串和精度。有可靠時區才轉成 UTC，無法判斷時目標時間留空並報告。不得用遷移時間補操作時間。〔G3、E6〕
- Legacy 只為 `legacy_tool_code` 指定的來源工具建立歷史工作。每個對應成功的 `rule` 建立一筆 `rule_changes` 與一筆 `tool_work`。下表「1st」和「2nd」分別指這份工作下 `owner_work.owner_no` 等於 1 和 2。〔交接包 `docs/01_background.md` 第 6 節、OK-14〕

## 2. 逐欄對照

### Node 與 Project

| 來源欄位 | 目標 | 轉換與例外 |
| --- | --- | --- |
| `node.id` | `legacy_rows.node_id` → `nodes.id` | 依穩定來源 ID 對應。只有核准的節點別名可合併，多對一列入對帳。 |
| `node.name` | `nodes.code`、`node_aliases.alias_code` | 依照私人設定檔的 `legacy_node_aliases` 對應別名，預設沿用來源名稱。未確認的相似名稱不可合併。〔OK-12〕 |
| `project.id` | `legacy_rows.project_id` → `projects.id` | 同名或不同 ID 不能擅自合併。 |
| `project.name` | `projects.name` | 去前後空白。空名、超長、同 Node 判重碰撞列入隔離，經核對決定顯示名，原值不改。〔B11〕 |
| `project.node` | `projects.node_id` | 查同批次 Node 對照。缺失或空值隔離 Project，子層跟隨列出原因。 |
| `project.create_date` | `projects.created_at` | 依來源時區轉換。 |
| `project.due_date` | 原值 | 自由文字，格式未知。保留供查核，不能取代工具期限。〔交接包 `docs/08_legacy_migration.md` 第 3 節〕 |
| `project.progress` | 原值 | 保留舊衍生比例，舊庫對帳時依觸發器的分子、分母重算。〔R63〕 |

### Revision

| 來源欄位 | 目標 | 轉換與例外 |
| --- | --- | --- |
| `revision.id` | `legacy_rows.revision_id` → `revisions.id`、`revisions.import_key` | 使用來源資料集識別與舊 ID 組成 Legacy 命名空間的匯入鍵。同檔名、同內容的不同 ID 分別保留。〔B4〕 |
| `revision.project` | `revisions.project_id` | 查同批次 Project 對照。找不到就隔離，不能靠檔名猜專案。〔B6〕 |
| `revision.report` | `revisions.source_manifest`、`revisions.from_label`、`revisions.to_label` | 留原檔名。僅在 `<左>_vs_<右>.CPreport` 可唯一切分時填標籤。允許同版自比及斷鏈，無法證實的文號、檢查碼留空。附件確認後另寫 `revision_files`。〔B3、B6、B7〕 |
| `revision.status` | 原值 | 分列 Activate／Done。目標 `revisions.content_state` 依來源子列及隔離結果判定。空版 513 筆 Activate 一併保存。〔B13〕 |
| `revision.create_date` | `revisions.imported_at` | 保留舊匯入時間。遷移寫入時間另記 `revisions.recorded_at`。舊匯入人不明，`imported_by` 留空。 |
| `revision.due_date` | `revision_tools.due_on` | 只填來源工具。依業務日曆取日期，若有時分秒，保留原值並列精度差異待核對。〔OK-17、E6〕 |
| `revision.finish_rules` | 原值 | 用該版來源 `done > 0` 計數核對，差異列入報告。〔交接包 `docs/08_legacy_migration.md` 第 2 節〕 |
| `revision.total_rules` | 原值 | 按舊 Revision ID 重算實際 Rule 數，對照已搬與隔離筆數。不能依這個數字補造 Rule。〔A3〕 |
| `revision.update_time` | 原值 | 保留最後異動時間供歷史查詢。無法推算完成時間。〔G3〕 |

### Rule

| 來源欄位 | 目標 | 轉換與例外 |
| --- | --- | --- |
| `rule.id` | `legacy_rows.change_id` → `rule_changes.id`、`rule_changes.source_key` | 來源鍵使用舊 ID。以舊 ID 的穩定順序產生顯示順序，保留同名各筆。〔C6〕 |
| `rule.revision` | `rule_changes.revision_id` | 缺父層隔離，絕不塞進新建的假 Revision。〔C6〕 |
| `rule.name` | `rule_changes.display_name`、`change_sides.rule_name` | 整段保留空白、標點及大小寫。空值列例外。不能假設第一個空白是名稱邊界。〔C5〕 |
| `rule.description` | `change_sides.body` 或 `rule_changes.unsplit_text` | 依第 3 節分側。原始標記留在來源。不補造兩份相同的條文。〔C1～C4、C7〕 |
| `rule.rule_type` | `rule_changes.change_type` | New → new、Modified → modified、Remove → removed。無法識別者隔離。舊資料的 `item_kind` 一律 unknown。〔A7、B9〕 |
| `rule.owner` | 1st 的 `owner_work.owner_label`、`owner_work.owner_id` | 留來源名稱。只連到已確認且唯一的帳號，無法對應的姓名仍可顯示。〔D1、D2〕 |
| `rule.editor` | 1st 的 `owner_work.editor_id`、原值 | 最後改判人。AUTO 留作來源標記，不建立真人帳號，不由 Owner 推算。〔B10、D1〕 |
| `rule.done` | 1st 的 `owner_work.status_code` | 保留 0～4 狀態，無效或 NULL 不默認成 0。〔A6〕 |
| `rule.qa_editor` | 1st 的 `owner_work.qa_by`、原值 | 勾選且身分已核對才連結。未勾仍有名字則只保留原值。〔D4〕 |
| `rule.qa` | 1st 的 `owner_work.qa_checked` | 0 或 1 原樣保留，狀態不一致加警告。無時間證據，`qa_at` 留空。〔D8〕 |
| `rule.reviewer` | `tool_work.reviewed_by`、原值 | 勾選且身分已核對才連結。未勾的人名不推定是指派、簽核或上次執行者。〔D5〕 |
| `rule.review` | `tool_work.reviewed` | 0 或 1 原樣保留，`reviewed_at` 留空。只有一份 Review。〔D5、OK-14〕 |
| `rule.sc_qa_editor` | 2nd 的 `owner_work.qa_by`、原值 | 沿用 1st 的姓名對應方法，不能將第二位 QA 執行人視為 Reviewer。〔OK-14〕 |
| `rule.sc_qa` | 2nd 的 `owner_work.qa_checked` | 有勾即保留，即使 `sc_done=0`。不重新執行新系統勾選條件。〔D8〕 |
| `rule.note` | `annotations.body` | 整條異動共用一份 `target_key=change`、`annotation_kind=note`。NULL 不建列，空字串和換行如實存。不推測是否曾被清空。 |
| `rule.update_date` | 原值 | 記錄任何欄位最後變更的時間。兩個 Owner 的 `status_at` 都留空。〔G3〕 |
| `rule.sc_done` | 2nd 的 `owner_work.status_code`、原值 | 0～4，與 1st 分別對帳。只有預設 0 時依第 3 節處理。〔A5、D6〕 |
| `rule.sc_owner` | 2nd 的 `owner_work.owner_label`、`owner_work.owner_id` | 不複製 1st，不由 `sc_editor` 自動指派。〔D1、D6〕 |
| `rule.sc_editor` | 2nd 的 `owner_work.editor_id`、原值 | 保留最後改判人，有名字但沒有判定時列待核對。〔D6〕 |

## 3. 可測試的轉換規則

**條文分側。** New 只建 new 側，Remove 只建 old 側，正文整段存入 body。Modified 只有在一組明確的 `[Old]`、分隔用 `<br>`、`[New]` 且標記配對完整時才拆兩側。只移除能辨識的舊差異標籤，包括 blue、green、red、gree 的 span 配對。保留文字內的 `<`、`>`、換行與未知字串。遇到缺標記、複數候選或破損配對時，整段留在 unsplit_text，兩側暫缺，標記待核對。歷史內容一律當純文字顯示。〔C1～C4、C7〕

**第二位 Owner。** 先檢查兩組狀態皆為 0～4、三個勾選皆為 0／1。無法解讀的資料保留來源並隔離。任何一個 `sc_owner`、`sc_editor`、`sc_qa_editor` 有非空白文字，或 `sc_done` 非 0，或 `sc_qa=1`，都保留 2nd 列。歷史有工作證據但無法證實「必須指派」時，`second_state=unknown`。無證據且該版支援 2nd 時，同樣標為 unknown 但不建立空位置。確定未啟用且無證據才填 none。舊版是否有 2nd 由該版有效資料判定。新匯入的角色配置由使用者在設定畫面管理。〔A5、D6、D8、交接包 `docs/08_legacy_migration.md` 第 3 節〕

**狀態與人名。** 兩組代碼 0、1、2、3、4 對應未處理、Coding、Wording、Reject、Reject-Completed。上線前核對公司內原程式 T1。別名以來源範圍和已確認的對照表解析，零個或多個候選皆保留原值並列報告。舊資料的使用者未經新系統驗證，不會因此取得登入或群組權限。〔A6、D1、OQ-A4〕

## 4. 新匯入與舊資料的差異

| 項目 | 新匯入可接收 | Legacy 處理 |
| --- | --- | --- |
| 輸入與版次 | manifest 保存文件、前後輸入檔名及來源提供的檢查碼、產生器、解析器版本、警告、摘要與實際異動數。原檔另存。 | 只有報告名，缺少的資料留空。比對結果優先用實際異動筆數核對。〔B6、F10、F13〕 |
| 異動 | `item_kind` 支援 rule／der／mtsk，`change_type` 支援 new／modified／removed。可另記 `is_implicit`。 | 種類 unknown，Implicit 未證實時留 NULL。AUTO 只保留證據。自訂 Rule Type 使用獨立分類。〔B9、B10、F9、R66〕 |
| 原文 | 舊、新各側可帶 name、body、des、op、value、raw，分別對應 rule_name、body、description、operator_text、value_text、raw_text。value 以文字存。 | 只能還原 body 的列，其餘欄位留空。缺一側和該側內容為空是兩種情況。〔C7、F3、F8〕 |
| 來源位置 | 每筆可保存原檔角色、實際行號範圍或來源物件定位。依 Old／New 原文顯示 Diff，忽略 Auto Compared。 | 以舊表名與 ID 定位，不造行號。〔F4、專案原文比較需求〕 |

新格式欄位對照參考交接包 `import_format/change_set_format_draft.md`，不要求產生器已支援 JSON。正式交換格式待與 drm_diff 維護者確認。〔OK-64、OQ-A8〕
