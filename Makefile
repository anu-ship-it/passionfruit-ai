# Uses GNU make's RECIPEPREFIX so recipes start with ">" instead of a tab.
.RECIPEPREFIX = >
PY ?= python

.PHONY: pull split t3 t4 eval test check snapshot cost dashboard brief private-prep all clean-cache

pull:        # dump all tables from the DB to data/*.parquet (needs DATABASE_URL)
> $(PY) -m src.db

split:       # fixed tune/holdout split of labelled ids -> eval/split.json
> $(PY) -m eval.split

t3:          # Task 3 -> out/t3_asks.csv, out/t3_commitments.csv
> $(PY) -m src.t3.asks
> $(PY) -m src.t3.calls

t4:          # Task 4 -> out/t4_reports.csv, out/t4_issues.csv
> $(PY) -m src.t4.run

eval:        # score against train_labels (holdout by default)
> $(PY) -m unittest eval.test_eval_t3
> $(PY) -m eval.eval_t3
> $(PY) -m eval.eval_t3_calls
> $(PY) -m eval.eval_t4
> $(PY) -m eval.check_outputs

check:       # validate schemas, IDs, dates, counts, MRR and ranking in output CSVs
> $(PY) -m eval.check_outputs

snapshot:    # precompute aggregate metrics and usage for hosted dashboard builds
> $(PY) scripts/generate_dashboard_snapshot.py

cost:        # token + dollar totals from logs/llm_usage.jsonl
> $(PY) -m src.llm

dashboard:   # open the interactive read-only dashboard
> $(PY) -m streamlit run src/dashboard.py

brief:       # generate the presentation-ready PDF handout
> $(PY) scripts/generate_brief.py

private-prep: # generate a candid, private founder interview preparation PDF
> $(PY) scripts/generate_interview_prep.py

clean-cache: # run this before a run you want to cost (cache hits are free and unlogged)
> rm -rf cache logs/llm_usage.jsonl

all: pull split t3 t4 eval snapshot cost
