"""Reproduce the fully synthetic RescueSync AI benchmark; not a clinical dataset."""
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

OUT=Path(__file__).resolve().parent/"data"
OUT.mkdir(exist_ok=True)
rng=np.random.default_rng(20261223)
n=10000
zones=["MVP Colony","Gajuwaka","Madhurawada","Rushikonda","NAD Junction","Dwaraka Nagar","Arilova","Maddilapalem","RK Beach"]
types=["medical","road_collision","building_fire","water_rescue","public_safety","minor_injury","traffic_obstruction"]
itype=rng.choice(types,n,p=[.27,.22,.14,.08,.09,.13,.07])
# A hidden simulation variable drives correlated reports and labels. It is not a real medical state.
base=np.array([{"medical":.51,"road_collision":.52,"building_fire":.60,"water_rescue":.56,"public_safety":.34,"minor_injury":.18,"traffic_obstruction":.20}[x] for x in itype])
latent=np.clip(base+rng.normal(0,.23,n),0,1)
severity=np.clip(np.rint(100*latent+rng.normal(0,12,n)),0,100).astype(int)
sensitivity=np.clip(np.rint(100*(.8*latent+.1)+rng.normal(0,16,n)),0,100).astype(int)
people=np.clip(1+rng.poisson(np.array([{"medical":.3,"road_collision":2.2,"building_fire":5.0,"water_rescue":1.4,"public_safety":2.0,"minor_injury":.2,"traffic_obstruction":1.0}[x] for x in itype])*(.4+latent)),1,30)
wait=rng.integers(0,61,n)
trapped=(rng.random(n)<np.where(np.isin(itype,["road_collision","building_fire","water_rescue"]),.03+.4*latent,.01)).astype(int)
hazard=(rng.random(n)<np.where(np.isin(itype,["building_fire","water_rescue"]),.13+.55*latent,.025+.10*latent)).astype(int)
obstructed=(rng.random(n)<.10+.17*latent).astype(int)
# Simulator-generated targets use latent case difficulty, interactions and independent noise,
# not the app's 45/20/25/10 scoring formula or any actual triage guideline.
target=np.clip(np.rint(8+70*latent+12*latent**2+7*np.log1p(people-1)+8*trapped*latent+6*hazard*latent+5*obstructed*latent+5*np.sqrt(wait/60)+rng.normal(0,6,n)),0,100).astype(int)
priority=np.select([target>=80,target>=60,target>=40],["Critical","High","Medium"],default="Low")
critical_flag=((latent>.87)&(rng.random(n)<.7)).astype(int)
# Separate demo review flag; not an input to the fitted model and not a clinical trigger.
df=pd.DataFrame({"record_id":[f"SYN-{i:05d}" for i in range(1,n+1)],"zone":rng.choice(zones,n),"incident_type":itype,"severity":severity,"people_affected":people,"time_sensitivity":sensitivity,"waiting_minutes":wait,"trapped_reported":trapped,"scene_hazard_reported":hazard,"access_obstructed":obstructed,"simulated_critical_review_flag":critical_flag,"urgency_score_target":target,"priority_target":priority,"source":"synthetic_simulation"})
train,hold=train_test_split(df,test_size=.2,random_state=42,stratify=df.priority_target)
validation,test=train_test_split(hold,test_size=.5,random_state=42,stratify=hold.priority_target)
for name,frame in [("all_incidents",df),("train_incidents",train),("validation_incidents",validation),("test_incidents",test)]:
    frame.sort_values("record_id").to_csv(OUT/(name+".csv"),index=False)
assert df.record_id.is_unique and len(df)==n
assert set(train.record_id).isdisjoint(validation.record_id) and set(train.record_id).isdisjoint(test.record_id) and set(validation.record_id).isdisjoint(test.record_id)
print(df.priority_target.value_counts().to_dict())
print("Train / validation / test:",len(train),len(validation),len(test))
