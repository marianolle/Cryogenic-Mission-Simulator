"""Local single-player campaign save. No accounts, pickles or remote storage."""
import json
import math
import os
from pathlib import Path
import tempfile

def save_path():
    return Path(os.environ.get("CRYOGENIC_SAVE_PATH",str(Path.home()/".cryogenic_mission_simulator"/"campaign.json"))).expanduser()

def clean_records(records):
    if not isinstance(records,dict):return {}
    result={}
    for name,r in records.items():
        if not isinstance(name,str) or len(name)>200 or not isinstance(r,dict):continue
        score=r.get("value",0)
        if isinstance(score,bool) or not isinstance(score,(int,float)) or not math.isfinite(score):continue
        if not isinstance(r.get("success"),bool):continue
        awards=r.get("awards",[])
        result[name]={"success":r["success"],"value":float(score),"detail":str(r.get("detail",""))[:300],
                      "awards":[a[:150] for a in awards[:20] if isinstance(a,str)] if isinstance(awards,list) else []}
    return result

def read_progress(path=None):
    p=Path(path or save_path())
    try:
        with p.open(encoding="utf-8") as f: raw=json.load(f)
        if not isinstance(raw,dict) or raw.get("version")!=1:raise ValueError("Unsupported save format")
        return clean_records(raw.get("records")),None
    except FileNotFoundError:return {},None
    except (OSError,ValueError,TypeError) as error:return {},f"Campaign save could not be read: {error}"

def write_progress(records,path=None):
    """Atomic replacement; merge best previously stored outcomes."""
    p=Path(path or save_path())
    old,error=read_progress(p)
    if error:return error  # preserve an unreadable save rather than overwriting it
    for name,r in clean_records(records).items():
        prev=old.get(name)
        if prev is None or (r["success"],r["value"])>(prev["success"],prev["value"]):old[name]=r
        if prev and prev["success"] and r["success"]:
            old[name]["awards"]=list(dict.fromkeys(prev["awards"]+r["awards"]))
    tmp=None
    try:
        p.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=p.parent,delete=False) as f:
            tmp=Path(f.name);json.dump({"version":1,"records":old},f,indent=2,allow_nan=False)
        os.replace(tmp,p)
        return None
    except (OSError,ValueError) as error:return f"Campaign save could not be written: {error}"
    finally:
        if tmp and tmp.exists():
            try: tmp.unlink()
            except OSError: pass
