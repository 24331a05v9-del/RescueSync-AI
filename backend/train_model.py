"""Train a demo Random Forest on simulator labels, never for real emergency decisions."""
from pathlib import Path
import json
import joblib
import pandas as pd
import numpy as np
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error,accuracy_score,confusion_matrix

ROOT=Path(__file__).resolve().parent
# Use four engine-compatible fields. The additional contextual fields are available
# for later integration; they aren't required by this baseline model.
FEATURES=["severity","people_affected","time_sensitivity","waiting_minutes"]
TARGET="urgency_score_target"
def priority(scores):
    return np.select([scores>=80,scores>=60,scores>=40],["Critical","High","Medium"],default="Low")
def main():
    data={k:pd.read_csv(ROOT/"data"/(k+"_incidents.csv")) for k in ["train","validation","test"]}
    model=RandomForestRegressor(n_estimators=100,max_depth=12,min_samples_leaf=5,random_state=42,n_jobs=2)
    model.fit(data["train"][FEATURES],data["train"][TARGET])
    result={"purpose":"Evaluation against synthetic simulator targets only; not real-world performance","features":FEATURES,"splits":{}}
    for k in ["validation","test"]:
        d=data[k]; p=model.predict(d[FEATURES])
        result["splits"][k]={"rows":len(d),"mean_absolute_error":round(float(mean_absolute_error(d[TARGET],p)),3),"priority_accuracy":round(float(accuracy_score(d.priority_target,priority(p))),3),"confusion_matrix_label_order":["Low","Medium","High","Critical"],"confusion_matrix":confusion_matrix(d.priority_target,priority(p),labels=["Low","Medium","High","Critical"]).tolist()}
    (ROOT/"evaluation.json").write_text(json.dumps(result,indent=2)+"\n")
    joblib.dump({"model":model,"features":FEATURES,"synthetic_only":True},ROOT/"random_forest_demo.joblib",compress=3)
    print(json.dumps(result,indent=2))
if __name__=="__main__":main()
