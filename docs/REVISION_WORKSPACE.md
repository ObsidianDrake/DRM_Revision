# DRM_Revision 改版工作區

2026-12-31 · [計畫](PLAN.md) · [交接需求對照](HANDOFF_REVIEW.md) · [資料字典](DATABASE_SCHEMA.md) · [Legacy 對帳設計](MIGRATION.md)

Step 2 建立新版資料庫及遷移演練。Step 3 建立 Revision、工作與稽核服務。Step 4 提供網頁和腳本共用的匯入流程。Step 5 在網頁接上分工具工作表、註記及單條 Rule 的修改紀錄。Step 6 提供逐欄即時儲存、組字處理與競寫保護。**尚無登入與權限控管，只供受控開發測試。請使用合成或去識別化文件。** 原檔會完整保存，檔內路徑也會保留。反向代理若記錄查詢字串，會記下檔名、Project 名稱或搜尋字。

## 啟動與操作

1. 準備 Python 3.9、建置用 Node.js 和 npm，確認 MariaDB 已啟動。首次從根目錄執行下列指令。舊設定請先補齊 [eda_tools](DEPLOYMENT.md#eda-工具清單)。首次安裝請複製 [config.example.yml](../config.example.yml) 到 `config.yml`、執行 `chmod 600 config.yml` 並填入連線資料。密碼與 token 留在外部設定檔。
2. 工作區的主機、帳號、連線池和庫名都由設定檔提供。範例為 `127.0.0.1:3306` 上的 `drm_revision_workspace`。請將 `database.name` 指向既有的 Revision 資料庫或全新空庫。建庫需要 CREATE DATABASE。DBA 已提供空庫時可直接執行 `make migrate`。
3. 日常啟動只需最後一行。試跑其他庫時可用 `TARGET_DB` 或 CLI 的 `--target-db` 暫時覆寫庫名。升級前先備份，執行 `migrate` 後以 `check-db` 驗證結構。

```sh
make backend
make init-db CONFIG=config.yml
make check-db CONFIG=config.yml
make run CONFIG=config.yml
```

啟動時自動建置前端，再由 FastAPI 同源提供靜態檔及 API。開啟終端或 `drm.log` 的 `Serving on` 網址。省略最外層 `port` 即自動分配。若 `base_path` 為 `/drm-revision`，請保留網址末尾的 `/drm-revision/`。前綴下的 `api/health` 會回傳 `"workspace":"revisions"`。啟用 `traefik-api.enable` 時會嘗試註冊路由。若出現 409，先確認舊服務是否仍占用該路由，詳見[部署設定](DEPLOYMENT.md#自動註冊路由)。

開發時也可分開執行前後端。保持 `base_path` 空白，後端執行 `.venv/bin/python backend/run.py serve --config config.yml`。前端先在根目錄執行一次 `make frontend`，切到 `frontend` 後以 `env DRM_API_ORIGIN=http://127.0.0.1:18087 npm run dev` 啟動，把來源換成實際埠號。含前綴的驗收使用同源建置版。

### Node 與工具設定

新工作區會先提示建立 Node，請點「設定 Node 與工具」或右上角「設定」。EDA 工具清單來自[私人設定檔](DEPLOYMENT.md#eda-工具清單)。初次試用以下合成案例時，請先新增 `Alpha` 並勾選兩個範例工具。圖中的其他 Node 僅用於測試設定及排序。

![Node 工具開關、第二位負責人與順序](images/node-settings.png)

1. 在 Node 與工具交叉的格子切換開關。每列至少啟用一種工具。勾選「2nd owner」後，可為這個工具的個別 Rule 指派第二位負責人。
2. 按左側上下箭頭調整順序。按「新增 Node」在表格末端輸入新名稱並選擇工具。新列的叉號可取消該筆新增。
3. 淺藍列代表尚未儲存。按「儲存變更」一次提交所有修改，按「取消」放棄草稿。儲存排序後側欄會依設定順序顯示。
4. 停用工具後，該 Node 底下所有 Revision 的工作表都會隱藏該工具的欄位、到期日與篩選選項。其他已開啟的分頁需重新整理。重新啟用同一工具會恢復原有工作與期限。新增工具和調整 2nd owner 設定只套用到之後的匯入。

若另一分頁先修改同一個 Node，整批變更都不會寫入。畫面會保留草稿並指出發生衝突的 Node。按「重新載入」並確認後會捨棄草稿並載入最新設定。[手機版](images/node-settings-mobile.png) 按 Node 列出各工具，可在視窗內捲動。

### 在 Alpha 匯入兩次改版

**一次成功匯入即建立一筆 Revision。** 從[同一個匯入視窗](images/import-report.png)選取 CPreport 或 JSON 異動檔。Project 欄位可選取該 Node 的既有專案，也能直接輸入新名稱。切換 Node 會清空原先的 Project 與到期日。按一次「匯入」後即開始上傳，畫面顯示進度及解析寫入狀態。若另一人先建立了同名 Project，畫面會保留檔案及期限，可開啟既有專案或再次按「匯入」將檔案加入該專案。

| 操作 | 預期結果 |
| --- | --- |
| 點「匯入 CPreport / JSON」，選 Alpha，輸入 Project A，填寫 Tool One、Tool Two 到期日，拖入 [DRM.Diff.CPreport](../samples/DRM.Diff.CPreport) 後按「匯入」 | 自動開啟 revision-a.zip → revision-b.zip，顯示節錄提示。New、Modified、Remove 各 2 筆，每筆有兩份工具工作。 |
| 點 M3.L.0.T | 可檢視 5.9 改成 0.04，切換 Inline／Split、放大或收合長文相同部分。 |
| 再從側欄按「匯入 CPreport / JSON」，確認已帶入 Alpha 和 Project A，填寫期限後匯入相同檔案 | 自動開啟原版本並提示重複，保留原本的期限、工作及原檔。 |
| 同一 Project 改用 [DRM.Next.CPreport](../samples/DRM.Next.CPreport)，按「匯入」 | revision-b.zip → revision-c.zip 有 3 筆。M3.L.0.T 改為 0.08。原版本仍可開啟。 |
| 透過側欄或 Revision 下拉選單回到舊版，再重新整理 | 側欄只顯示版本名稱，上方選單保留編號。網址保留 Project 與版本。可依異動類型和名稱篩選，每頁 50 筆。點上方檔名可預覽該次原檔。 |

![Alpha 第二次改版和兩個工具的查閱畫面](images/revision-workspace.png)

### 預覽與下載原檔

點工作區右上角的檔名，或窄螢幕上的預覽圖示，即可在對話框檢視該版上傳的 CPreport 或 JSON 原文。可切換「自動換行」，也可用 Esc、右上角的關閉按鈕或點選灰色背景返回工作表。按「下載原檔」會下載整份原始檔案。

在原文區上下捲動或拖曳捲軸即可閱讀整份報表。點入原文區後可用 Home、End 直接到開頭或結尾。右下角會顯示目前行號與總行數，在「行號」輸入數字按 Enter 或點旁邊的箭頭，即可跳到該行並以底色標示。

預覽每次最多讀取 64 KiB 原文，接近邊界會預讀相鄰內容。畫面只排版可見範圍與前後的緩衝區，瀏覽器的 Ctrl+F 和文字選取範圍限於已排版的原文。需要搜尋整份檔案時可下載原檔。超長單行會拆成多個顯示列並沿用同一行號，關閉「自動換行」後可以水平捲動各列。原始換行與 UTF-8 文字會完整保留。

新匯入的檔案會同時建立行號索引。[升級](DEPLOYMENT.md#既有資料庫升級)後首次預覽舊檔會自動補建索引，無須重傳。關閉視窗會取消瀏覽器未完成的讀取。若載入失敗可按「重試」，舊版附件無法以 UTF-8 顯示時仍可下載。

![合成報表預覽與下載原檔按鈕](images/report-preview.png)

### JSON v1

從「匯入 CPreport / JSON」選取 [DRM.Reports.json](../samples/DRM.Reports.json)，按「匯入」。這份範例只需上傳 JSON 一個檔案。匯入後可在 Revision 工作區展開「CPreport 路徑」查閱原始路徑。後端不會檢查這些檔案是否存在，也不會開啟、複製或下載它們。點右上角檔名可預覽收到的 JSON 原檔。

| 欄位 | 行為 |
| --- | --- |
| `schema_version` | 整數 1。JSON 使用 UTF-8，允許 BOM。 |
| `report` | 主報表路徑，原樣保存。若檔名符合 `舊版_vs_新版.CPreport` 或帶數字尾碼的格式（例如 `.CPreport_2`），畫面以舊版 → 新版顯示。其餘檔名直接顯示檔名。 |
| `reports` | 附加路徑的對照表，範例有 `der`、`mtsk`、`implicit_rule`、`implicit_der`。只有主報表時可省略。 |
| `rules` | 依清單順序讀取 `name`、`rule_type` 和 `description`。完整保留名稱、前綴、換行與同名項目。錯誤中的 `rules[0]` 表示第一筆。 |

| rule_type | 使用的 description | 範例結果 |
| --- | --- | --- |
| Modified | old 與 new 均為文字，支援 Inline 和 Split | M1.S.1、[MTSK]M4.S.1 |
| New | new 為文字，old 為 null | M2.S.1 |
| Remove | old 為文字，new 為 null | M3.W.1 |
| SAME | 只保留在上傳的原始 JSON 內，不建立異動與工作，不列入篩選及計數 | M5.W.1 不顯示 |

一份 JSON 對應一筆 Revision。即使全部是 SAME，仍保留 Revision 和原檔，清單為空。報表路徑寫入 `revisions.source_manifest.metadata`，Revision 詳情 API 提供 `report` 和 `reports`。異動原始位置記在 `location.rule_index`。以名稱前綴辨識 [MTSK]、[DER] 和 Implicit，Type 欄由 `rule_type` 決定。系統不依路徑推斷個別 Rule 的來源。

![JSON 匯入後的五條路徑及四筆異動](images/json-report.png)

### Rule Name 與 Type

點選 Rule Name 後，標題旁的標籤與表格 Type 欄相同。原文保留換行，來源有行號時顯示在右側。長文可放大視窗閱讀。點灰色背景、右上角關閉按鈕或按 Esc 都能回到同一份清單。從視窗內反白文字、拖至視窗外放開時，詳情會保持開啟。

| Type | 詳情呈現 | API 代碼 |
| --- | --- | --- |
| [New](images/rule-new.png) | 綠色標籤和 `+`，顯示 DRM2 新增的原文 | `new` |
| Modified | 琥珀色標籤，使用 Inline 或 Split 核對兩版原文 | `modified` |
| [Remove](images/rule-remove.png) | 紅色標籤和 `−`，顯示 DRM1 移除前的原文 | `removed` |

### 分工具編輯

開啟[第二次改版](../samples/DRM.Next.CPreport)，選擇一條 Modified 的 Rule。工作表依工具 ID 比對 Revision 快照與 Node 目前啟用的工具，僅顯示兩邊都有的欄位。若沒有符合的工具，仍可檢視 Rule、註記及修改紀錄。歷史紀錄中的工具名稱依匯入時的快照顯示。

**工作表預設唯讀。** 有多個 EDA 工具時，按表格上方的工具名稱切換，一次只顯示一種工具的工作。只有一種工具時會直接顯示。確認目前的 Revision 和工具後，按搜尋框旁的「編輯」，即可修改 Owner、Status、QA、Review、2nd Owner 需求和共用的 Note。已封存版本不提供「編輯」按鈕。

直接在表格內修改的欄位會即時儲存，Note 則在關閉編輯視窗時儲存。「結束編輯」只會讓工作表回到唯讀，已寫入的變更會保留。切換 Project、Revision、EDA 工具或重新整理頁面會回到唯讀。同一工具內搜尋、篩選及翻頁會保留目前模式。此按鈕用於避免網頁誤操作，API 的寫入規則維持不變。

Owner 目前由使用者手動輸入。後續整合 Gitea 登入後，預計自動帶入登入者的 Gitea 帳號名稱。

![分工具編輯與狀態篩選](images/work-editing.png)

| 操作 | 驗證方式 |
| --- | --- |
| 唯讀檢視 | 開啟工作表後，確認無法輸入 Owner、改判或勾選 QA 與 Review。可開啟 Rule 差異、Note 全文與修改紀錄。 |
| 個別判定 | 在 Tool One 按「編輯」並輸入 1st Owner，游標留在欄內即可看到儲存結果。將 Status 改成 Coding。選「需要 2nd Owner」後，將 2nd 改為 Wording 並勾選它的 QA。兩個狀態可不同，Tool Two 不受影響。 |
| 2nd Owner | 「待確認」與「不需要」分開記錄。可把「不需要」改為「需要」，建立後保留位置及既有紀錄。未開放 2nd 的工具隱藏該列。 |
| Review | 兩位 Owner 各有 QA，每個工具只有一個 Review。QA 與 Review 目前可各自勾選，改判不自動清除。正式限制、完成率及 Reviewer 指派尚待使用者確認。 |
| 篩選 | 狀態選單比對所選工具的任一 Owner，與名稱及 Type 篩選同時生效。Type 數字仍顯示整版各類異動筆數。 |
| Note | 桌面工作表右側的 Note 與紀錄欄固定為 300 px。表格只預覽前 20 字，超過時加上「…」。點選預覽可讀取最新全文。進入編輯模式後，點選預覽或「新增 Note」即可編輯或清空。舊版及 Legacy 的 Note 可直接讀取。[升級至 rev_0004](DEPLOYMENT.md#既有資料庫升級) 會移除 Comment，保留 Note 及版號。 |
| 修改紀錄 | 點時鐘圖示。系統依異動 ID 查詢，每頁 20 筆，最新在前，顯示工具、位置、欄位、前後值、時間、來源與版本。同版同名 Rule 各自查詢。時間依瀏覽器本機時區顯示。 |
| 未完成的變更 | 工作表下方顯示組字中、關閉時儲存、儲存中、儲存失敗或編輯衝突。處理完畢前無法結束編輯、切換 Project、Revision、EDA 工具、分頁或篩選條件。重新整理或離頁會請瀏覽器提示確認。 |
| 競寫與失敗 | 開兩個分頁修改同一個 Owner。較晚提交的一方可核對資料庫值和自己的輸入，再採用資料庫版本或以最新欄位版號重送。若再有更新，仍會檢查版號。連線失敗時保留草稿，可重試或捨棄。 |

### 即時儲存

- **Note**　輸入、貼上、清空、暫停打字或移開焦點都只更新草稿。按「返回工作表」、右上角的「×」、Esc 或點擊視窗外側，才會送出保留空白與換行的完整內容。若內容有變，儲存成功後會更新預覽並留下單筆前後值紀錄。只查看或改回原文時不送出。儲存失敗或發生版本衝突時，視窗會保留草稿，重試只送出最新內容。
- **Owner**　有效變更立即進入[欄位佇列](../frontend/src/revisions/work/fieldQueue.ts)。輸入法組字期間只改畫面，確認後送出一次，取消組字且內容未改變時不寫入。比照 API 去除首尾空白，保留姓名內部空格。
- **寫入順序**　在 Owner 內連打 `A`、`AB`、`ABC` 會依序寫入三次，分別留下稽核。每次取用上一次回應的版號，回應不會把輸入框改回舊值。Status、QA、Review 也各有佇列，彼此可並行。建立 2nd 時暫停該選項，其他欄位的工作完成後才重讀位置。
- **斷線或寫入失敗**　請保留分頁，恢復後按「重試」以原版號從失敗處繼續。若先前請求已提交但回應遺失，重試會進入衝突處理。按「捨棄變更」會放棄尚未確認的本機草稿，無法撤銷伺服器已完成的交易。
- **編輯衝突**　只暫停該欄，可繼續修改草稿。「採用資料庫版本」載入伺服器回報的值及版號。「重新送出我的值」只送出眼前比對的最新草稿，捨棄先前排隊的中間值。若又有人先寫入，系統再次顯示雙方內容，等待選擇。
- **離開前**　等到所有欄位都收到成功回應或明確解決未完成變更，才會顯示「已儲存」。草稿只放在分頁記憶體。強制關閉、瀏覽器異常或略過離頁提示可能遺失草稿。其他分頁不會主動同步，重新整理可讀取新值。已封存的版本只供查閱。

### 腳本

[import_revision.py](../scripts/import_revision.py) 僅使用 Python 標準函式庫。把範例網址換成服務實際網址，包含部署前綴。以獨立 Project 練習。**執行就會寫入**，請移除舊流程中僅用來試跑的呼叫。腳本會先查詢 Node 和工具，再串流上傳檔案一次，回傳 project_id、revision_id 和 duplicate。節錄提醒可在工作區或 Revision 詳情查看。

```sh
python3.9 scripts/import_revision.py samples/DRM.Diff.CPreport --base http://127.0.0.1:18087/ --node Alpha --new "Script Test" --due "Tool One=2026-12-25" --due "Tool Two=2026-12-28"
```

將下一行的 `1` 替換為上一個回應的 `project_id`。使用 `--project-id` 追加到既有 Project。重送相同檔案時，服務回傳既有 Revision，duplicate 為 true。

```sh
python3.9 scripts/import_revision.py samples/DRM.Next.CPreport --base http://127.0.0.1:18087/ --node Alpha --project-id 1 --due "Tool One=2027-01-04" --due "Tool Two=2027-01-06"
```

## 解析與提交規則

- [Parser](../backend/app/reports/parsers/changeset.py) 依已提供的去識別化範例讀 UTF-8，可有 BOM。要求 DRM1、DRM2 路徑與 MD5 欄位、依序出現的 [1-1]、[1-2]。MD5 只作來源資訊，服務不會讀取報告內的 ZIP 路徑。版本標籤先採 ZIP 檔名。
- [1-1] 的 RM 編號可跳號。[1-2] 支援 [New] 及 [Modified]，後者必須有同名的 Old、New。比較直接使用原文，忽略 Auto Compared。每側目前一行，名稱與描述優先用 Tab 或至少兩個空格分隔，缺少明確分隔符時採第一處空白。含空白名稱請保留欄位間隔。同名項目各有獨立 ID。不支援的檔案報錯，可定位時回傳行號。
- [2-1]、[2-2] 可省略。與可辨識的 [2-2] 統計不符時標為 `incomplete`，保留實際列出的異動。沒有項目且無計數矛盾的版本標為 `empty`，保留原檔和期限，沒有工作列。無摘要時無法判定是否節錄。Implicit 暫不自動判為 Coding。
- [JSON Parser](../backend/app/reports/parsers/json_report.py) 採用[JSON v1](#json-v1) 規格。為相容先前測試檔，僅在沒有 `schema_version` 且明確標示 `format` 為 `drm-change-set` 時使用[草案讀取器](../backend/app/reports/parsers/exchange.py)。新版驗證失敗會直接報錯。
- CPreport 逐行解析，JSON v1 逐筆讀取 rules。工作區與腳本都在 target 帶入 node_version。若上傳期間 Node 設定已改變，系統會回傳 409，請核對新設定。格式錯誤或缺少期限都不會留下半份資料。
- 同一 Node 的 Project 名稱去除前後空白後唯一。相同 Project 以原檔完整位元組的 SHA-256 判斷重複。不以檔名、Rule Name 或版次文字去重。只改換行也會視為不同檔案。相同檔名不同內容可成為兩版。匯入成功時，新版會設為目前版本，包含空版和節錄。是否依業務版本或 baseline 略過重複異動仍待確認。
- [匯入服務](../backend/app/revisions/importing.py) 在同一交易內寫入 Revision、檔案、工具快照、異動、工作、預設版及稽核。若 Project 尚不存在，也在該交易建立。失敗整批回滾。原檔以 LONGBLOB 儲存，避免檔案和交易結果不一致，讀取清單時不載入附件。預設不設大小上限，原檔以 512 KiB 分塊儲存及下載。詳見[部署說明](DEPLOYMENT.md#大檔匯入)。

## 服務介面與資料位置

[API 路由](../backend/app/api/revisions.py) 共同前綴為部署路徑下的 `/api/v1`。ID 在回應中以字串傳送。錯誤提供 `error.code`、`error.message` 及可用的額外欄位。無效輸入 422、超出管理員選設的容量 413、無法暫存 507、查無資料 404、版本或重複衝突 409。發生 5xx 時先查詢版本清單以確認先前請求是否已完成。

| 方法與相對路徑 | 用途 |
| --- | --- |
| GET `/nodes` | Node、工具 ID、配置、Project 與上傳限制 |
| PATCH `/nodes` | `changes` 陣列只傳有變動的列。每列包含 code、order、tools，既有 Node 加上 id 與 version。設定與稽核在同一交易提交，任一列失敗則整批回滾。 |
| POST `/nodes`、PUT `/nodes/{id}` | 名稱 code、順序 order、tools 對應工具 ID 與允許 2nd 的布林值。修改另帶 version，代碼固定 |
| POST `/imports` | 以 application/octet-stream 傳一次原檔。查詢參數為 filename 和 target 的 JSON 字串。回傳 project_id、revision_id、duplicate |
| GET `/projects/{id}/revisions` | 目前版本與完整版本清單 |
| GET `/revisions/{rid}`、GET `/revisions/{rid}/files/{fid}` | 版本摘要、工具快照、期限、警告與原檔下載 |
| GET `/revisions/{rid}/files/{fid}/preview` | `row` 依顯示列讀取，`line` 依原始行號讀取，皆從 1 開始。回傳 `rows`、`first_row`、`first_line`、`total_rows`、`total_lines`。每批最多 2,048 列或 64 KiB。舊版 `offset` 以位元組定位，預設 0，仍回傳 `text`、`next_offset`。三種參數擇一使用。 |
| GET `/revisions/{rid}/changes` | offset、limit（1～200）、q、change_type、tool_id、status 依需求篩選。可重複指定 `tool_id`，任一指定工具符合狀態就計入，分頁前先過濾。回傳的 work 保留完整歷史關聯。每列的 `note_preview` 僅含整條 Rule 共用的 Note，無內容時為空字串，超過 200 字時在前 200 字後加上「…」。`has_annotation` 表示該 Rule 或其欄位有非空的 Note。 |
| GET `/revisions/{rid}/changes/{cid}` | Old、New、來源位置、註記和各工具工作 |
| PATCH `/revisions/{rid}/work/{wid}` | 欄位、版本與新值，依下方規則指定位置 |
| PATCH `/revisions/{rid}/changes/{cid}/note` | body 與 version。初次版號 0，清空用空字串。先核對版號，內容相同時不增加版號或修改紀錄。尚無 Note 時送出空字串會保留版號 0。 |
| GET `/revisions/{rid}/history` | 依事件 ID 倒序，可帶 before、limit。指定 change_id 只取該版的單條異動，跨版或不存在回傳 404 |

target 範例如下。Node、node_version 與工具 ID 請依實際查詢結果填寫。新建時用 project_name，追加時替換成 project_id。每個已啟用工具都需指定日期。

```json
{"node_id":"1","node_version":1,"project_name":"Project A","deadlines":{"1":"2026-12-25","2":"2026-12-28"}}
```

工作欄位的寫入範例如下。從 changes 的 work 取得該工具的 ID，從 owners 讀取對應欄位的版號。

```json
{"field":"status","position":1,"value":1,"version":1}
```

- `owner`、`status`、`qa` 指定 position 1 或 2，分別核對 assignment_version、status_version、qa_version。狀態 0～4 分別是未處理、Coding、Wording、Reject、Reject-Completed。
- `second` 使用 structure_version。允許 2nd 時可將 unknown 設為 none 或 required。若已從舊系統遷入第二位 Owner 的工作，選 required 會沿用原有位置與紀錄，選 none 會回 409 `second_in_use`。`review` 使用 review_version，每項異動每個工具一份。QA、Review 傳布林值。
- 版本不同回 409 與目前值。更新與稽核在同一交易。未封存的 Legacy 版本適用相同的編輯規則。已封存版本的寫入請求回 409 `read_only`。尚無已驗證的執行人，actor 留空。工作欄位與註記由網頁送出時帶 `X-DRM-Client: web`，僅用於標示稽核來源，未帶時記為 api。正式 QA、Review 限制和完成率待確認。

| 目錄 | 分工 |
| --- | --- |
| [database](../backend/app/database/) 與 [migrations](../backend/migrations/) | 27 張應用表、分塊儲存、預覽索引、rev_0004 的 Note 結構、revision_schema_version 結構檢查與建庫鎖 |
| [runtime](../backend/app/runtime/) | CLI、動態埠、Traefik 註冊與服務啟動 |
| [legacy](../backend/app/legacy/) | 靜態來源、欄位轉換、逐版交易、對帳、命令列 |
| [revisions](../backend/app/revisions/) | 設定、匯入、清單與明細、工作編輯及稽核 |
| [前端工作區](../frontend/src/revisions/) | 選版、設定、對話框、清單、HTTP 資料讀取 |
| [工作欄位](../frontend/src/revisions/work/) | 逐欄編輯、版本核對、錯誤提示、註記與歷史查閱 |
| [後端測試](../backend/tests/integration/) 與 [Chrome 測試](../frontend/tests/) | 合成資料、失敗注入、API、網頁操作 |

核心關係為 nodes → projects → revisions → rule_changes → change_sides。project_heads 指向同一 Project 的預設版。revision_tools 記錄工具快照。每個 rule_change 與每個適用工具對應一筆 tool_work，其中有一份 Review 及一到兩筆 owner_work。annotations 保存註記，audit_events 保存異動。完整欄位見[資料字典](DATABASE_SCHEMA.md)。

## Legacy 試跑

試跑使用另一個全新候選庫。請勿沿用已啟動工作區的資料庫。下例的 `SOURCE` 是專門建立的合成資料，建立指令會拒絕覆寫檔案。

```sh
make legacy-sample SOURCE=storage/legacy-example.sqlite EXTRA_RULES=14677
make legacy-check SOURCE=storage/legacy-example.sqlite
make init-db TARGET_DB=drm_rehearsal
make legacy-import TARGET_DB=drm_rehearsal SOURCE=storage/legacy-example.sqlite
make legacy-verify TARGET_DB=drm_rehearsal SOURCE=storage/legacy-example.sqlite
```

若已確認舊資料時區或另有原檔，從第一次起即改用下列命令並維持參數一致。要變更來源、規則、時區、附件或別名請另建新候選庫。附檔參數皆可省略。時間未帶時區且未指定 `--source-zone` 時，保留原值並標記待確認。

```sh
.venv/bin/python backend/run.py legacy-import --config config.yml --target-db drm_rehearsal --source storage/legacy-example.sqlite --source-zone Asia/Taipei --reports-dir storage/reports --report-dir storage/migration-reports
```

- 只處理離線 SQLite 複本，核對四表、欄名、型別、主鍵、完整性與來源摘要，拒絕未合併的日誌。`legacy-check` 會列出與交接版的觸發器及其他結構差異，合成資料預期會顯示 `review`。試跑涵蓋全部來源列。正式選取範圍仍待確認。應用資料庫使用 MariaDB。
- 以來源 ID 對照，每筆都在 legacy_rows 保存原值、目標鍵或隔離原因。歷史工作只移到 `legacy_tool_code` 指定的工具，保留勾選和 2nd 證據。人名僅在預先核准的 legacy 別名唯一命中時建立關聯。歧義、AUTO 以及只填 Reviewer 未勾選等情形保留證據。檔名重複、附件缺漏或無法唯一對應時列警告。
- 系統逐版提交。可捕獲的錯誤使整版回滾，留下可核對的失敗紀錄後可用相同參數續跑。已通過的輸入重跑只做核對。來源、計畫、已提交的目標內容不同，或程序硬中斷未留下有效檢查點時停止，保留現場並換新候選庫。
- 離線檢查預設寫入相對路徑 `storage/migration-reports/`，匯入與唯讀對帳則寫入設定的 `storage_dir/migration-reports/`。JSON 檔案權限 600，包含逐表總數、狀態與勾選分布、逐版差額、隔離 ID、姓名種類數、附件核對數和重跑結果。詳見[交接第 8 項](MIGRATION.md#交接第-8-項)。核對完成可用 `make run TARGET_DB=drm_rehearsal` 查閱與編輯。多版、空版或不完整的單版可從版本清單手動選擇。若還要重跑對帳，請保留未修改的候選庫，另用複本測試編輯。

## 建置與部署

使用與目標相容的 Linux x86_64 建置主機、Python 3.9.10 和鎖定依賴。安裝及離線快取見[部署說明](DEPLOYMENT.md)。下列單檔含 React 靜態檔與工作區遷移。執行時不需 Node.js、npm、外部 CDN 或 Docker。

```sh
make executable
backend/dist/DRM_Revision init-db --config /path/config.yml
backend/dist/DRM_Revision check-db --config /path/config.yml
backend/dist/DRM_Revision serve --config /path/config.yml
```

目錄發行包需先備妥 `.venv` 及 `frontend/node_modules`。執行 `bash scripts/build.sh --offline` 產生 `dist/DRM_Revision-linux-x86_64.tar.gz`。解壓後在發行目錄內執行下列指令。首次建庫可用同目錄的 `./DRM_Revision init-db` 搭配上方參數。啟動腳本只需設定檔，庫名由 database.name 指定。選用的獨立匯入腳本需要執行端有 Python。

```tcsh
./start.tcsh /path/config.yml
```

## 驗證紀錄

2026-12-29 使用合成 SQLite 複本遷移至 MariaDB 11.8.9。用 Chromium 開啟舊版狀態為 Done 和 Activate 的工作表，修改 1st／2nd Owner、Status、QA、Review、Comment 與 Note，再重新整理並核對修改紀錄。SQLite 複本與 `legacy_rows.raw_record` 未變更。另以已封存的 Legacy 版本確認工作欄位與註記維持唯讀。

本機使用 Python 3.12.16，104 項後端測試通過，略過須另備 Traefik-API 專案的整合測試。36 項 Playwright 測試均通過。公司指定版本仍待實機驗收。

2026-12-28 Step 6 已完成[即時儲存與並行寫入驗證](TESTING.md#即時儲存與並行寫入)。

- 本機 Python 3.9.25、MariaDB 13.1.2 隨機暫存庫和隔離的 Traefik-API 共通過 91 項後端測試。兩次改版的原檔、判定、註記及稽核彼此隔離。第二版有 3 筆異動、6 份工具工作、8 個 Owner 位置與 6 份 Review。
- 首次模擬 100 人共同編輯，在不同 Rule 第一次寫入註記時出現 10 次死鎖。調整[鎖定順序與讀取方式](../backend/app/revisions/editing.py)後，連續三次各送 300 個請求，每次都是 243 次成功、57 次預期的同欄衝突、零伺服器錯誤。逐筆核對成功寫入與稽核，也核對每輪衝突內容與最後讀回值。三次 p95 分別為 771、809、758 毫秒。
- 使用 MariaDB 暫存庫的 Playwright 測試 35 項全數通過，含 3 項純前端單元測試。Chrome 驗證連打與清空、中文與日文組字、斷線後續寫、回應遺失、兩分頁連續競寫、離頁警告、四種工具與 Owner 配置，以及 3,000 條 Rule 的翻頁、Owner 指派、Review、重整、搜尋與修改紀錄。測後確認無新增的殘留暫存庫。
- 預設 `make test` 使用 SQLite 暫存替身。後端 87 項通過，略過需要 MariaDB 或 Traefik-API 的 4 項。前端 35 項通過。大檔測試改由 Chrome 分別暫停上傳請求與伺服器回應，直接核對兩個階段的提示及防重送，避免快速回應使測試漏看中間狀態。
- `make lint`、Vite 建置及 `make executable` 通過。使用打包後的執行檔重跑 7 項啟動測試也通過。開發服務重啟後，直連與 Traefik 子路徑的 HTML、JS、CSS 均與建置檔相同，健康檢查與 Node API 回傳 200。
- 本次使用合成資料。百人模擬只涵蓋本機單欄 API，組字測試使用 Chrome DevTools Protocol。公司內仍須在 RHEL 8.10、Python 3.9.10、MariaDB 10.2.34、Windows Chrome 與實際輸入法驗證，並量測正式代理與持續負載。

2026-12-28 Step 5 使用合成案例完成以下驗證。

- 本機 MariaDB 13.1.2 暫存庫與隔離的 Traefik-API 測試服務分兩批執行後端測試，26 項與 62 項全數通過，合計 88 項。含同欄競寫、稽核失敗回滾、同名 Rule 的紀錄隔離、跨版查詢拒絕與當時的 Legacy 唯讀保護（2026-12-29 已改為僅封存版唯讀）。
- Playwright 在隔離的 SQLite 測試替身執行 25 項 Chrome 測試，全數通過。驗證兩位 Owner 判定不同、跨工具隔離、狀態篩選、註記清空、雙分頁衝突、失敗重試、延遲提交時保護切版與重新整理後讀回。
- `make lint` 和 `make executable` 通過。以本機 Python 3.9.25 打包後，另用單檔執行檔重跑 7 項啟動測試，包含動態埠、子路徑、路由衝突和隔離的 Traefik-API，全部通過。
- 以上測試未使用正式公司資料。RHEL 8.10、Python 3.9.10、MariaDB 10.2.34、公司 Windows Chrome 與百人負載尚待實機驗收。

2026-12-24 改為外部 EDA 工具清單後，83 項後端測試及 19 項 Chrome 測試通過。驗證無預建 Node、設定畫面讀取三種虛構工具、工具改名與停用再啟用、既有 Revision 快照及 Legacy 對照，已重新產生合成資料截圖。

2026-12-24 單次匯入與 Rule 詳情更新後，後端共 74 項通過，Chrome 共 18 項通過。已用本機 Python 3.9.25、MariaDB 13.1.2 的隔離庫和 PyInstaller 單檔服務驗證。瀏覽器測試採隔離的 SQLite 測試庫。

- CPreport 實測 14,677 筆異動的分頁。JSON v1 實測超過 16 MiB 的原檔，超過本機 MariaDB 的單一封包設定，命令列匯入後下載的每個位元組均一致。亦驗證舊檔升級、附件對帳、交易失敗回滾。
- Chrome 實測超過 5 MiB 的 JSON，只送出一次匯入請求，顯示上傳與解析狀態。New、Modified、Remove 詳情和放大視窗可點灰色背景關閉。反白拖曳到視窗外不會誤關。匯入及設定的草稿會保留。
- 本機 Traefik 子路徑已核對服務狀態、側欄名稱、靜態檔及無上限設定。17 MiB 的無效格式測試檔通過代理後，後端按預期回傳 422。單檔與離線目錄版各用隔離資料庫驗證大型 JSON 匯入與下載。以上使用合成檔，完整內部報告、公司代理設定及指定正式環境仍待實機驗證。

2026-12-24 更新 JSON v1 後，69 項後端測試和 16 項 Chrome 測試全部通過。MariaDB 暫存庫驗證範例只保存一個上傳檔、建立一筆 Revision 和 4 筆異動，Alpha 的兩種工具共產生 8 筆工作。Chrome 使用隔離測試庫，重整後確認路徑、Type、搜尋與舊新版原文。另以 32,606 筆 SAME 加 4 筆異動的合成 JSON 單獨測試 Parser，輸出 4 筆異動。

2026-12-23 更新 Node 設定後，48 項後端測試和 15 項 Chrome 測試全部通過。MariaDB 暫存庫驗證多列儲存、稽核與整批回滾。瀏覽器使用隔離測試資料，驗證新增、排序、儲存後重整、日期欄位、兩分頁衝突、取消及窄螢幕操作。

2026-12-23 統一匯入流程後，45 項後端測試與 11 項 Chrome 測試全部通過。後端使用隔離的 MariaDB 暫存庫，瀏覽器使用 SQLite 測試替身。新增驗證 JSON 與 CPreport 匯入同一專案、跨 Node 清空目標、重送開啟既有版本，以及另一分頁先建立專案時重新預覽。

2026-12-22 本機使用 Python 3.9.25、MariaDB 13.1.2、Node.js 24.12.0、Chrome。測試使用合成資料與暫存庫，未匯入公司資料。

| 實測 | 結果 |
| --- | --- |
| 全套 pytest | 45 項通過，無略過。含 CLI、Parser、MariaDB 暫存庫、交易與競寫、故障回滾、隔離 Traefik-API 行為測試。未修改既有路由。 |
| Playwright | 9 項通過，使用隔離 SQLite 測試替身。驗證 Type 標籤與原文底色、側欄、Unicode、長文比較、兩次匯入、重複提示、預覽、重新整理、切換舊版、搜尋、Diff、Note 顯示、單工具與壞檔。 |
| 實際 MariaDB 及腳本 | 單版 14,677 筆的 API 測試、兩請求相同提交、同欄競寫 200／409。另以打包版及腳本實測中文檔名、節錄確認、相同檔名不同內容和重送，成功保存 6 筆與 3 筆兩版。 |
| Legacy 試跑 | MariaDB 的 4 個 Node、4 個 Project、7 個 Revision、14,686 筆 Rule 中，14,685 筆成功對應，1 筆刻意缺父層被隔離。共 14,701 筆來源對照，重跑新增 0。見[首次對帳與重跑摘要](schema/synthetic-reconciliation.json)。 |
| Legacy 大量合成測試 | 以 SQLite 目標替身跑 618,373 筆 Rule，處理約 62.7 秒，對應 618,372 筆、刻意隔離 1 筆。僅比對 Rule 量級，無法推估正式 MariaDB 效能。 |
| 建置與靜態檢查 | Ruff、ESLint、TypeScript、Vite、PyInstaller 單檔及離線目錄打包通過。已用獨立 MariaDB 執行 init-db、migrate、check-db，透過 make run 匯入兩版後，單檔及 tcsh 在同一個庫讀回 6 筆與 3 筆。驗證動態埠、子路徑、靜態資源、健康檢查及舊端點 404。 |

由根目錄重跑[驗收測試](TESTING.md)。預設的 `make test` 使用測試替身並略過需實際 MariaDB 與外部 Traefik-API 專案的案例。最後一行會依設定連線，逐案建立隨機命名的 MariaDB 測試庫，結束時只移除各案建立的庫，需測試伺服器上的建庫與刪庫權限。

```sh
make lint
make test
env REVISION_DB_TEST_CONFIG=config.yml DRM_TEST_ROUTE_API=../Traefik-API make test-backend
```

尚待驗收的項目包括 RHEL 8.10、Python 3.9.10、MariaDB 10.2.34 實機、完整 Legacy 複本與觸發器核對、正式 drm_diff 檔案、正式主機百人持續負載、備份還原、離線安裝與公司反向代理。MariaDB 10.2.34 已停止官方維護，正式部署前需由公司 DBA 確認安全修補狀態。後續工作頁與授權範圍見[計畫](PLAN.md#8-待決事項與近期工作)。
