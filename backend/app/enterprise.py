from datetime import datetime, timezone
from pydantic import BaseModel, Field
from sqlalchemy import String, Text
from .main import app, Base, engine, dbdep, roles, Depends, Session, Learner, Exam, HTTPException, Mapped, mapped_column, uid
from .analytics import SubjectMark
staff=roles("SCHOOL_ADMIN","TEACHER","DOS","PRINCIPAL")
class Intervention(Base):
    __tablename__="academic_interventions_v2"
    id:Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    school_id:Mapped[str]=mapped_column(String(36),index=True)
    learner_id:Mapped[str]=mapped_column(String(36))
    subject:Mapped[str]=mapped_column(String(120))
    plan:Mapped[str]=mapped_column(Text)
    status:Mapped[str]=mapped_column(String(20),default="OPEN")
    created_by:Mapped[str]=mapped_column(String(36))
    created_at:Mapped[str]=mapped_column(String(40))
Base.metadata.create_all(engine)
class InterventionIn(BaseModel):
    learner_id:str
    subject:str=Field(min_length=1,max_length=120)
    plan:str=Field(min_length=5,max_length=4000)
@app.post("/api/v2/interventions")
def create_intervention(x:InterventionIn,d:Session=Depends(dbdep),u=Depends(staff)):
    if not d.query(Learner).filter_by(id=x.learner_id,school_id=u.school_id).first():raise HTTPException(404,"Learner not found")
    row=Intervention(**x.model_dump(),school_id=u.school_id,created_by=u.id,created_at=datetime.now(timezone.utc).isoformat())
    d.add(row);d.commit();return {"id":row.id}
@app.get("/api/v2/interventions")
def list_interventions(d:Session=Depends(dbdep),u=Depends(staff)):
    return [{"id":x.id,"learner_id":x.learner_id,"subject":x.subject,"plan":x.plan,"status":x.status,"created_at":x.created_at} for x in d.query(Intervention).filter_by(school_id=u.school_id).order_by(Intervention.created_at.desc()).limit(500)]
class StatusIn(BaseModel):
    status:str
@app.patch("/api/v2/interventions/{iid}")
def change_status(iid:str,x:StatusIn,d:Session=Depends(dbdep),u=Depends(staff)):
    row=d.query(Intervention).filter_by(id=iid,school_id=u.school_id).first()
    if not row:raise HTTPException(404,"Intervention not found")
    if x.status not in ("OPEN","IN_PROGRESS","COMPLETED"):raise HTTPException(422,"Invalid status")
    row.status=x.status;d.commit();return {"status":row.status}
@app.get("/api/v2/performance/{eid}")
def performance(eid:str,baseline:str|None=None,d:Session=Depends(dbdep),u=Depends(staff)):
    for key in [eid,baseline]:
        if key and not d.query(Exam).filter_by(id=key,school_id=u.school_id).first():raise HTTPException(404,"Exam not found")
    names={x.id:x.first_name+" "+x.last_name for x in d.query(Learner).filter_by(school_id=u.school_id)}
    def marks(key):
        return {(m.learner_id,m.subject):100*m.score/m.maximum for m in d.query(SubjectMark).filter_by(school_id=u.school_id,exam_id=key,status="ASSESSED") if m.score is not None and m.maximum>0 and m.learner_id in names}
    current=marks(eid);old=marks(baseline) if baseline else {}
    champions={}
    for (lid,subject),pct in current.items():
        champions.setdefault(subject,[]).append({"learner_id":lid,"name":names[lid],"percentage":round(pct,2)})
    changes={}
    for (lid,subject),pct in current.items():
        if (lid,subject) in old:changes.setdefault(lid,[]).append(pct-old[lid,subject])
    return {"subjects":[{"subject":s,"champions":sorted(v,key=lambda x:-x["percentage"])[:3],"mean":round(sum(x["percentage"] for x in v)/len(v),2)} for s,v in sorted(champions.items())],"improvement":sorted([{"name":names[lid],"learner_id":lid,"change":round(sum(v)/len(v),2),"matched_subjects":len(v)} for lid,v in changes.items()],key=lambda x:-x["change"])}
