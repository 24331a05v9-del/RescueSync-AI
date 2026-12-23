# RescueSync AI — synthetic ML training dataset

**Simulation only.** These are generated records, not real emergency calls, patient records, hospital records or clinically reviewed urgency labels. Vizag locality names anchor the demo; no real incidents or patient identifiers are present.

## Files
- data/all_incidents.csv: 10,000 unique simulated incidents.
- data/train_incidents.csv: 8,000 rows for fitting.
- data/validation_incidents.csv: 1,000 rows for assessing development performance.
- data/test_incidents.csv: 1,000 held-out rows for final evaluation.
- generate_data.py: reproducible simulator and stratified split.
- train_model.py: a four-feature Random Forest regressor training example, using only the training split for fitting.
- random_forest_demo.joblib: fitted demonstration model; load only trusted local model files and use the accompanying dependency versions.
- evaluation.json: validation/test metrics and confusion matrices.
- requirements.txt: versions used for this example.

All-incidents is the union of the three splits, not 10,000 extra rows. Never train using all-incidents and then report scores on those same rows.

## Data dictionary
| Column | Meaning |
|---|---|
| record_id | Unique synthetic record identifier, excluded from training |
| zone | Simulated incident locality, not a real report |
| incident_type | Simulated category |
| severity | Reported simulation severity, 0–100 |
| people_affected | Simulated count of affected people |
| time_sensitivity | Reported time sensitivity, 0–100 |
| waiting_minutes | Simulated time since report, 0–60 min |
| trapped_reported | Simulated 0/1 report field |
| scene_hazard_reported | Simulated 0/1 report field |
| access_obstructed | Simulated 0/1 field |
| simulated_critical_review_flag | Independent synthetic review flag; not clinically derived; should not be overridden by the ML score |
| urgency_score_target | Noisy synthetic target (0–100), based on a hidden simulation variable and nonlinear interactions, not the existing app's weighted formula |
| priority_target | Generated target category: Low 0–39, Medium 40–59, High 60–79, Critical 80–100 |
| source | Always synthetic_simulation |

## Run
Use Python with the versions in requirements.txt:
```
pip install -r requirements.txt
python train_model.py
```
Run generate_data.py to reproduce the CSVs if needed.

## Compatibility and limitations
The baseline model uses only severity, people_affected, time_sensitivity and waiting_minutes so that they can be mapped to the existing RescueSync engine's severity, people, sensitivity and clock-created values. Additional contextual fields are supplied for potential future experiments. Location and IDs are intentionally excluded from training.

This model is not wired into the existing JavaScript application. It would need explicit integration through a suitable service or model export. The existing adjustable scoring mode and protected critical review rules must remain separate. Model outputs are simulation recommendations only, not clinical or operational decisions. The held-out synthetic test achieved 68.1% priority accuracy, mean absolute score error 8.424, and 92/151 predicted-critical recall (~61% of synthetic critical cases). The model misses numerous synthetic critical cases; it must not be used as a standalone triage system. No real-world performance or generalization has been established. For deployment, obtain appropriately authorized expert-labeled data, validate with emergency professionals, preserve human approval, and independently verify safety constraints.
