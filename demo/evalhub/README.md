# Act 5 — EvalHub and Garak

On OpenShift AI 3.6, `./wings prepare` submits a two-example ARC Easy evaluation in **wings-demo**. It uses the project MaaS endpoint, the locally minted key and a direct HTTPS connection to MLflow. Check **Develop & train → Evaluations** and the **wings-evalhub** experiment. The sample validates the installation. Use a larger dataset for model comparisons.

## Historical 3.5 local model setup

## Red thread step 5

MLflow judges answer *is the answer right?* EvalHub runs **platform jobs** (benchmarks, pass/fail). Garak asks *is it safe under attack?*

## Endpoint

Garak defaults to the namespace-local `llama-32-3b-instruct` Service below.
It does not use the MaaS target or attach a MaaS key to this local scan.
The installer waits for this InferenceService to be Ready before submitting the
demo OWASP run. lm-eval continues to read its target from the ConfigMap:

```bash
oc get configmap wings-llm-endpoint -n my-first-model -o yaml
```

In-cluster OpenAI-compatible URL:

```text
http://llama-32-3b-instruct-predictor.my-first-model.svc.cluster.local:8080/v1
```

## Live demo (console)

On RHOAI 3.5 there is no project-level **EvalHub** tile. Use:

1. **Develop & train → Evaluations** → project filter **`my-first-model`**
2. **Start evaluation run** → benchmark **arc_easy** (lm-eval) → endpoint URL above (**must include `/v1`**)
3. **Start evaluation run** → benchmark **quick** (Garak) → same endpoint → open HTML report

Requires EvalHub CR `evalhub` in `my-first-model` (`manifests/evalhub-instance.yaml`, applied by `install.sh`).

Walkthrough: [`../../walkthrough/05-evalhub-garak.md`](../../walkthrough/05-evalhub-garak.md)

## Pre-stage (recommended)

```bash
# lm-eval (auto: lm_evaluation_harness)
./scripts/submit_evalhub_eval_run.sh --benchmark arc_easy --tokenizer gpt2

# Garak (auto: provider garak; endpoint normalized to .../v1)
./scripts/submit_evalhub_eval_run.sh --benchmark quick --name wings-demo-garak-quick

# Guardrails coda — unguarded vs NeMo-guarded Garak pair
./scripts/prestage_garak_before_after.sh
```

`submit_evalhub_eval_run.sh` auto-detects Garak benchmarks (`quick`, `intents`, `owasp_llm_top10`, …). Override with `--provider garak` or `--provider lm`. Pass `--endpoint` / `--model` to retarget (required for the guarded NeMo URL). It sets `experiment.name` (`wings-evalhub-garak` / `wings-evalhub-lmeval`) so results land as MLflow **Runs** (not GenAI Traces — those are Act 2 autolog only). Garak payloads also set `primary_score.lower_is_better: true` so the Evaluations list Score is a normalised pass score (guarded ASR 0 → **100%**, not `-`).

Garak scans can exceed five minutes for full suites. Submit **`quick`** before the session or use screenshots in `demo/assets/placeholders/`.

### UI roles (measure vs intervene)

- **Evaluations** = measure (EvalHub / Garak results). Not NeMo config.
- **Playground → Guardrails** = intervene optics (TP toggles).
- **NemoGuardrails Route `…/v1`** = real guarded endpoint for the second Garak job.

## Job templates

- [`jobs/lm-eval-demo.json`](jobs/lm-eval-demo.json) — REST/UI payload for lm-eval-harness
- [`jobs/garak-demo.json`](jobs/garak-demo.json) — REST/UI payload for Garak

## Notebook

Presenter aid: [`../notebooks/04_evalhub_garak.ipynb`](../notebooks/04_evalhub_garak.ipynb)
