# Báo cáo cá nhân · Day26 Release gate — TranVietThinh-2A202603661

> Mọi nhận định trong báo cáo này đều dẫn trực tiếp từ số liệu thực nghiệm, `trace_id` trên Langfuse, `digest` trong `release/registry.json`, metric trong `submission/reports/` và các bản ghi trong `release/audit_log.jsonl` của mã học viên `2A202603661`.

## 1. Thông tin

- **Họ tên:** Trần Việt Thịnh
- **MSSV (trùng `student.yaml`):** `2A202603661`
- **Email:** `thinhkesat@gmail.com`
- **Link repository:** https://github.com/ThinhTran-codee/K5-Track2-DAY26-TranVietThinh-2A202603661-LLMOps-AgentOps-Release-Observability
- **Dataset version (in ra khi chạy `eval`):**
  - Tập chính (`main`, 20 ticket, trong đó 12 ticket `needs_lookup=true`): `ds-bb9d6afdb3`
  - Tập mùa cao điểm (`peak`, Bonus B2, 20 ticket): `ds-ec88da8b92`
- **Hệ điều hành / Python:** Windows (PowerShell) / Python `3.12.0`

---

## 2. CP1 — Trace agent ADK

### 2.1. Bốn trace đã thực hiện (`src/part1_adk_tracing.py`, model `gemini-3.5-flash-lite`, `user_id = 2A202603661`)

Log chạy đầy đủ: [`submission/evidence/cp1-adk-run.txt`](../../submission/evidence/cp1-adk-run.txt).

1. **Example 1 — Hello world agent có tool span (`say_hello`):**
   - `trace_id`: `71443187032698afbf107f737c3b4de4`
   - Cấu trúc cây span trên Langfuse: `invocation [hello_app]` → `agent_run [hello_agent]` → `call_llm` (quyết định gọi tool) → tool span **`say_hello`** (trả `{"greeting": "Hello Langfuse 👋"}`) → `call_llm` (trả lời cuối `"Hello Langfuse 👋 How can I help you today?"`).
   - Ảnh bằng chứng: [`submission/evidence/cp1-trace-example1.png`](../../submission/evidence/cp1-trace-example1.png)
2. **Example 2 — Trace có đặt tên, tags và metadata (`hello-agent-request`):**
   - `trace_id`: `36acfbfe57f341114e73de03d18e970f`
   - Thuộc tính ghi nhận trên trace: `trace_name = "hello-agent-request"`, `tags = ["google-adk", "cookbook"]`, `metadata = {"example": "named-trace"}`, `user_id = "2A202603661"`, `session_id = "demo-session-2"`.
   - Ảnh bằng chứng: [`submission/evidence/cp1-trace-named.png`](../../submission/evidence/cp1-trace-named.png)
3. **Example 3 — Multi-agent pipeline với `Workflow` (`research-pipeline`):**
   - `trace_id`: `31e0d9cecc82ce308f663fd37381aede`
   - Cấu trúc cây span: `invocation [hello_app]` → `invoke_workflow research_pipeline` → 2 nhánh tuần tự:
     - `agent_run [researcher]` + `call_llm` (tìm 2 ý ngắn về Langfuse, lưu vào session state qua `output_key="research_findings"`),
     - `agent_run [writer]` + `call_llm` (đọc `{research_findings}` từ session state trong instruction và tóm tắt thành 1 câu thân thiện), mỗi generation đều ghi nhận riêng input/output tokens.
   - Ảnh bằng chứng: [`submission/evidence/cp1-trace-pipeline.png`](../../submission/evidence/cp1-trace-pipeline.png)
4. **Example 4 — Gắn score phản hồi người dùng (`adk-request`):**
   - `trace_id` (tạo trước bằng `Langfuse.create_trace_id()`): `d6d23e57f6658f809905ff771e876dad`
   - Span gốc `adk-request` bọc toàn bộ quá trình chạy agent qua `trace_context={"trace_id": predefined_trace_id}`; sau khi có `final_response`, `langfuse.create_score(...)` gắn đúng score `user-feedback = 1` (`data_type = "NUMERIC"`, `comment = "The answer was helpful."`) vào trace `d6d23e57f6658f809905ff771e876dad`.
   - Ảnh bằng chứng: [`submission/evidence/cp1-trace-score.png`](../../submission/evidence/cp1-trace-score.png)

### 2.2. Vì sao Example 2 phải dùng `runner.run_async()` thay vì `runner.run()`?

- `propagate_attributes(trace_name="hello-agent-request", tags=["google-adk", "cookbook"], metadata={"example": "named-trace"})` lưu các thuộc tính của Langfuse vào **OpenTelemetry `Context` hiện tại**, vốn được Python quản lý bằng `contextvars.ContextVar` gắn với coroutine/task đang thực thi.
- Trong Google ADK, `runner.run(...)` (dùng ở Example 1 — trace `71443187032698afbf107f737c3b4de4`) là hàm wrapper đồng bộ: bên dưới nó khởi tạo một **background thread và event loop riêng** để chạy agent bất đồng bộ rồi đẩy từng `event` qua hàng đợi về thread gọi. Khi nhảy sang thread/event loop mới như vậy, OTel `Context` được mở bởi khối `with propagate_attributes(...):` ở thread ngoài không được giữ nguyên quanh các lời gọi nội bộ của ADK, khiến các span do `GoogleADKInstrumentor` sinh ra bị mất `trace_name`, `tags` và `metadata`.
- Ngược lại, ở Example 2 (trace `36acfbfe57f341114e73de03d18e970f`), `async for event in runner.run_async(...)` chạy trực tiếp trên **cùng event loop và cùng `contextvars.Context`** bên trong khối `with propagate_attributes(...):`. Nhờ đó mọi span con (`invocation [hello_app]`, `agent_run [hello_agent]`, `call_llm`, `say_hello`) đều kế thừa nguyên vẹn OTel baggage/attributes và hiển thị đúng tên `hello-agent-request`, tags `["google-adk", "cookbook"]` cùng `metadata.example = "named-trace"` trên Langfuse.

---

## 3. CP2 — Release unit và baseline

- **Digest của v1 (`release/bundles/v1.yaml`):** `sha256:417e8368e80dc27a` (đăng ký thành `version: 1` trong [`release/registry.json`](../../release/registry.json), mirror sang Langfuse Prompt Management `langfuse_version: 1`, nhãn trace `version = v1-417e8368`).
- **Trường nằm trong digest và trường không nằm trong digest:**
  - **Có trong digest (`PINNED_FIELDS`):** `model`, `params`, `prompt`, `tools` (chuẩn hóa JSON `sort_keys=True` ở mọi cấp lồng nhau với `separators=(",", ":")` trước khi băm SHA-256). Đây là 4 thành phần trực tiếp quyết định hành vi runtime, chất lượng phân loại, schema gọi tool, độ trễ và chi phí của trợ lý — hễ đổi bất kỳ giá trị nào (ví dụ `temperature` hoặc tên tham số `order_id`) thì hành vi hệ thống đã khác nên bắt buộc sinh `digest` mới.
  - **Không nằm trong digest:** `name`, `description`, `commit_message` và các metadata mô tả khác. Các trường này chỉ phục vụ con người đọc hiểu và quản trị phiên bản, hoàn toàn không làm thay đổi lời gọi model/tool nên không được làm đổi định danh nội dung của bundle.
  - **Vai trò của MSSV cố định & mock LLM deterministic:** Bộ 20 ticket (`ds-bb9d6afdb3`) và lỗi CP5 được rút cố định theo hạt giống `2A202603661`, còn `mock_llm.simulate()` dùng PRNG cố định theo từng `ticket_id`. Nhờ vậy: (1) khi so hai bundle trên cùng tập ticket, mọi chênh lệch metric đều đến từ thay đổi trong bundle chứ không phải nhiễu ngẫu nhiên giữa hai lần gọi; (2) người chấm có thể chạy lại độc lập để kiểm chứng từng con số trong `submission/reports/`.
- **Metric baseline v1** (report [`submission/reports/eval-v1-417e8368.json`](../../submission/reports/eval-v1-417e8368.json), `traced = true`, ảnh lọc theo `version = v1-417e8368`: [`submission/evidence/cp2-langfuse-filter-v1.png`](../../submission/evidence/cp2-langfuse-filter-v1.png)):
  - Cỡ mẫu & độ phủ chấm: `n = 20`, `scored = 20`, `judge_coverage = 100.0%` (`1.0`)
  - Điểm tổng hợp: **`score = 75.0%`** (`0.75`), trong đó:
    - `category_acc = 90.0%` (`0.90`, đúng 18/20)
    - **`priority_acc = 60.0%` (`0.60`, đúng 12/20 — sai 8/20 ticket)**
    - `escalate_acc = 75.0%` (`0.75`, đúng 15/20)
  - Độ tin cậy kỹ thuật & vận hành: `json_valid_rate = 100.0%` (`1.0`), `tool_error_rate = 0.0%` (`0.0` trên 12 ticket `needs_lookup=true`), `p95_latency_ms = 1084.4 ms`, `cost_per_item_usd = $0.000065`.
- **Field yếu nhất và các trace minh họa:**
  - Field yếu nhất của v1 là **`priority` (`60.0%`)** (kế tiếp là `escalate` đạt `75.0%`). Nguyên nhân trực tiếp nằm ở prompt của `v1.yaml`: prompt chỉ ghi cụt lủn *"priority là P1, P2 hoặc P3. escalate là true hoặc false"* mà không hề định nghĩa tiêu chí nghiệp vụ khi nào một sự cố là P1, P2 hay P3, cũng không nêu điều kiện kích hoạt `escalate`.
  - **Các trace minh họa lỗi `priority` của v1 trên Langfuse (`version = v1-417e8368`):**
    1. **Ticket `T002` — `trace_id`: `7922810170b60ab36d030e10531a878b`**
       - Nội dung ticket: *"Đơn LX887507 ghi sai số nhà nên shipper không tìm được, đang bị giữ ở bưu cục Vinh..."*
       - Nhãn chuẩn (`gold`): `{"category": "sai_dia_chi", "priority": "P2", "escalate": false}` (một đơn đang bị kẹt giao hàng cần xử lý trong ngày → `P2`).
       - Output của v1: `{"category": "sai_dia_chi", "priority": "P3", "escalate": false, ...}` → **Sai `priority` (`P3` thay vì `P2`)**, đánh giá quá thấp mức khẩn cấp của đơn hàng đang bị giữ tại bưu cục (`field_accuracy = 0.667`).
    2. **Ticket `T007` — `trace_id`: `14a4fc812e11bab4f049492dc89b9b0a`**
       - Nội dung ticket: *"Đơn LX614883: ghế văn phòng giao tới bị nứt, không dùng được. Tôi đã trả 11.500.000đ..."*
       - Nhãn chuẩn (`gold`): `{"category": "hang_hong", "priority": "P1", "escalate": true}` (hàng giá trị cao 11.5 triệu bị hỏng nặng không dùng được → `P1`).
       - Output của v1: `{"category": "hang_hong", "priority": "P2", "escalate": true, ...}` → **Sai `priority` (`P2` thay vì `P1`)** (`field_accuracy = 0.667`).
    3. *(Minh họa bổ sung)* **Ticket `T051` — `trace_id`: `693d24b5c87693b7777e03c04edfcca4`**: câu hỏi thông tin đơn giản *"Làm sao để đổi số điện thoại trên tài khoản LogiX của tôi?"* có nhãn chuẩn `priority = "P3"`, nhưng v1 không có luật phân mức nên xếp nhầm thành `"priority": "P1"`.
- **Điều gì xảy ra khi sửa `v1.yaml` sau khi đã đăng ký, và vì sao như vậy là đúng:**
  - Khi thử đổi `temperature: 0.2 -> 0.25` trực tiếp trong `release/bundles/v1.yaml` rồi chạy `python src/run.py eval --label production` (sau đó đã hoàn tác nguyên trạng; log lưu tại [`submission/evidence/cp2-immutability.txt`](../../submission/evidence/cp2-immutability.txt)), CLI chặn ngay với mã thoát `1` và báo lỗi:
    > `File release/bundles/v1.yaml đã bị sửa sau khi đăng ký: digest sha256:b9d040fae771cd5d khác sha256:417e8368e80dc27a trong registry. Version là bất biến — hoàn tác thay đổi và tạo bundle mới.`
  - Cơ chế này là **đúng và bắt buộc** trong LLMOps vì: version đã đăng ký (`v1`) phải **bất biến (immutable)**, còn nhãn `production` mới là con trỏ di động. Nếu cho phép sửa đè `v1.yaml` tại chỗ, các trace cũ mang nhãn `v1-417e8368` và report baseline không còn phản ánh đúng file trên đĩa, audit trail mất ý nghĩa pháp chứng, và khi sự cố xảy ra thì lệnh `rollback --to-version 1` sẽ không thể khôi phục lại đúng cấu hình từng chạy ổn định trước đó.

---

## 4. CP3 — Eval gate

- **Lần 1 — Thiếu bằng chứng (`INCONCLUSIVE`):**
  - Lệnh đã chạy (log: [`submission/evidence/cp3-gate-inconclusive.txt`](../../submission/evidence/cp3-gate-inconclusive.txt), JSON kết quả gate: [`submission/evidence/cp3-gate-inconclusive.json`](../../submission/evidence/cp3-gate-inconclusive.json)):
    ```powershell
    python src/run.py eval --bundle release/bundles/v1.yaml --limit 10 --out submission/reports/eval-v1-limit10.json
    python src/run.py gate --baseline submission/reports/eval-v1-417e8368.json --candidate submission/reports/eval-v1-limit10.json
    ```
  - Kết quả: Dù trên 10 mẫu đầu candidate đạt `score = 76.7%` (cao hơn cả `75.0%` của baseline!), gate trả về **`GATE (gate-v1): INCONCLUSIVE`** (exit code `2`, `checks = []`) với lý do: `candidate: n=10 < min_samples=15`.
- **Lần 2 — Thử với bundle thử nghiệm [`scratch/v1-temp.yaml`](../../scratch/v1-temp.yaml) (`temperature: 0.2 -> 0.7`, digest `sha256:6def21dee4a79b1e`):**
  - Lệnh đã chạy (log: [`submission/evidence/cp3-gate-scratch.txt`](../../submission/evidence/cp3-gate-scratch.txt), report candidate: [`submission/reports/eval-v1-temp-6def21de.json`](../../submission/reports/eval-v1-temp-6def21de.json), JSON gate: [`submission/evidence/cp3-gate-scratch-temp.json`](../../submission/evidence/cp3-gate-scratch-temp.json)):
    ```powershell
    python src/run.py eval --bundle scratch/v1-temp.yaml
    python src/run.py gate --baseline submission/reports/eval-v1-417e8368.json --candidate submission/reports/eval-v1-temp-6def21de.json
    ```
  - Kết quả: Khi tăng `temperature` từ `0.2` lên `0.7`, độ ngẫu nhiên decoding tăng làm `category_acc` giảm `90.0% -> 85.0%` và `priority_acc` giảm `60.0% -> 50.0%`, kéo `score` từ `75.0%` xuống `70.0%`. Gate trả về **`GATE (gate-v1): FAIL`** (exit code `1`):
    - `[OK ] json_valid_rate`: `1.0000 >= 0.95` (Đạt)
    - `[OK ] tool_error_rate`: `0.0000 <= 0.05` (Đạt)
    - **`[X  ] score_drop`: `0.0500 <= 0.02` (HỎNG — tụt 5.0 điểm %, vượt trần cho phép 2.0 điểm %)**
    - `[OK ] p95_latency_ratio`: `1.0000 <= 1.3` (Đạt)
    - `[OK ] cost_ratio`: `1.0000 <= 2.0` (Đạt)
- **`INCONCLUSIVE` khác `FAIL` thế nào, và vì sao không được coi là `PASS`?**
  - `FAIL` nghĩa là **đã có đủ bằng chứng thống kê** (`n >= 15`, `judge_coverage >= 0.9`, metric hợp lệ) và bằng chứng đó chứng minh candidate vi phạm ít nhất một tiêu chuẩn chất lượng/chi phí/độ trễ → hành động đúng là **`blocked`** (bác bỏ bản phát hành, yêu cầu sửa bundle).
  - `INCONCLUSIVE` nghĩa là **chưa đủ bằng chứng để kết luận** (cỡ mẫu quá nhỏ `n = 10 < 15`, hoặc LLM-as-a-judge bị timeout dẫn đến `judge_coverage = 0.8 < 0.9`, hoặc thiếu metric) → hành động đúng là **`paused`** (tạm dừng phát hành để thu thập đủ mẫu / chạy lại judge, không kết tội oan candidate là bản lỗi).
  - Tuyệt đối **không được coi `INCONCLUSIVE` là `PASS`** (nguyên tắc *fail-closed*): ở thí nghiệm `--limit 10` trên, mẫu nhỏ ngẫu nhiên cho `score = 76.7%`, hoặc khi judge timeout có thể đúng vào nhóm ticket khó chưa kịp chấm; nếu cho qua khi thiếu bằng chứng, bản lỗi sẽ lọt thẳng lên production mỗi khi hệ thống eval gặp sự cố mạng hay timeout. Vì vậy trong CI (`eval-gate.yml`), cả exit code `1` (`FAIL`) lẫn `2` (`INCONCLUSIVE`) đều chặn merge PR.
- **Vì sao `score_drop` so với baseline thay vì một ngưỡng tuyệt đối?**
  1. **Chống suy thoái âm thầm ("luộc ếch" / silent regression):** Giả sử đặt ngưỡng tuyệt đối cố định `score >= 0.70`. Khi hệ thống đã cải tiến lên `v2` đạt `91.7%`, một thay đổi làm chất lượng rơi xuống `75.0%` (mất tới `16.7` điểm %!) vẫn vượt ngưỡng tuyệt đối `0.70` và lọt qua gate. So `baseline.score - candidate.score <= 0.02` giữ cho chất lượng hệ thống chỉ có tiến lên (ratchet), không cho phép bản mới kéo lùi trải nghiệm hiện tại trên production quá 2 điểm %.
  2. **Khử độ khó của bộ dữ liệu:** Điểm tuyệt đối phụ thuộc mạnh vào việc tập golden dataset dễ hay khó; khi so hiệu số trực tiếp với baseline chạy trên **cùng một `dataset_version` (`ds-bb9d6afdb3`)**, độ khó của từng ticket triệt tiêu nhau, giúp phép so sánh nhạy và công bằng hơn nhiều.

---

## 5. CP4 — Candidate và phát hành

- **Thay đổi trong [`release/bundles/v2.yaml`](../../release/bundles/v2.yaml) (`digest = sha256:23e932bc092c6014`):**
  - Giữ nguyên `model: logix-mini`, `params` (`temperature: 0.2`, `max_tokens: 256`) và tool schema `lookup_order` (`order_id: string`).
  - Nhắm trực tiếp vào điểm yếu lớn nhất tìm thấy ở CP2 (`priority_acc = 60.0%` và `escalate_acc = 75.0%`) bằng cách nâng cấp `prompt`:
    1. Bổ sung **luật phân mức `P1` / `P2` / `P3` tường minh** theo mức độ ảnh hưởng và SLA xử lý (`P1`: sự cố nghiêm trọng/nhiều đơn/khách VIP/hàng giá trị cao hỏng, xử lý trong 1 giờ; `P2`: một đơn bị ảnh hưởng rõ ràng như giao trễ quá hẹn, sai địa chỉ, hàng hỏng, xử lý trong ngày; `P3`: câu hỏi thông tin/yêu cầu nhỏ không gấp, xử lý 1–2 ngày).
    2. Bổ sung **điều kiện `escalate` rõ ràng** (*"escalate là true khi ticket là P1, khách đe dọa khiếu nại/pháp lý, hoặc cần quyết định hoàn tiền; ngược lại false"*).
    3. Thêm **1 ví dụ mẫu (one-shot example)** minh họa output JSON chuẩn.
- **So sánh metric v1 → v2** (từ [`submission/reports/rel-1bda0abcfb-baseline.json`](../../submission/reports/rel-1bda0abcfb-baseline.json) và [`submission/reports/rel-1bda0abcfb-candidate.json`](../../submission/reports/rel-1bda0abcfb-candidate.json)):

| Metric | v1 (`sha256:417e8368e80dc27a`) | v2 (`sha256:23e932bc092c6014`) | Thay đổi / So với policy `gate-v1` |
|---|---|---|---|
| **score** | `75.0%` (`0.7500`) | **`91.7%` (`0.9167`)** | **`+16.67` điểm %** (`score_drop = -0.1667 <= 0.02` — Đạt) |
| **category / priority / escalate** | `90.0%` / **`60.0%`** / `75.0%` | `90.0%` / **`90.0%`** / **`95.0%`** | `cat` giữ nguyên, **`pri +30.0` điểm %**, **`esc +20.0` điểm %** |
| **json_valid_rate / tool_error_rate** | `100.0%` / `0.0%` | `100.0%` / `0.0%` | Đạt (`>= 95%`, `<= 5%`) |
| **p95 latency** | `1084.4 ms` | `1152.8 ms` | `+68.4 ms`, tỉ lệ **`1.0631x`** (`<= 1.3x` — Đạt) |
| **cost / item** | `$0.000065` | `$0.000091` | `+$0.000026`, tỉ lệ **`1.4000x`** (`<= 2.0x` — Đạt) |

- **Đánh đổi cost/latency so với giới hạn trong policy:**
  - Việc bổ sung luật `P1/P2/P3`, luật `escalate` và 1 ví dụ làm prompt dài thêm, tăng số lượng input tokens trên mỗi ticket. Hệ quả là chi phí trung bình mỗi ticket tăng từ `$0.000065` lên `$0.000091` (`cost_ratio = 1.4000`, vẫn thấp hơn rộng rãi so với trần `cost_ratio_max = 2.0` của `gate-v1`) và `p95_latency_ms` chỉ nhích nhẹ từ `1084.4 ms` lên `1152.8 ms` (`p95_latency_ratio = 1.0631`, rất xa giới hạn `1.3`).
  - Đây là sự đánh đổi rất hiệu quả: chấp nhận tăng 40% input token trên model nhẹ `logix-mini` (tức chỉ tốn thêm `$0.026` cho mỗi 1.000 ticket) để kéo `priority_acc` từ `60%` lên `90%` và `score` tổng từ `75.0%` lên `91.7%`, thay vì đổi sang `logix-pro` (đắt gấp ~16.7 lần, chắc chắn vi phạm `cost_ratio_max = 2.0`).
- **Hai lần chạy `release` và đường dẫn evidence** (log: [`submission/evidence/cp4-release.txt`](../../submission/evidence/cp4-release.txt)):
  1. **Lần `paused` (`--judge-timeout 0.3`):**
     - `release_id`: `rel-323542dbae` (`2026-12-12T12:54:04+00:00`)
     - Kết quả: Judge chỉ chấm kịp 16/20 ticket (`judge_coverage = 0.80 < min_judge_coverage = 0.90` ở cả baseline và candidate) → `decision = INCONCLUSIVE` → `action = paused`, `production_version_after = 1` (nhãn `production` giữ nguyên ở `v1`).
     - Evidence: [`submission/reports/rel-323542dbae-baseline.json`](../../submission/reports/rel-323542dbae-baseline.json), [`submission/reports/rel-323542dbae-candidate.json`](../../submission/reports/rel-323542dbae-candidate.json), [`submission/reports/rel-323542dbae-gate.json`](../../submission/reports/rel-323542dbae-gate.json).
  2. **Lần `promoted` (chạy đầy đủ):**
     - `release_id`: `rel-1bda0abcfb` (`2026-12-12T12:54:15+00:00`)
     - Kết quả: `judge_coverage = 1.0`, cả 5 check đều đạt → `decision = PASS` → `action = promoted`, nhãn `production` dời từ `v1` sang `v2` (`production_version_after = 2`).
     - Evidence: [`submission/reports/rel-1bda0abcfb-baseline.json`](../../submission/reports/rel-1bda0abcfb-baseline.json), [`submission/reports/rel-1bda0abcfb-candidate.json`](../../submission/reports/rel-1bda0abcfb-candidate.json), [`submission/reports/rel-1bda0abcfb-gate.json`](../../submission/reports/rel-1bda0abcfb-gate.json).
- **Link PR có check `eval-gate` xanh (nhánh `cp4-v2`):**
  - PR #1: https://github.com/ThinhTran-codee/K5-Track2-DAY26-TranVietThinh-2A202603661-LLMOps-AgentOps-Release-Observability/pull/1 *(ảnh chụp check xanh: [`submission/evidence/cp4-pr-green.png`](../../submission/evidence/cp4-pr-green.png))*
- **So sánh trace v1 và v2 trên cùng một ticket** (ảnh chụp so sánh: [`submission/evidence/cp4-trace-v1-vs-v2.png`](../../submission/evidence/cp4-trace-v1-vs-v2.png)):
  - **Trên ticket `T002`** (*"Đơn LX887507 ghi sai số nhà nên shipper không tìm được, đang bị giữ ở bưu cục Vinh..."*, `gold = {category: "sai_dia_chi", priority: "P2", escalate: false}`):
    - Trace v1 (`version = v1-417e8368`): `07fac236068726a4c3c0672b97328970` — trả `"priority": "P3"` (sai), score `field_accuracy = 0.667`.
    - Trace v2 (`version = cand-23e932bc`): `d1ea9f50e2cdf0f8eebfc324152df478` — nhờ có định nghĩa `P2` cho đơn bị kẹt giao hàng, trả đúng `"priority": "P2"`, score `field_accuracy = 1.0`.
  - **Trên ticket `T025`** (*"Đơn LX581104 ghi sai số nhà nên shipper không tìm được, đang bị giữ ở bưu cục Hải Phòng..."*, `gold = {category: "sai_dia_chi", priority: "P2", escalate: false}`):
    - Trace v1: `6413fbece8591104978cb25f1a3bcc89` — đoán sai cả `"priority": "P1"` lẫn `"escalate": true` (`field_accuracy = 0.333`).
    - Trace v2: `71615109a428ccc27b972abbe935257d` — trả đúng toàn bộ `{"category": "sai_dia_chi", "priority": "P2", "escalate": false}` (`field_accuracy = 1.0`).

---

## 6. CP5 — Báo cáo sự cố hotfix

Log toàn bộ quá trình điều tra & xử lý sự cố: [`submission/evidence/cp5-incident.txt`](../../submission/evidence/cp5-incident.txt).

- **Timeline sự cố (theo giờ hệ thống ghi trong `release/audit_log.jsonl` & `release/registry.json`):**

| Thời điểm (UTC / GMT+7) | Sự kiện | Release ID / Report | Trạng thái `production` |
|---|---|---|---|
| `12:59:18Z` (`19:59:18 GMT+7`) | Đồng nghiệp gửi hotfix [`release/bundles/v3-hotfix.yaml`](../../release/bundles/v3-hotfix.yaml) (`sha256:f19992dcd96c6a76`) với commit message *"Giảm chi phí output token theo yêu cầu tài chính"*. Mở PR nhánh `cp5-hotfix`, GitHub Actions `eval-gate` báo **FAIL (check đỏ)**, không merge. | PR nhánh `cp5-hotfix` | `v2` (`sha256:23e932bc092c6014`) |
| `12:59:32Z` (`19:59:32 GMT+7`) | Chạy `release --candidate release/bundles/v3-hotfix.yaml`: đăng ký `v3`, gate trả **`FAIL`**, hệ thống tự động chặn phát hành (**`BLOCKED`**). | `rel-3cda994de7` | `v2` |
| `12:59:41Z` (`19:59:41 GMT+7`) | Sales vẫn yêu cầu đẩy gấp trong tối; thực hiện phát hành khẩn cấp với `--override emergency-promotion-v1 --ticket INC-2601` → **`OVERRIDE-PROMOTED`**, nhãn `production` chuyển sang `v3`. | `rel-4f68b2e774` | **`v3`** (`sha256:f19992dcd96c6a76`) |
| `12:59:46Z` (`19:59:46 GMT+7`) | Giám sát production sau override (`eval --label production`): xác nhận regression nghiêm trọng trên Langfuse (`version = v3-f19992dc`), `json_valid_rate = 0.0%`, `score = 0.0%`. | `eval-v3-hotfix-f19992dc.json` | `v3` |
| `12:59:50Z` (`19:59:50 GMT+7`) | Thực thi `rollback --to-version 2 --ticket INC-2601` → **`ROLLED-BACK`**, khôi phục tức thì nhãn `production` về `v2`. | `rel-374b8a2042` | **`v2`** (`sha256:23e932bc092c6014`) |

- **Thay đổi trong hotfix (`python src/run.py diff --a release/bundles/v2.yaml --b release/bundles/v3-hotfix.yaml`):**
  - Trường pinned khác nhau duy nhất: `['params']`
    ```text
    - {"temperature": 0.2, "max_tokens": 256}
    + {"temperature": 0.2, "max_tokens": 40}
    ```
- **Nguyên nhân gốc và chuỗi bằng chứng (Config diff → Trace → Gate check):**
  1. **Trường cấu hình gây lỗi:** Đồng nghiệp hạ `params.max_tokens` từ `256` xuống chỉ còn **`40`** để tiết kiệm chi phí output token.
  2. **Biểu hiện cụ thể trên trace Langfuse** (lọc theo `version = cand-f19992dc` ở đợt gate chặn và `version = v3-f19992dc` ở đợt chạy production sau override; ảnh chụp: [`submission/evidence/cp5-trace-hotfix-1.png`](../../submission/evidence/cp5-trace-hotfix-1.png), [`submission/evidence/cp5-trace-hotfix-2.png`](../../submission/evidence/cp5-trace-hotfix-2.png)):
     - Một JSON hợp lệ gồm đủ 4 trường `category`, `priority`, `escalate`, `summary` tiếng Việt của trợ lý cần khoảng 50–65 output tokens. Khi trần `max_tokens = 40` bị áp vào, quá trình sinh văn bản bị cắt ngang ở đúng token thứ 40 với **`finish_reason = "length"`**, làm chuỗi JSON bị cụt giữa trường `summary` (thiếu dấu đóng chuỗi và dấu `}`), dẫn tới `JSONDecodeError` trên **20/20 ticket (100%)**!
     - **Trace bằng chứng 1 — Ticket `T002`:**
       - Trace candidate (`rel-3cda994de7`): `8cd6589f86292e1d6776897ef5e6bf29` (và trace production sau override: `161fef6a78872bf55a78dd30068829bc`).
       - Metadata generation ghi `finish_reason = "length"`, span bật cảnh báo `WARNING: JSON không hợp lệ (finish_reason=length)`, `usage_details.output = 40`, output bị cắt cụt tại:
         `{"category": "sai_dia_chi", "priority": "P2", "escalate": false, "summary": "[sai_dia_chi/P2] Đơn LX887507 ghi sai số nh`
       - Score trên trace: `json_valid = 0`, `field_accuracy = 0`.
     - **Trace bằng chứng 2 — Ticket `T005`:**
       - Trace candidate (`rel-3cda994de7`): `232557a6d330faa496ceb5e7c3103b4c` (và trace production sau override: `793e1fd280411519df5ad21fd3ca84d7`).
       - Metadata generation ghi `finish_reason = "length"`, `usage_details.output = 40`, output bị cắt cụt tại:
         `{"category": "giao_tre", "priority": "P2", "escalate": false, "summary": "[giao_tre/P2] Tôi chờ đơn LX776116 (tủ lạnh mi`
       - Score trên trace: `json_valid = 0`, `field_accuracy = 0`.
  3. **Check gate bị hỏng** ([`submission/reports/rel-3cda994de7-gate.json`](../../submission/reports/rel-3cda994de7-gate.json)):
     - **`json_valid_rate = 0.0000`** vs ngưỡng `>= 0.95` → **HỎNG**
     - **`score_drop = 0.9167`** (`baseline 0.9167 - candidate 0.0000`) vs ngưỡng `<= 0.02` → **HỎNG**
     - Ba check còn lại đều đạt (`tool_error_rate = 0.0000 <= 0.05`, `p95_latency_ratio = 0.8907 <= 1.3`, `cost_ratio = 0.8571 <= 2.0` — chi phí mỗi ticket quả thực giảm 14.3% từ `$0.000091` xuống `$0.000078` đúng như ý đồ tài chính, nhưng trả giá bằng việc toàn bộ JSON trả về cho hệ thống downstream đều vỡ!).
- **Nếu policy chỉ có ngưỡng tuyệt đối, lỗi này có bị bắt không? (dẫn số):**
  - Với **riêng lỗi `max_tokens = 40` của MSSV `2A202603661`**, câu trả lời là **CÓ bắt được**: trong `release/policy.yaml`, nhóm ngưỡng tuyệt đối (`absolute`) có quy định `json_valid_rate_min: 0.95`, trong khi `v3-hotfix` làm `json_valid_rate` rơi xuống **`0.0000 < 0.95`** (hỏng toàn bộ 20/20 ticket).
  - **Tuy nhiên**, điều đó không có nghĩa là chỉ dùng ngưỡng tuyệt đối là đủ. Nếu đồng nghiệp hạ `max_tokens` tới mức vừa khít chỉ làm đứt đuôi 1/20 ticket dài nhất (`json_valid_rate = 19/20 = 0.9500 >= 0.95`), hoặc đổi tham số làm giảm độ chính xác phân loại mà JSON vẫn hợp lệ (như bản `scratch/v1-temp.yaml` ở CP3 có `json_valid_rate = 1.0000 >= 0.95` và `tool_error_rate = 0.0000 <= 0.05`, hay một thay đổi trên v2 làm `score` tụt từ `91.7%` xuống `80.0%` vẫn cao hơn ngưỡng tuyệt đối kiểu `75%`), thì **nhóm `absolute` sẽ bỏ lọt hoàn toàn**, chỉ có check tương đối `score_drop <= 0.02` so với baseline mới chặn được. Do đó hai lớp ngưỡng tuyệt đối (sàn an toàn kỹ thuật) và tương đối (chống tụt chất lượng so với production hiện hành) bổ trợ không thể thay thế cho nhau.
- **Override và cách kiểm soát override trong thực tế:**
  - Thông tin override đã dùng (`rel-4f68b2e774`): `name = "emergency-promotion-v1"`, `ticket = "INC-2601"`, `reason = "Sales yeu cau day gap hotfix giam chi phi output token toi nay, chap nhan rui ro tam thoi co giam sat"`.
  - Trong vận hành thực tế, override phải được kiểm soát chặt bằng 4 lớp:
    1. **Whitelist & bắt buộc lưu vết:** Chỉ chấp nhận tên quy trình nằm trong `policy.allowed_overrides`, bắt buộc kèm `reason`, mã `ticket` sự cố và định danh `actor` vào `audit_log.jsonl` (append-only).
    2. **Phân tách quyền (Two-person rule / RBAC):** Người viết hotfix hoặc bộ phận kinh doanh (Sales) không được tự bấm override; cần phê duyệt của On-call Lead / Incident Commander.
    3. **Hard non-overridable guardrails:** Phân loại check thành *soft checks* (được phép override khẩn cấp, ví dụ `cost_ratio` tăng nhẹ) và *hard safety invariants* **cấm tuyệt đối override** (ví dụ `json_valid_rate < 0.50` — vì đẩy bản vỡ 100% JSON lên production chắc chắn gây sập luồng tự động hóa).
    4. **Break-glass có thời hạn (TTL) & hậu kiểm:** Mỗi lần override tự động bật cảnh báo mức cao trên dashboard giám sát, giới hạn qua canary tỉ lệ nhỏ trước, có TTL (ví dụ sau 2 giờ phải có PR chuẩn PASS gate hoặc hệ thống tự rollback), và bắt buộc viết post-mortem gắn với ticket `INC-2601`.
- **Rollback:**
  - Lệnh thực hiện:
    ```powershell
    python src/run.py rollback --to-version 2 --reason "Phat hien regression nghiem trong tren production: max_tokens=40 cat cut JSON output (finish_reason=length)" --ticket INC-2601
    ```
  - Thời gian thực hiện đo thực tế: **`3.066 giây`** (`3066 ms`, đã bao gồm cả round-trip mạng cập nhật nhãn `production` trên Langfuse Cloud; riêng thao tác cập nhật `release/registry.json` và ghi `release/audit_log.jsonl` trên máy chỉ tốn vài mili-giây).
  - **Vì sao nhanh hơn rollback code:** Vì `v2` (`sha256:23e932bc092c6014`) đã được đóng gói thành config bundle bất biến lưu sẵn trong registry. Rollback chỉ là **dời nguyên tử con trỏ/nhãn `production` từ `3` về `2`** (không chạy lại eval, không cần `git revert`, không chờ CI build lại container image hay redeploy ứng dụng).
- **Phòng ngừa — Thay đổi đề xuất cho policy và quy trình:**
  1. **Về lint cấu hình & CI:** Bổ sung bước static schema/config lint trước khi chạy eval: cấm `max_tokens < 128` cho các tác vụ trả về structured JSON có trường `summary`, và cảnh báo ngay trong CI nếu xuất hiện bất kỳ item nào có `finish_reason == "length"`.
  2. **Về policy `gate-v2`:** Tách `json_valid_rate_min` và `tool_error_rate_max` thành nhóm `non_overridable_checks` để ngay cả `--override emergency-promotion-v1` cũng không thể đẩy một bundle có `json_valid_rate = 0.0` lên 100% traffic production.
  3. **Về quy trình phát hành:** Cấm đẩy thay đổi tham số trực tiếp lên 100% traffic sau 22h tối nếu không phải khắc phục sự cố P1 đang diễn ra; mọi override bắt buộc đi qua canary 5% (kết hợp StickyRouter ở B1) và tự động `abort()` khi `json_valid_rate` thực tế tụt dưới `95%`.
- **Link PR có check `eval-gate` đỏ (nhánh `cp5-hotfix`, không merge):**
  - PR #2: https://github.com/ThinhTran-codee/K5-Track2-DAY26-TranVietThinh-2A202603661-LLMOps-AgentOps-Release-Observability/pull/2 *(ảnh chụp check đỏ: [`submission/evidence/cp5-pr-red.png`](../../submission/evidence/cp5-pr-red.png))*

---

## 7. Bonus

### 7.1. B1 — Canary giữ nguyên bundle theo session (`src/lab/canary.py` & `tests/test_my_canary.py`)

- **Các unit test tự viết trong [`tests/test_my_canary.py`](../../tests/test_my_canary.py) (4 test, đều pass với `pytest -q`):**
  1. `test_ramp_up_never_moves_open_sessions`: Gán cohort cho 400 session ở mức canary `5%`, sau đó tăng dần tỉ lệ lên `25%` rồi `50%` qua nhiều lượt hội thoại liên tiếp; kiểm tra **không một session đang mở nào bị đổi cohort giữa chừng** (nếu `assign()` chỉ tính lại `bucket(session_id) < canary_percent` ở mỗi lượt mà không lưu bảng `assignments`, các session có `5 <= bucket < 50` sẽ lập tức nhảy từ `stable` sang `canary` và làm fail test này).
  2. `test_new_sessions_follow_current_percent`: Kiểm tra các session hoàn toàn mới mở ở mức `50%` được phân bổ đúng theo `bucket(session_id) < 50` với tỉ lệ thực nghiệm nằm đúng khoảng kỳ vọng.
  3. `test_abort_drains_canary_and_routes_new_sessions_to_stable`: Kiểm tra khi `abort()`, `canary_percent` về `0`, hàm trả về đúng danh sách đã sắp xếp các `session_id` đang ở `canary` để drain có kiểm soát, các session cũ vẫn giữ nguyên cohort đến khi đóng ticket (không cắt ngang hội thoại), còn mọi session mới đều đi `stable` kể cả khi có ai gọi lại `set_percent(100)`.
  4. `test_end_session_releases_assignment`: Kiểm tra sau khi ticket đóng (`end_session`), bộ nhớ assignment được giải phóng đúng.
- **Vì sao hash ổn định theo `session_id` (`bucket(session_id)`) vẫn chưa đủ nếu mỗi lượt lại đánh giá theo tỉ lệ hiện tại?**
  - Hàm `bucket(session_id)` luôn cho một con số cố định trong `0..99` (ví dụ ticket `TCK-0042` có `bucket = 12`), nhưng trong quá trình rollout canary thực tế, **`canary_percent` thay đổi theo thời gian** (`5% → 25% → 50%` hoặc `abort → 0%`).
  - Ở lượt chat thứ nhất của `TCK-0042` (lúc `canary_percent = 5`), phép so `12 < 5` là `False` nên khách hàng đang được phục vụ bởi bundle **`stable`**. Hai phút sau, đội vận hành nâng `canary_percent` lên `25`; ở lượt chat thứ hai của chính ticket `TCK-0042`, nếu router đánh giá lại `12 < 25` (`True`) thay vì tra lại quyết định đã chốt ở lượt đầu, ticket đang mở sẽ **bị tráo sang bundle `canary` ngay giữa cuộc hội thoại** — gây đứt gãy ngữ cảnh/format prompt/tool schema và làm nhiễm chéo dữ liệu đo lường giữa hai nhóm A/B. Do đó bắt buộc phải **chốt và lưu `assignments[session_id]` ngay ở lượt đầu tiên** của session.

### 7.2. B2 — Drift đầu vào (`src/lab/drift.py`)

Log lệnh `drift` và `eval --dataset peak`: [`submission/evidence/b2-drift.txt`](../../submission/evidence/b2-drift.txt); report eval tập cao điểm: [`submission/reports/eval-v2-peak-23e932bc.json`](../../submission/reports/eval-v2-peak-23e932bc.json).

- **Phân phối category và chỉ số PSI giữa bộ ticket thường (`ds-bb9d6afdb3`) và dữ liệu mùa cao điểm:**

| Category | Tập thường của `2A202603661` (`expected`) | Tập mùa cao điểm (`actual`) | Nhận xét dịch chuyển |
|---|---:|---:|---|
| `giao_tre` | `40.0%` | **`57.5%`** | Tăng mạnh (+17.5 điểm %) do quá tải vận chuyển dịp lễ |
| `hang_hong` | `35.0%` | **`5.0%`** | Giảm mạnh (-30.0 điểm %) về tỉ trọng tương đối |
| `sai_dia_chi` | `20.0%` | `17.5%` | Giảm nhẹ (-2.5 điểm %) |
| `hoan_tien` | `0.0%` | **`10.0%`** | Xuất hiện mới đáng kể (từ 0% lên 10%, đóng góp lớn vào PSI) |
| `khac` | `5.0%` | `10.0%` | Tăng gấp đôi (+5.0 điểm %) |

  - Kết quả đo: **`PSI = 1.3754` → mức cảnh báo `drift`** (vượt rất xa ngưỡng `0.2`).
- **Ảnh hưởng của drift tới metric production dù bundle `v2` (`sha256:23e932bc092c6014`) hoàn toàn không đổi:**
  - Khi giữ nguyên chính xác bundle `v2` đang chạy production nhưng đánh giá trên tập mùa cao điểm (`ds-ec88da8b92`):
    - **`score` giảm `5.0` điểm %:** từ `91.7%` xuống **`86.7%`** (`category_acc` giảm `90.0% -> 85.0%` như ở trace `470b8b37031fb95f96437bb1ee48f17d` của `P016`; `escalate_acc` giảm `95.0% -> 85.0%` như ở trace `97b32c759ebe51eb8522cbb8e659722e` của `P011`; `priority_acc` giữ `90.0%`).
    - **`json_valid_rate` giảm từ `100.0%` xuống `90.0%`** (2 ticket `P012` — trace `bfebd7f86ec7fc19ddd490af00a69f80` và `P015` — trace `5572bc3b618dd6427e388d7b7940164f` rơi vào đuôi lỗi cú pháp JSON, kéo `json_valid_rate` xuống dưới cả ngưỡng `0.95` của policy!).
  - Bài học quan trọng: **Metric trên production có thể tụt mạnh dù không ai deploy code hay đổi bundle.** Nếu chỉ nhìn biểu đồ `score` hoặc `json_valid_rate` tụt rồi vội vàng rollback bundle thì hoàn toàn vô ích vì nguyên nhân nằm ở dịch chuyển phân phối đầu vào (data drift) và tập eval thường ngày của `2A202603661` chưa có mẫu `hoan_tien` (`0.0%`).
- **Chiến lược đặt ngưỡng cảnh báo để không báo động giả (false alarm):**
  1. **Yêu cầu cỡ mẫu tối thiểu cho cửa sổ tính PSI (`N >= 200` ticket/cửa sổ):** Với mẫu quá nhỏ (ví dụ `n = 20`), một category vốn có `0%` như `hoan_tien` (`e_k = eps = 1e-4`) chỉ cần xuất hiện 2 ticket (`10%`) đã thổi phồng hạng tử `(0.10 - 0.0001) * ln(0.10 / 0.0001) ≈ 0.69` vào PSI. Gom theo cửa sổ trượt tối thiểu 200–500 ticket (hoặc dùng Laplace smoothing `eps = 0.01` khi giám sát cửa sổ nhỏ) sẽ triệt tiêu nhiễu ngẫu nhiên.
  2. **Cảnh báo đa tầng có điều kiện duy trì (sustained window):**
     - `PSI < 0.10`: `stable` — không cảnh báo.
     - `0.10 <= PSI <= 0.20`: `watch` — chỉ ghi log dashboard, chưa bắn alert khẩn.
     - `PSI > 0.20` **duy trì liên tiếp trong >= 2 cửa sổ thời gian** (ví dụ 2 giờ liền): phát cảnh báo `input-drift` mức Warning; chỉ nâng lên mức Critical/Paging nếu `PSI > 0.20` **đi kèm** suy giảm chỉ số vận hành online (`json_valid_rate < 0.97`, `tool_error_rate > 0.03`, hoặc tỉ lệ human-escalation/thumbs-down tăng đột biến) → hành động xử lý là thu thập mẫu mới từ vùng drift (như nhóm `hoan_tien`) bổ sung vào bộ golden eval dataset và tinh chỉnh bản `v4`.

---

## 8. Khó khăn và cách xử lý

1. **Nhầm lẫn giữa Langfuse Gateway Key và Project API Keys ở CP0:**
   - *Hiện tượng:* Trên giao diện Langfuse Cloud mới có mục tạo **Gateway key** chỉ trả về một khóa `sk-lf-...` kèm biến `LANGFUSE_GATEWAY_HOST`, không khớp với cặp `LANGFUSE_PUBLIC_KEY` + `LANGFUSE_SECRET_KEY` mà SDK `langfuse` trong lab yêu cầu.
   - *Cách xử lý:* Vào đúng **Project Settings → API Keys → Create new API keys** để lấy đủ bộ 3 biến `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` và `LANGFUSE_BASE_URL=https://cloud.langfuse.com`, kiểm tra xác thực bằng `langfuse.auth_check() == True` và thu hồi khóa Gateway không dùng tới.
2. **Lỗi quota `429 RESOURCE_EXHAUSTED` và `503 UNAVAILABLE` trên Gemini Free Tier ở CP1:**
   - *Log lỗi (đã che key):*
     ```text
     google.adk.models.google_llm._ResourceExhaustedError: 429 RESOURCE_EXHAUSTED.
     Quota exceeded for metric: generativelanguage.googleapis.com/generate_content_free_tier_requests,
     limit: 5, model: gemini-3.6-flash (GenerateRequestsPerMinutePerProjectPerModel-FreeTier)
     ```
     Khi thử đổi sang `gemini-2.5-flash-lite` thì gặp `404 NOT_FOUND` do Google AI Studio đã ngưng cấp model 2.5-lite cho tài khoản mới; còn `gemini-3.5-flash-lite` gặp 1 lần `503 UNAVAILABLE` tạm thời do tải cao.
   - *Nguyên nhân:* `part1_adk_tracing.py` chạy liên tiếp 4 ví dụ (tổng cộng 8 lời gọi `generate_content` gồm cả vòng gọi tool `say_hello` và pipeline 2 agent) trong ~15 giây, vượt quá giới hạn 5 requests/phút của `gemini-3.5-flash` ở Free Tier.
   - *Cách xử lý:* Đổi `GEMINI_MODEL=gemini-3.5-flash-lite` trong `.env` (theo đúng gợi ý trong `.env.example` và khuyến nghị của Google AI Studio) và chạy lại sau khi hết đợt spike `503` — toàn bộ 4 ví dụ hoàn tất trong 15 giây, đẩy đủ 4 trace và score lên Langfuse.

---

## 9. Tự đánh giá

- **Điểm tự chấm theo `RUBRIC.md`:**
  - **C1 — Trace agent ADK (CP1):** `10 / 10` (hoàn thành TODO 2–7, đủ 4 trace đúng cấu trúc span/tag/metadata/score, giải thích rõ cơ chế OTel `ContextVar` của `run_async()` kèm dẫn chứng trace thực tế).
  - **C2 — Release unit và baseline (CP2):** `15 / 15` (`compute_digest` chuẩn hóa bất biến thứ tự key lồng nhau, đăng ký v1, xác định đúng field yếu nhất `priority = 60.0%` kèm các trace cụ thể, kiểm chứng tính bất biến khi thử sửa `v1.yaml`).
  - **C3 — Eval gate (CP3):** `25 / 25` (`decide` kiểm tra đầy đủ luật thiếu bằng chứng cho cả baseline & candidate trước 5 check chất lượng, có đủ thí nghiệm `INCONCLUSIVE` và `FAIL` với `scratch/v1-temp.yaml`, phân tích rõ bản chất `INCONCLUSIVE` vs `FAIL` và ngưỡng tương đối `score_drop`).
  - **C4 — Candidate và phát hành (CP4):** `20 / 20` (`decide_and_record` kiểm tra chặt điều kiện override trước khi ghi, thiết kế `v2.yaml` nâng `priority_acc` từ `60.0% -> 90.0%` và `score` từ `75.0% -> 91.7%` trên `logix-mini`, đủ audit `paused` + `promoted`, PR check xanh và đối chiếu trace v1 vs v2 trên cùng ticket).
  - **C5 — Sự cố hotfix (CP5):** `20 / 20` (sinh đúng `v3-hotfix.yaml` theo MSSV, PR check đỏ, đủ chuỗi `blocked` → `override-promoted` → `eval` → `rolled-back` về v2, truy vết rõ lỗi `max_tokens = 40` gây `finish_reason = "length"` qua diff + gate + trace).
  - **C6 — Báo cáo và nộp bài:** `10 / 10` (đúng cấu trúc tên repo & tên file báo cáo, mọi report JSON sinh nguyên bản từ CLI có `traced = true` và chạy lại khớp 100%, không lộ secret).
  - **Tổng điểm chính dự kiến:** **`100 / 100`**
  - **Bonus (B1 + B2):** **`10 / 10`** (`B1: 5/5` với `StickyRouter` + 4 unit test kiểm tra không đổi bundle giữa session và drain khi abort; `B2: 5/5` với `psi`, phân tích `PSI = 1.3754` và hiện tượng tụt metric `91.7% -> 86.7%` dù không đổi bundle kèm chiến lược chống báo động giả).
- **Điều học được nhiều nhất:**
  - Trong hệ thống LLM/Agent, một thay đổi tưởng như vô hại và "hợp lý về mặt tài chính" như giảm `max_tokens` xuống `40` lại có thể đánh sập 100% luồng JSON ở tầng tích hợp. Việc gom toàn bộ `model + params + prompt + tools` thành một **config bundle bất biến có digest**, gắn `version` vào từng trace OTel/Langfuse, chặn tự động bằng **eval gate (phân biệt rạch ròi `INCONCLUSIVE` với `PASS`/`FAIL`)** và tách **nhãn `production` di động** giúp đội vận hành vừa truy ra nguyên nhân gốc chỉ trong vài phút, vừa rollback an toàn trong vài giây mà không cần deploy lại code.

---

## 10. Tài liệu tham khảo

- **Tài liệu đã dùng:**
  1. Slide bài giảng Day26 — *LLMOps & AgentOps: Release Management, Eval-Gated CI/CD, Promotion Policy & Observability* (§1–§5) và tài liệu hướng dẫn trong repo (`README.md`, `RULES.md`, `CHECKPOINTS.md`, `RUBRIC.md`, `SUBMISSION.md`).
  2. Langfuse Cookbook — *Observability for Google ADK* (`openinference-instrumentation-google-adk`, `propagate_attributes`, `create_score`) và tài liệu Langfuse Python SDK v4.
  3. Tài liệu Google ADK Python (`google.adk.agents.Agent`, `google.adk.workflow.Workflow`, `Runner.run_async`) & Google AI Studio Rate Limits.
- **Công cụ AI đã dùng:**
  - Sử dụng trợ lý AI coding (Antigravity — Claude / Gemini) để hỗ trợ đọc hiểu cấu trúc codebase, gợi ý triển khai các hàm TODO theo docstring (`compute_digest`, `decide`, `decide_and_record`, `StickyRouter`, `psi`, `part1_adk_tracing.py`), viết unit test cho `StickyRouter` và kiểm tra tính nhất quán khi chạy lại các report. Toàn bộ lệnh thực nghiệm, kết nối API Langfuse/Gemini, kiểm chứng trace ID, số liệu metric và nội dung phân tích sự cố thuộc về bộ dữ liệu riêng của MSSV `2A202603661`.
