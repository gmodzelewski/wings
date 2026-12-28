# Module 4 — Production-grade eval (datasets + judges)

**Time:** 20–25 minutes | **Role:** AI engineer  
**Where:** Same JupyterLab workbench as Modules 2 and 3 — notebook first  
**Follow-on (WINGS teaching):** not part of that 60-minute run-of-show. Act 3 already closed with “add judges before you promote.”

**Customer UI hour:** this UI **is** in the 60 minutes, pre-logged — [customer-ui-click-script.md](customer-ui-click-script.md). `math_golden` and `v2-judged` are required before anyone sits down.

## Know

Traces showed **what** the agent did. Act 3 showed a **toy** substring gate moved. This lab shows a **reviewable** gate: a registered golden dataset, a registered `Correctness` judge, LLM-as-judge scorers with rationales, and scores in the standalone MLflow Evaluation UI.

Four different MLflow objects — do not treat them as one:

| Object | How it gets there | Where you look |
|--------|-------------------|----------------|
| Agent system prompt | `register_prompt(name="wings-agent-v2")` | **Prompts** → `wings-agent-v2` |
| Golden dataset | `create_dataset` + `merge_records` | **Datasets** → `math_golden` |
| Built-in judge | `Correctness(...).register(name="correctness")` | **Judges** (or **Scorers**) → `correctness` |
| Guidelines judge | `Guidelines(...).register(name="numeric_and_clear")` | **Judges** → `numeric_and_clear` (shows guidelines) |
| Eval scores / rationales | `mlflow.genai.evaluate(scorers=…)` | **Evaluation** → run `v2-judged` |

`evaluate()` without `.register()` is enough for Evaluation columns. It is **not** enough for the Prompts or Judges catalogs. The `@scorer` substring check (`contains_expected`) cannot be registered — it stays on the `evaluate()` list only.

**Say this before you run cells:** The notebook **agent** uses `MAAS_MODEL` and **judges** use `JUDGE_*` from Secret `wings-judge-llm`. The installer currently sets both to `WINGS_MAAS_MODEL` (default **qwen38-27b**) through the local MaaS gateway. The workshop upstream is only on the `ExternalModel`; judges never call `maas.redhatworkshops.io` directly. Celebrate that scores now have **rationales** you can argue with. Hybrid scoring keeps `contains_expected` so a flaky judge row still has a cheap metric.

| Piece | What it is |
|-------|------------|
| Golden set | 8 calculator-only JSONL rows in git (`math_golden.jsonl`). First four are the Act 3 questions. |
| MLflow dataset | `create_dataset` + `merge_records` → **Datasets** tab, not a Python list |
| `contains_expected` | Same substring check as Act 3 (`expected_answer` in the output). Eval-only — cannot register. |
| `Correctness` | Built-in judge vs `expected_facts`. **Register** it so it appears under Judges / Scorers. |
| `Guidelines` (`numeric_and_clear`) | Judge: digits in the response; one clear arithmetic result. **Register** it so guidelines appear under Judges. |
| Judge model | `hosted_vllm:/<JUDGE_MODEL>` via LiteLLM + `HOSTED_VLLM_API_BASE` = in-cluster MaaS (`JUDGE_BASE_URL` from Secret `wings-judge-llm`, minted by `install.sh`). The installer sets the notebook agent and judges to the chosen MaaS model. Do **not** use `openai:/…` — that always calls api.openai.com. UI: **Gen AI Studio → Models as a Service** shows external model **gpt-oss-120b**. |
| Agent prompt | **v2 only** (precise math assistant; always use calculator). Register as `wings-agent-v2` in **Prompts**. |
| Experiment | `wings-agent-eval-prod` (Act 3 stays on `wings-agent-eval`) |

Do **not** use trace-based `make_judge(..., {{ trace }})` on stage. 3B already blows context on extra queries in Act 2.

**On stage:** walk SHOW cells even if vLLM is cold. Live-run `v2-judged` only if the model is warm; otherwise open a pre-logged Evaluation run.

## Show

### 1. Open the notebook

In JupyterLab: **`demo/notebooks/03_prod_eval_judges.ipynb`** (Module 4 judges).

Do **not** open `04_evalhub_garak.ipynb` — that is Act 5 (EvalHub/Garak) and prints `Job templates: …/evalhub/jobs`.

### 2. Stop at each SHOW comment (top to bottom)

The notebook inlines the eval code. Do **not** open `evaluate_agent_judges.py` on stage (that file is CLI only).

1. Env — injected `MLFLOW_*` and `JUDGE_*` injected through individual references to Secret `wings-judge-llm`. Experiment `wings-agent-eval-prod`.
2. **SHOW: golden JSONL** — 8 rows; `expected_answer` vs `expected_facts`.
3. **SHOW: register dataset** — `create_dataset` + `merge_records`, or drop existing rows and merge from git (never silent-reuse).
4. **SHOW: hybrid scorers** — substring + `Correctness` + `Guidelines`; print `hosted_vllm:/<JUDGE_MODEL>` and `HOSTED_VLLM_API_BASE` (MaaS, not the 3B predictor). **SHOW: register** — `register_prompt(wings-agent-v2)`, `correctness.register()`, `numeric_and_clear.register()`; print that `contains_expected` is eval-only. Re-running this cell is enough to fill Prompts + Judges (no 24-call eval).
5. **SHOW: `mlflow.genai.evaluate()`** — define `run_eval` (does not call the LLM yet).
6. Run **v2** (skip if `v2-judged` is already logged and the clock is tight).
7. Print the metrics table, then open the standalone MLflow UI.

### 3. Compare in MLflow UI

Use the **standalone** `/mlflow` UI (`mlflow_ui` in attributes), not the embedded Experiments view.

Workspace **my-first-model** → experiment **`wings-agent-eval-prod`**:

1. **Prompts** → `wings-agent-v2` — agent system prompt for the v2 eval run.
2. **Datasets** → `math_golden` — 8 records. This is the beat Act 3 cannot do (a named golden set).
3. **Judges** (or **Scorers**) → `correctness` and `numeric_and_clear`. Catalog entries from `.register()`, not from `evaluate()`. Built-in `correctness` may show a read-only template in the UI.
4. **Evaluation** → run `v2-judged` — per-example `contains_expected`, `Correctness`, `numeric_and_clear`.
5. Open a row where substring and judge **disagree**, or a Fail with rationale, and **read the judge text**. Scores and rationales live here, not on the Judges tab.

Eight rows × (1 agent + 2 judges) is about 24 LLM calls. Live numbers will vary with the selected model. The story is a **reviewable gate**, not a production SLO.

### 4. CLI alternative (same workbench terminal)

```bash
cd …/demo/agent-tracing
export MLFLOW_WORKSPACE=my-first-model
export MLFLOW_EXPERIMENT_NAME=wings-agent-eval-prod
python3 evaluate_agent_judges.py              # full eval
python3 evaluate_agent_judges.py --register-only   # Prompts + Judges only (fast pre-stage)
```

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| `ModuleNotFoundError: No module named 'langchain_core'` | Same as Act 2: run the **1b** `%pip install` cell first (`--extra-index-url https://pypi.org/simple`), then re-run the env cell. Venv is not on the PVC. |
| `Field required` / calculator `b` missing | Same as Act 2/3: `b` must be optional. Golden set includes sqrt(144). Re-run the hybrid-scorer cell. |
| `Workspace context is required` | `os.environ["MLFLOW_WORKSPACE"] = "my-first-model"` then re-run |
| Empty `MLFLOW_TRACKING_URI` | Stop/start the workbench; confirm `opendatahub.io/mlflow-instance=mlflow` |
| 100% trace errors / HTTP 401 `Key is blocked` | Inspect the failed trace and judge assessment errors. If the authenticated local MaaS catalog works but inference returns this provider error, ask the workshop provider administrator to unblock the upstream key, or replace `api-key` in Secret `wings-maas-upstream-api-key` with a valid workshop credential. Re-minting `JUDGE_API_KEY` does not repair a blocked provider credential. Then verify inference and rerun the evaluation. Existing failed traces remain historical failures; select the new run or time range. |
| Judge 401 / `api.openai.com` / `Incorrect API key provided: unused` | You used `openai:/…`. That provider is hosted OpenAI. Re-run the hybrid-scorer cell: print must be `hosted_vllm:/<JUDGE_MODEL>` and `HOSTED_VLLM_API_BASE` must be the MaaS `/v1` URL (Secret `wings-judge-llm`), not the in-cluster 3B predictor. Install `litellm` (`%pip install -r …requirements.txt`). Then re-run `v2-judged`. |
| Judge calls OpenAI / `gpt-4o-mini` | Same as 401: URI must be `hosted_vllm:/…`, not `openai:/…` and not the default gpt-4o-mini. |
| `JUDGE_API_KEY is missing` / env cell prints `JUDGE_MODEL=None` | Confirm the Secret contains a nonempty key. Then run `python3 scripts/configure_workbench_llm.py` from the installer checkout to restore the six individual `secretKeyRef` entries and wait for the updated workbench. Do not re-apply the empty Secret example. Secret value changes require a workbench restart, then rerun the env cell. |
| Judge JSON-parse / empty rationale | Try `JUDGE_MODEL=llama-scout-17b` (less reasoning-token wrapping than gpt-oss). Still compare `contains_expected` on that row. |
| `only one expected_response or expected_facts` | Correctness forbids both. Git JSONL has `expected_answer` + `expected_facts` only. Re-run the register cell so `math_golden` is **refreshed from git** (do not silent-reuse). Then re-run `v2-judged`. |
| Eval row errors / 3B context | Same as Act 2/3 — one tool per turn, `max_tokens` 256; skip remaining rows if needed |
| `create_dataset` already exists | Register cell drops existing rows and merges git. Do not skip that cell. |
| Prompts tab empty | Re-run the hybrid-scorer cell or `evaluate_agent_judges.py --register-only`. `register_prompt(name="wings-agent-v2")` is required; `evaluate()` does not create Prompt Registry entries. |
| Judges / Scorers tab empty, or **currently not available** | Two different issues. (1) Catalog is empty until `.register()` — re-run the hybrid-scorer cell; `evaluate()` does not create catalog entries. `contains_expected` stays eval-only; register `correctness` and `numeric_and_clear`. (2) Dashboard **Develop & train → Experiments** (embedded view) does not host Prompts, Judges, or Datasets. Use standalone `/mlflow`. |
| MLflow UI 504 | Open Evaluation in the browser; do not `search_traces` from the SDK |
| Cell 6 hangs > a few minutes; GPU idle | Not waiting on vLLM. MLflow 3.13 `evaluate()` default thread pool deadlocks while logging traces (`import` lock + Databricks/Spark probe). **Restart kernel** — Interrupt will not break it. Re-run from the env cell (the `run_eval` cell sets `MLFLOW_GENAI_EVAL_MAX_WORKERS=1`). Or skip live eval and open a pre-logged `v2-judged`. |
| vLLM cold / clock | Walk SHOW cells; open a pre-logged `v2-judged` run |

## Verification

- [ ] Agent and judge configuration was explained **before** the cells
- [ ] Golden JSONL and `expected_facts` were visible in the notebook
- [ ] Prompt `wings-agent-v2` exists in standalone `/mlflow` → Prompts
- [ ] Dataset `math_golden` exists in the MLflow Datasets tab
- [ ] Judges `correctness` and `numeric_and_clear` exist in standalone `/mlflow` → Judges (or Scorers)
- [ ] Run `v2-judged` exists in experiment `wings-agent-eval-prod` (live or pre-logged)
- [ ] A judge rationale (or substring/judge disagreement) was read in the Evaluation UI

## Learning outcomes

Registered agent prompt in the Prompt Registry; registered evaluation datasets; registered `Correctness` and `Guidelines` judges in the Judges catalog; hybrid deterministic + LLM-as-judge scorers; judge model on hosted MaaS; Evaluation UI rationales as a reviewable gate.

## References

- [03_prod_eval_judges.ipynb](../demo/notebooks/03_prod_eval_judges.ipynb) — stage path
- [evaluate_agent_judges.py](../demo/agent-tracing/evaluate_agent_judges.py) — CLI only
- [math_golden.jsonl](../demo/datasets/math_golden.jsonl) — golden set
- [MLflow LLM-as-a-Judge](https://mlflow.org/docs/latest/genai/eval-monitor/scorers/llm-judge/)
