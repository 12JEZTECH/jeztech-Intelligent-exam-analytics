"""Opt-in, template-only WhatsApp report notifications. No marks in messages."""
import os,re,json,urllib.request
from datetime import datetime,timezone
from .main import app,Base,engine,dbdep,roles,Depends,HTTPException,Session,Mapped,mapped_column,String,JSON,Learner,Exam,School,BaseModel,Field
from sqlalchemy import UniqueConstraint
class Consent(Base):
    __tablename__="jz_whatsapp_consent"
    school_id:Mapped[str]=mapped_column(String(36),primary_key=True)
    learner_id:Mapped[str]=mapped_column(String(36),primary_key=True)
    details:Mapped[dict]=mapped_column(JSON)
class Dispatch(Base):
    __tablename__="jz_whatsapp_dispatch"
    school_id:Mapped[str]=mapped_column(String(36),primary_key=True)
    learner_id:Mapped[str]=mapped_column(String(36),primary_key=True)
    exam_id:Mapped[str]=mapped_column(String(36),primary_key=True)
    details:Mapped[dict]=mapped_column(JSON)
Base.metadata.create_all(engine)
admin=roles("SCHOOL_ADMIN")
def now():return datetime.now(timezone.utc).isoformat()
def learner(d,u,lid):
    l=d.query(Learner).filter_by(school_id=u.school_id,id=lid).first()
    if not l:raise HTTPException(404,"Learner not found")
    return l
def phone(l):
    p=re.sub(r"[\s()-]","",l.guardian_phone or "")
    if re.fullmatch(r"0[17]\d{8}",p):p="+254"+p[1:]
    if not re.fullmatch(r"\+[1-9]\d{7,14}",p):raise HTTPException(422,"Valid guardian phone required")
    return p
class OptIn(BaseModel):
    granted:bool
    evidence:str=Field(min_length=5,max_length=500)
@app.put("/api/v1/whatsapp/consent/{lid}")
def consent(lid:str,x:OptIn,d:Session=Depends(dbdep),u=Depends(admin)):
    l=learner(d,u,lid)
    old=d.get(Consent,(u.school_id,lid))
    previous=old.details.get("history",[]) if old else []
    entry={"granted":x.granted,"phone":phone(l) if x.granted else None,"evidence":x.evidence,"actor":u.id,"at":now()}
    d.merge(Consent(school_id=u.school_id,learner_id=lid,details={**entry,"history":previous+[entry]}));d.commit()
    return {"saved":True,"granted":x.granted}
def config():
    keys=["WHATSAPP_PHONE_NUMBER_ID","WHATSAPP_BUSINESS_ACCOUNT_ID","WHATSAPP_ACCESS_TOKEN","WHATSAPP_GRAPH_VERSION","WHATSAPP_REPORT_TEMPLATE"]
    return {k:os.getenv(k,"") for k in keys}
@app.get("/api/v1/whatsapp/status")
def status(u=Depends(admin)):
    c=config()
    return {"sender":"+254713539260","configured":all(c.values()),"missing":[k for k,v in c.items() if not v]}
@app.post("/api/v1/whatsapp/report/{eid}/{lid}")
def send(eid:str,lid:str,d:Session=Depends(dbdep),u=Depends(admin)):
    l=learner(d,u,lid);p=phone(l)
    e=d.query(Exam).filter_by(school_id=u.school_id,id=eid,status="PUBLISHED").first()
    if not e:raise HTTPException(409,"Published examination required")
    from .analytics import SubjectMark
    if not d.query(SubjectMark).filter_by(school_id=u.school_id,exam_id=eid,learner_id=lid,status="ASSESSED").first():raise HTTPException(409,"No assessed results")
    c=d.query(Consent).filter_by(school_id=u.school_id,learner_id=lid).with_for_update().first()
    if not c or not c.details.get("granted") or c.details.get("phone")!=p:raise HTTPException(403,"Current guardian consent required")
    cfg=config()
    if not all(cfg.values()) or not re.fullmatch(r"v\d+\.\d+",cfg["WHATSAPP_GRAPH_VERSION"]) or not cfg["WHATSAPP_PHONE_NUMBER_ID"].isdigit():raise HTTPException(503,"WhatsApp configuration incomplete")
    if d.get(Dispatch,(u.school_id,lid,eid)):raise HTTPException(409,"Notification already attempted; reconcile delivery before retry")
    row=Dispatch(school_id=u.school_id,learner_id=lid,exam_id=eid,details={"status":"SENDING","actor":u.id,"at":now()});d.add(row);d.commit()
    body={"messaging_product":"whatsapp","to":p[1:],"type":"template","template":{"name":cfg["WHATSAPP_REPORT_TEMPLATE"],"language":{"code":"en_US"}}}
    url="https://graph.facebook.com/"+cfg["WHATSAPP_GRAPH_VERSION"]+"/"+cfg["WHATSAPP_PHONE_NUMBER_ID"]+"/messages"
    try:
        req=urllib.request.Request(url,data=json.dumps(body).encode(),headers={"Authorization":"Bearer "+cfg["WHATSAPP_ACCESS_TOKEN"],"Content-Type":"application/json"},method="POST")
        with urllib.request.urlopen(req,timeout=15) as response:result=json.load(response)
        mid=result["messages"][0]["id"]
        row.details={**row.details,"status":"ACCEPTED","provider_id":mid};d.commit()
    except Exception:
        row.details={**row.details,"status":"UNKNOWN"};d.commit();raise HTTPException(502,"Delivery unconfirmed; administrator reconciliation required")
    return {"status":"ACCEPTED","provider_id":mid}
