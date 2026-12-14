from datetime import date
from pydantic import BaseModel, Field
from .main import app,dbdep,roles,Depends,HTTPException,Session,AcademicClass,Learner,Exam
from .academic_management import AcademicRecord,save
staff=roles("SCHOOL_ADMIN","DOS","PRINCIPAL","TEACHER")
admin=roles("SCHOOL_ADMIN","DOS","PRINCIPAL")
class Setup(BaseModel):
    class_id:str
    grade:str=Field(min_length=1,max_length=30)
    stream:str=Field("",max_length=50)
    teacher:str=Field("",max_length=100)
    year:int=Field(ge=2000,le=2100)
    term:int=Field(ge=1,le=3)
    series:str=Field(min_length=1,max_length=50)
    subject:str=Field(min_length=1,max_length=120)
    maximum:float=Field(gt=0,le=10000)
    opening:date|None=None
    closing:date|None=None
@app.get("/api/v2/quick-assessment/rosters")
def rosters(d:Session=Depends(dbdep),u=Depends(staff)):
    classes=d.query(AcademicClass).filter_by(school_id=u.school_id).all()
    learners={l.id:{"id":l.id,"admission":l.admission_number,"name":l.first_name+" "+l.last_name,"gender":l.gender} for l in d.query(Learner).filter_by(school_id=u.school_id)}
    allocations=d.query(AcademicRecord).filter_by(school_id=u.school_id,kind="allocation").all()
    return [{"id":c.id,"name":c.name,"curriculum":c.curriculum,"learners":[learners[a.payload["learner_id"]] for a in allocations if a.payload.get("class_id")==c.id and a.payload.get("learner_id") in learners]} for c in classes]
@app.put("/api/v2/quick-assessment/{eid}/setup")
def setup(eid:str,x:Setup,d:Session=Depends(dbdep),u=Depends(admin)):
    e=d.query(Exam).filter_by(id=eid,school_id=u.school_id).first()
    c=d.query(AcademicClass).filter_by(id=x.class_id,school_id=u.school_id).first()
    if not e or not c:raise HTTPException(404,"Exam or class not found")
    if e.status!="DRAFT":raise HTTPException(409,"Exam locked")
    if x.opening and x.closing and x.opening>x.closing:raise HTTPException(422,"Invalid dates")
    return save(d,u,"quick_setup",eid+":"+x.class_id,x.model_dump(mode="json"))
@app.get("/api/v2/quick-assessment/{eid}/setup")
def get_setup(eid:str,d:Session=Depends(dbdep),u=Depends(staff)):
    if not d.query(Exam).filter_by(id=eid,school_id=u.school_id).first():raise HTTPException(404,"Exam not found")
    return [r.payload for r in d.query(AcademicRecord).filter_by(school_id=u.school_id,kind="quick_setup") if r.key.startswith(eid+":")]
