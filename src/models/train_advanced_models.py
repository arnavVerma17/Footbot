import json
import joblib
import numpy as np
import pandas as pd
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score,precision_score,recall_score,f1_score,log_loss
from xgboost import XGBClassifier
from src.settings import CONFIG, SPLITS, ARTIFACTS
from src.features.prematch import FEATURE_NAMES

TARGET = {"A":0,"D":1,"H":2}
SEED=42

def load_data():
    return tuple(pd.read_csv(SPLITS/f"{name}.csv") for name in ("train","validation","test"))

def prepare_data(train,validation,test):
    return tuple((part.loc[:,FEATURE_NAMES],part.result.map(TARGET)) for part in (train,validation,test))

def metrics(y,p):
    pred = np.argmax(p,axis=1)
    return dict(accuracy=float(accuracy_score(y,pred)),precision=float(precision_score(y,pred,average="macro",zero_division=0)),recall=float(recall_score(y,pred,average="macro",zero_division=0)),f1=float(f1_score(y,pred,average="macro",zero_division=0)),log_loss=float(log_loss(y,p,labels=[0,1,2])),brier_score=float(np.mean(np.sum((p-np.eye(3)[y])**2,axis=1))))

def build_models():
    cfg=CONFIG["models"]
    return {
        "Logistic Regression":Pipeline([("imputer",SimpleImputer(strategy="median")),("scaler",StandardScaler()),("model",LogisticRegression(**cfg["logistic_regression"],random_state=SEED))]),
        "Random Forest":Pipeline([("imputer",SimpleImputer(strategy="median")),("model",RandomForestClassifier(**cfg["random_forest"],random_state=SEED,n_jobs=2))]),
        "XGBoost":Pipeline([("imputer",SimpleImputer(strategy="median")),("model",XGBClassifier(**cfg["xgboost"],objective="multi:softprob",eval_metric="mlogloss",random_state=SEED,n_jobs=2))]),
    }

def main():
    (X,y),(Xv,yv),(Xt,yt)=prepare_data(*load_data())
    ARTIFACTS.mkdir(parents=True,exist_ok=True)
    models=build_models()
    results=[]
    for name,model in models.items():
        model.fit(X,y)
        v,t=metrics(yv,model.predict_proba(Xv)),metrics(yt,model.predict_proba(Xt))
        row={"model":name,**v,"validation":v,"test":t}
        results.append(row)
        key=name.lower().replace(" ","_")
        joblib.dump(model,ARTIFACTS/f"{key}_model.joblib")
        print(f"{name}: validation {v['accuracy']:.3%}, test {t['accuracy']:.3%}, test log loss {t['log_loss']:.4f}",flush=True)
    (ARTIFACTS/"model_metrics.json").write_text(json.dumps(results,indent=2))
    (ARTIFACTS/"manifest.json").write_text(json.dumps({"schema_version":1,"feature_names":list(FEATURE_NAMES),"classes":TARGET,"train_rows":len(X),"validation_rows":len(Xv),"test_rows":len(Xt)},indent=2))
    return results

if __name__ == "__main__":
    main()
