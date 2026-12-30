# DRM_Revision 建置與部署

目標為 RHEL 8.10 x86_64、Python 3.9.10、MariaDB 10.2.34。以下流程不需要 Docker。現有版本沒有身分驗證，部署演練限受控測試環境。

所有啟動方式使用同一個[改版工作區](REVISION_WORKSPACE.md)。以 `database.name` 指定服務使用的資料庫，已建立的 Revision 工作區可直接沿用。

## 外部設定

複製根目錄的 `config.example.yml` 到程式目錄以外的受保護路徑並設為 600，使用 `--config` 明確指定。預設讀取工作目錄的 `config.yml`。所有相對資料目錄以設定檔所在目錄為基準，修改後重啟。

| 設定 | 用途 |
| --- | --- |
| host、port | 範例為 127.0.0.1 和 18087。省略最外層 port 或設為 null 時自動選埠，明確指定時須為 1 至 65535 的整數，埠已占用則停止啟動 |
| base_path | 根路徑用空字串，子路徑例如 `/drm-revision`，每段可用英數、底線、減號，結尾不加斜線 |
| eda_tools | 必填的 EDA 工具清單，至少一筆。工具代碼固定，名稱可調整 |
| legacy_tool_code | 執行舊庫遷移時必填，需對應 eda_tools 的代碼。一般工作區可省略此欄 |
| legacy_node_aliases | 遷移專用的別名對照，從來源別名對應到正式名稱，預設為空。不得使用循環或多層別名 |
| database.host、port、name | MariaDB 主機、埠、資料庫名稱。資料庫名稱限英數及底線 |
| database.username、password | 唯一的後端服務帳號，密碼以 YAML 字串加引號。不要把本機管理員設定帶到正式機 |
| database.pool_size、max_overflow | 每程序常駐上限與額外連線上限，預設 5 加 10。依 DBA 配額調整 |
| database.pool_timeout、pool_recycle | 等待取得連線及連線回收秒數，預設 15、1200。另啟用 pool_pre_ping |
| upload_limit_bytes | 省略、null 或 0 時不限制大小。只有正整數才會套用管理員指定的位元組上限，亦適用於 Legacy 附件 |
| storage_dir | 匯入期間存放原檔與已解析異動的暫存檔。需可寫入。Legacy 對帳報告另存於 migration-reports 子目錄 |
| log_dir、log_level | drm.log 每 10,000,000 bytes 輪替，保留 5 個備份，預設 INFO。需可寫入，請勿公開日誌 |

HTTP 路徑與查詢參數可能包含 Project、Node 和原始檔名。後端關閉 Uvicorn access log，反向代理亦應依公司政策遮蔽或限制存取相關日誌。

## EDA 工具清單

正式設定放在 Git 工作區外或已忽略的 `config.yml`，僅服務帳號可讀。部署包只含使用虛構工具的 `config.example.yml`。以下示範新增第三個工具。

```yaml
eda_tools:
  - code: tool_one
    name: Tool One
  - code: tool_two
    name: Tool Two
  - code: tool_three
    name: Tool Three
legacy_tool_code: tool_one
legacy_node_aliases: {}
```

- `code` 允許 1 至 64 個英數字、底線或連字號。`name` 去除前後空白後須有 1 至 128 個字元。兩欄都不能重複，檢查時忽略大小寫。
- 既有工作區升級前，在公司環境以 `SELECT code, display_name FROM tools WHERE enabled=1 ORDER BY id` 核對原有代碼與名稱。逐筆填入 `code` 與 `name`，代碼大小寫保持原樣。請勿將查詢結果貼進共用文件。舊版設定檔缺少 `eda_tools` 時會拒絕啟動。這次更新不需要修改資料庫結構。
- 啟動時依代碼同步至資料庫，重複啟動不重複建檔。新增代碼會建立可用工具，使用者需在「設定」中選擇適用的 Node。只改 `name` 可保留原有工具 ID 和關聯。改代碼會視為另一種工具。
- 清單移除的代碼會停用並保留關聯。重新加回相同代碼時會恢復原設定。若移除的是 `legacy_tool_code` 指定的工具，請同步調整或移除該欄。沒有可用工具的 Node 仍能查詢歷史資料，需先設定工具才能再次匯入。
- 同一資料庫的所有執行個體應使用相同清單。服務會留下工具異動稽核，更新受影響 Node 的版本，保留每個既有 Revision 的工具名稱、期限及工作。
- 舊庫遷移由 `legacy_tool_code` 指定來源工具，只有明列在私人 `legacy_node_aliases` 的名稱才套用對照。每次遷移沿用相同設定。映射版本已更新，之前的試跑庫仍可保留，新的遷移演練請使用獨立空庫。

## 大檔匯入

- 舊設定若包含 `upload_limit_bytes: 5242880`，請將值改為 `null` 並重啟。網頁及命令列會將檔案送往同一個端點，上傳和等待匯入結果都未設定固定的用戶端逾時。其他 API 仍保留原本的逾時設定。
- `storage_dir` 請使用有足夠空間、僅服務帳號能存取的磁碟。預留同時上傳的原檔與解析結果，包含可能重複儲存的條文原文，大小取決於內容。暫存檔會在交易完成或失敗時關閉移除，長期原檔仍由資料庫備份涵蓋。
- 反向代理可能另有請求大小、緩衝及讀寫逾時設定，請用實際網速和代表性大檔驗證。MariaDB 需有足夠的資料及交易日誌空間。每筆原檔分塊為 512 KiB 以內，`max_allowed_packet` 需容納轉義後的分塊及 SQL，也要能容納單條 Rule 的欄位與完整描述。資料庫的單筆欄位及連線逾時限制仍適用。
- 單次大型匯入與它的工具工作、原檔及稽核使用同一交易。同 Node 的設定修改與其他匯入可能等待鎖定。網路中斷時先查看版本清單，再依需要重送原檔。

## 自動註冊路由

以下為設定片段，請在現有設定中調整對應欄位並保留 database 等其他區塊。開關與 url、token 沿用 opencode-case-investigator 的命名，放在與 host、base_path 相同的頂層。此例省略 port。

```yaml
host: 127.0.0.1
base_path: "/tools/drm-revision"
traefik-api:
  enable: true
  url: "http://127.0.0.1:8000"
  token: "<填入本機部署用的 API_TOKEN>"
  name: drm-revision
  upstream_host: ""
```

- `enable` 使用 YAML 布林值。設為 false 或整段省略時完全不呼叫路由管理 API。啟用時必須提供 url 和 token。url 指向 Traefik-API 管理服務，可包含其部署前綴，不含 /v1/routes。請勿填入 Traefik Dashboard 網址。跨主機建議使用 HTTPS。
- `name` 預設為 drm-revision，開頭限小寫英數，之後可含連字號，最多 63 字元。不同部署請分配獨立名稱和子路徑。**空白 base_path 會註冊根路徑 /，共用 Traefik 請使用專用子路徑。**
- `upstream_host` 省略或留空即沿用 host。若 host 為 0.0.0.0 或 ::，請指定 Traefik 可達的主機名稱或 IP，不含協定和埠。IPv6 請用無方括號的位址。確認 Traefik-API 的 ALLOWED_UPSTREAM_HOSTS 或 ALLOWED_UPSTREAM_CIDRS 包含此目標。127.0.0.1 僅適用於代理和後端能透過同一 loopback 連線時。
- 僅 `serve` 會註冊。先綁定 socket 取得實際埠，再以 Bearer token 發送 `PUT /v1/routes/{name}`，保留原前綴。註冊成功後 Uvicorn 接手同一 socket，設定檔不會被改寫。若作業系統分配 41235，以上範例的請求內容如下。

```json
{
  "pathPrefix": "/tools/drm-revision",
  "stripPrefix": false,
  "upstreams": ["http://127.0.0.1:41235"],
  "probePath": "/tools/drm-revision/"
}
```

- HTTP 2xx 代表註冊成功。逾時、連線失敗或其他 HTTP 狀態會中止啟動並釋放 socket。401 請確認 token，422 請檢查 upstream 白名單及參數，409 可能來自既有服務仍回應或路由歸屬衝突，503 可能是舊服務探測結果不明。連線逾時設定為 30 秒。
- 關閉服務或停用開關不會刪除已建立的路由。下一次啟動時由 Traefik-API 探測原有 upstream 並判斷是否可更新。舊服務仍在運作時，先正常停止再重啟。路由 API 回應成功僅表示設定已被接受，仍需透過實際代理驗證外部網址。

## MariaDB 與 schema

由 DBA 準備 InnoDB 與 utf8mb4，核對交易隔離設定、連線數、封包大小和備份政策。應用程式不安裝資料庫伺服器。若由 DBA 預建，可使用以下 SQL，然後執行 migrate。

```sql
CREATE DATABASE IF NOT EXISTS drm_revision_workspace
  CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;
```

- `init-db` 建立設定中的資料庫並執行遷移。僅供有建庫權限的帳號執行。
- `migrate` 將既有資料庫升至 Alembic head，可重複執行。應用程式啟動不會自動執行 DDL。
- `check-db` 對比已遷移的 schema 與 ORM。資料庫同時放置其他應用程式的表時可能出現額外差異，請使用專用資料庫。
- 新版本於 `backend/migrations/versions` 加入獨立的遷移檔，填寫 revision 和 down_revision，提供 upgrade 和 downgrade。先於空庫及舊版副本測試 migrate、check-db 和資料保留。不要修改已部署的 revision。
- 升級前停止寫入並備份資料庫及舊版程式，使用獨立遷移帳號執行 DDL。MariaDB DDL 可能隱式提交，失敗時檢查已執行的步驟，必要時還原備份。一般執行帳號需要對應應用表的 SELECT、INSERT、UPDATE 權限。稽核表 `audit_events` 可限 SELECT、INSERT。使用者不用擁有資料庫帳號。

### 既有資料庫升級

停止寫入並備份。設定檔的 `database.name` 應指向包含 `revision_schema_version` 的工作區，例如 `drm_revision_workspace`。rev_0002 新增 `revision_file_chunks`，rev_0003 新增 `revision_file_spans`。若已有分塊資料，禁止直接降版。舊框架的資料庫不會被自動轉換。

**[rev_0004](../backend/migrations/versions/rev_0004.py) 會刪除 `annotations` 中所有 Comment，並移除 `annotation_kind` 欄位。** 此步需要對 `annotations` 的 DELETE 與 ALTER 權限。即使回退結構，已刪除的 Comment 也只能從備份還原。Note 的對應位置、文字與版號均保留，原檔、工作狀態與稽核紀錄不變，不用重新匯入。請依序執行以下指令。

```sh
make migrate CONFIG=config.yml
make check-db CONFIG=config.yml
make run CONFIG=config.yml
```

新版服務帳號需要對 `revision_file_spans` 有 SELECT、INSERT 權限。新檔在匯入交易中建立索引。既有檔案在第一次用新版預覽時才補建，服務會依序讀取整份原檔，每批最多 512 KiB。大型舊檔第一次開啟可能較久。相同檔案的並行請求會共用索引，失敗時整批回滾，可按「重試」。既有整檔欄位、分塊資料及 Legacy 遷移時有保存的附件皆可使用，無須重新匯入。若 Legacy 僅有檔名或路徑，系統無法從中還原原文。

若收到資料庫結構不符的錯誤，先核對設定的庫名與連線位置，請勿在其他應用的資料庫內重建資料表。需遷移公司 Legacy 資料時使用[獨立候選庫](REVISION_WORKSPACE.md#legacy-試跑)。

## 建置

### 單檔執行檔

在具備 Python 3.9.10、GNU Make、Node.js、npm、binutils 和 Python 共享函式庫的相容主機上執行。預設 make 目標會使用 requirements.txt 的 PyInstaller 鎖定版本。

```sh
make
backend/dist/DRM_Revision migrate --config /etc/drm/migration.yml
backend/dist/DRM_Revision serve --config /etc/drm/config.yml
```

部署時可單獨轉移 `backend/dist/DRM_Revision` 及外部設定檔。這個版本啟動時會解壓到暫存目錄，請確認有足夠空間與執行權限。若目標環境限制暫存目錄的執行權限，可使用下方目錄式發行包。兩種版本均由 `scripts/package.sh` 收集靜態檔及遷移，使用相同 CLI 和路由註冊設定。

### 目錄式發行包

在相同 RHEL 8.10 x86_64 環境準備附共享函式庫的 Python 3.9.10、venv、binutils、bash、tar、Node.js 與 npm。Python 直接相依記錄於 backend/requirements.in 和 dev.in，完整安裝依 backend/requirements.txt，前端依 package-lock.json。下列指令由根目錄執行。

```sh
python3.9 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
.venv/bin/python -m pip check
bash scripts/build.sh
```

腳本執行 npm ci、前端 lint、TypeScript、Vite 及 PyInstaller onedir，輸出 `dist/DRM_Revision-linux-x86_64.tar.gz`。不會複製本機設定與資料庫帳密。整個 dist/DRM_Revision 子目錄會被重新產生，不要把設定或日誌放在裡面。只重建前端可進入 frontend 執行 `npm run build`，已封裝版本需再打包才會包含新檔。

若建置機也無外網，在相容的連網建置機依鎖檔準備 Python wheelhouse 與 npm 快取，連同原始碼透過公司核准方式轉移。兩機須有相容的 CPU、OS 和工具版本。下列第一組在連網機執行，第二組在離線建置機執行。

```sh
.venv/bin/python -m pip download --only-binary=:all: -r backend/requirements.txt -d wheelhouse
cd frontend
npm ci --cache ../npm-cache --no-audit --no-fund
cd ..
```

```sh
python3.9 -m venv .venv
.venv/bin/python -m pip install --no-index --find-links wheelhouse -r backend/requirements.txt
cd frontend
npm ci --offline --cache ../npm-cache --no-audit --no-fund
cd ..
bash scripts/build.sh --offline
```

`--offline` 使用現有 node_modules，略過 npm ci。若缺少可用 wheel 或快取，需先於相容建置機補齊。PyInstaller 產物依賴建置平台的系統 ABI，本機 Ubuntu 測試包不可直接視為已驗證的 RHEL 版本。

## 離線執行與 tcsh

只把壓縮檔轉移到測試主機，解壓後保留整個目錄，包含 _internal、遷移、前端、合成報表與設定範本。執行時不需 Node.js、npm、外網或另裝 Python 套件。以下以 DBA 已建庫為例，將路徑換成實際位置。

```sh
tar -xzf DRM_Revision-linux-x86_64.tar.gz
cd DRM_Revision
./DRM_Revision migrate --config /etc/drm/migration.yml
./DRM_Revision check-db --config /etc/drm/migration.yml
./DRM_Revision serve --config /etc/drm/config.yml
```

tcsh 可直接使用上述命令，或以封裝內的腳本代替最後一行。

```tcsh
./start.tcsh /etc/drm/config.yml
```

Traefik 應將子路徑及其下所有請求轉送同一後端，保留前綴，勿使用 StripPrefix。例子採 `base_path: "/drm-revision"`，路由規則可用 ``Path(`/drm-revision`) || PathPrefix(`/drm-revision/`)``。瀏覽器由 `/drm-revision/` 載入相對資源，呼叫 `/drm-revision/api/health`，專案網址為 `/drm-revision/#/projects/1`。不要對 API 回應啟用共用快取。依實際網路設定 TLS、受信任代理與存取限制。

## 上線前仍需確認

MariaDB 10.2.34 已停止官方維護，請由公司 DBA 與資安單位確認安全修補、隔離與風險接受狀態。同時確認 Python 3.9.10、RHEL 8.10 及固定依賴的內部修補狀態。正式上線仍需完成身分驗證與授權、確認服務帳號、備份還原演練、容量及實際 Traefik 路徑，並在指定版本重跑測試。
