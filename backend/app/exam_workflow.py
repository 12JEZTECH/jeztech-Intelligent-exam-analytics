from .main import app,Base,engine,dbdep,roles,Depends,HTTPException,Session,Mapped,mapped_column,String,JSON,uid,User,Learner,AcademicClass,Exam,SpeedTest,BaseModel,Field
from .academic_management import AcademicRecord
from .analytics import SubjectMark,exam_for
from sqlalchemy import UniqueConstraint
from datetime import datetime,timezone
import math
manager=roles("SCHOOL_ADMIN","DOS","PRINCIPAL")
staff=roles("SCHOOL_ADMIN","DOS","PRINCIPAL","TEACHER")
class Window(Base):
    __tablename__="jz_exam_windows"
    exam_id:Mapped[str]=mapped_column(String(36),primary_key=True)
    school_id:Mapped[str]=mapped_column(String(36),index=True)
    closes:Mapped[str]=mapped_column(String(40))
class Allocation(Base):
    __tablename__="jz_exam_allocations"
    __table_args__=(UniqueConstraint("school_id","exam_id","class_id","subject"),)
    id:Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    school_id:Mapped[str]=mapped_column(String(36),index=True)
    exam_id:Mapped[str]=mapped_column(String(36))
    class_id:Mapped[str]=mapped_column(String(36))
    teacher_id:Mapped[str]=mapped_column(String(36))
    subject:Mapped[str]=mapped_column(String(120))
    roster:Mapped[list]=mapped_column(JSON)
    state:Mapped[dict]=mapped_column(JSON,default=dict)
Base.metadata.create_all(engine)
def now():return datetime.now(timezone.utc)
def locked(w):return not w or now()>=datetime.fromisoformat(w.closes)
def window(d,u,eid):return d.query(Window).filter_by(school_id=u.school_id,exam_id=eid).with_for_update().first()
def allocation(d,u,aid):
    a=d.query(Allocation).filter_by(school_id=u.school_id,id=aid).with_for_update().first()
    if not a or (u.role=="TEACHER" and a.teacher_id!=u.id):raise HTTPException(404,"Allocation not found")
    return a
class Deadline(BaseModel):
    closes:datetime
class Assign(BaseModel):
    exam_id:str
    class_id:str
    teacher_id:str
    subject:str=Field(min_length=1,max_length=120)
@app.get("/api/v1/exam-workflow/options")
def options(d:Session=Depends(dbdep),u=Depends(manager)):
    return {"teachers":[{"id":x.id,"name":x.name} for x in d.query(User).filter_by(school_id=u.school_id,role="TEACHER")],"classes":[{"id":x.id,"name":x.name} for x in d.query(AcademicClass).filter_by(school_id=u.school_id)]}
@app.put("/api/v1/exam-workflow/window/{eid}")
def deadline(eid:str,x:Deadline,d:Session=Depends(dbdep),u=Depends(manager)):
    exam_for(d,u,eid)
    if x.closes.tzinfo is None or x.closes<=now():raise HTTPException(422,"Future timezone-aware deadline required")
    w=window(d,u,eid)
    if not w:w=Window(exam_id=eid,school_id=u.school_id);d.add(w)
    w.closes=x.closes.astimezone(timezone.utc).isoformat();d.commit();return {"saved":True}
@app.post("/api/v1/exam-workflow/allocations")
def assign(x:Assign,d:Session=Depends(dbdep),u=Depends(manager)):
    e=exam_for(d,u,x.exam_id)
    c=d.query(AcademicClass).filter_by(id=x.class_id,school_id=u.school_id).first()
    if not c or c.curriculum!=e.curriculum:raise HTTPException(422,"Exam and class curricula must match")
    if not d.query(User).filter_by(id=x.teacher_id,school_id=u.school_id,role="TEACHER").first() or not d.query(AcademicClass).filter_by(id=x.class_id,school_id=u.school_id).first():raise HTTPException(404,"Teacher or class not found")
    roster=[r.payload["learner_id"] for r in d.query(AcademicRecord).filter_by(school_id=u.school_id,kind="allocation") if r.payload.get("class_id")==x.class_id]
    if not roster:raise HTTPException(422,"Allocate learners to this class first")
    subject=x.subject.strip().upper()
    if not subject:raise HTTPException(422,"Subject required")
    if d.query(Allocation).filter_by(school_id=u.school_id,exam_id=x.exam_id,class_id=x.class_id,subject=subject).first():raise HTTPException(409,"Already allocated")
    a=Allocation(school_id=u.school_id,exam_id=x.exam_id,class_id=x.class_id,teacher_id=x.teacher_id,subject=subject,roster=sorted(set(roster)),state={});d.add(a);d.commit();return {"id":a.id}
@app.get("/api/v1/exam-workflow/allocations")
def allocations(d:Session=Depends(dbdep),u=Depends(staff)):
    q=d.query(Allocation).filter_by(school_id=u.school_id)
    if u.role=="TEACHER":q=q.filter_by(teacher_id=u.id)
    out=[]
    for a in q:
        w=d.get(Window,a.exam_id);t=d.get(User,a.teacher_id);c=d.get(AcademicClass,a.class_id);e=d.get(Exam,a.exam_id)
        out.append({"id":a.id,"exam_id":a.exam_id,"exam":e.title,"category":"SPEED" if d.get(SpeedTest,a.exam_id) else "MAIN","subject":a.subject,"teacher":t.name,"class_name":c.name,"closes":w.closes if w else None,"server_time":now().isoformat(),"locked":locked(w),**{k:v for k,v in a.state.items() if k not in ("draft","draft_maximum")}})
    return out
@app.get("/api/v1/exam-workflow/allocations/{aid}/roster")
def roster(aid:str,d:Session=Depends(dbdep),u=Depends(staff)):
    a=allocation(d,u,aid)
    marks={m.learner_id:m for m in d.query(SubjectMark).filter_by(school_id=u.school_id,exam_id=a.exam_id,subject=a.subject)}
    return [{"id":l.id,"admission":l.admission_number,"name":l.first_name+" "+l.last_name,"maximum":a.state.get("draft_maximum",{}).get(l.id,marks[l.id].maximum if l.id in marks else 100),"score":a.state.get("draft",{}).get(l.id,marks[l.id].score if l.id in marks and marks[l.id].score is not None else None)} for l in d.query(Learner).filter(Learner.school_id==u.school_id,Learner.id.in_(a.roster))]
class Score(BaseModel):
    learner_id:str
    score:float=Field(ge=0)
    maximum:float=Field(default=100,gt=0)
@app.post("/api/v1/exam-workflow/allocations/{aid}/submit")
def submit(aid:str,rows:list[Score],d:Session=Depends(dbdep),u=Depends(roles("TEACHER","DOS"))):
    a=allocation(d,u,aid);w=window(d,u,a.exam_id)
    if exam_for(d,u,a.exam_id).status!="DRAFT" or locked(w) or a.state.get("submitted_at"):raise HTTPException(409,"Submission locked")
    if len(rows)!=len(a.roster) or {r.learner_id for r in rows}!=set(a.roster):raise HTTPException(422,"Complete allocated roster required")
    for r in rows:
        if not math.isfinite(r.score) or not math.isfinite(r.maximum) or r.score>r.maximum:raise HTTPException(422,"Invalid score")
        m=d.query(SubjectMark).filter_by(school_id=u.school_id,exam_id=a.exam_id,learner_id=r.learner_id,subject=a.subject).first()
        if not m:m=SubjectMark(school_id=u.school_id,exam_id=a.exam_id,learner_id=r.learner_id,subject=a.subject);d.add(m)
        m.score=r.score;m.maximum=r.maximum;m.status="ASSESSED"
    if locked(w):raise HTTPException(409,"Deadline elapsed")
    a.state={**{k:v for k,v in a.state.items() if k!="draft"},"submitted_at":now().isoformat(),"submitted_by":u.id,"decision":None};d.commit();return {"submitted":True}
class Review(BaseModel):
    decision:str
    rating:int=Field(ge=1,le=5)
    remarks:str=Field(default="",max_length=2000)
@app.post("/api/v1/exam-workflow/allocations/{aid}/review")
def review(aid:str,x:Review,d:Session=Depends(dbdep),u=Depends(manager)):
    a=allocation(d,u,aid)
    if not a.state.get("submitted_at") or x.decision not in ("APPROVED","RETURNED"):raise HTTPException(409,"Invalid review")
    a.state={**a.state,**x.model_dump(),"reviewer":u.id,"reviewed_at":now().isoformat(),"submitted_at":None if x.decision=="RETURNED" else a.state["submitted_at"]};d.commit();return {"saved":True}
@app.get("/api/v1/exam-workflow/ranking/{eid}")
def ranking(eid:str,d:Session=Depends(dbdep),u=Depends(manager)):
    exam_for(d,u,eid)
    aa=d.query(Allocation).filter_by(school_id=u.school_id,exam_id=eid).all()
    if not aa or any(not a.state.get("submitted_at") or a.state.get("decision")!="APPROVED" for a in aa):raise HTTPException(409,"Ranking locked until all allocations approved")
    from .analytics import analytics
    return analytics(eid,d,u)

@app.put("/api/v1/exam-workflow/allocations/{aid}/draft")
def save_draft(aid:str,rows:list[Score],d:Session=Depends(dbdep),u=Depends(roles("TEACHER","DOS"))):
    a=allocation(d,u,aid);w=window(d,u,a.exam_id)
    if exam_for(d,u,a.exam_id).status!="DRAFT" or locked(w) or a.state.get("submitted_at"):raise HTTPException(409,"Submission locked")
    if len(rows)>len(a.roster) or len({r.learner_id for r in rows})!=len(rows) or not {r.learner_id for r in rows}.issubset(set(a.roster)):raise HTTPException(422,"Invalid allocated roster")
    if any(not math.isfinite(r.score) or not math.isfinite(r.maximum) or r.score>r.maximum for r in rows):raise HTTPException(422,"Invalid score")
    a.state={**a.state,"draft":{**a.state.get("draft",{}),**{r.learner_id:r.score for r in rows}},"draft_maximum":{**a.state.get("draft_maximum",{}),**{r.learner_id:r.maximum for r in rows}},"draft_actor":u.id,"draft_saved_at":now().isoformat()}
    d.commit();return {"saved":len(rows)}

@app.get("/api/v1/exam-workflow/class-results/{eid}")
def class_results(eid:str,d:Session=Depends(dbdep),u=Depends(manager)):
    e=exam_for(d,u,eid)
    aa=d.query(Allocation).filter_by(school_id=u.school_id,exam_id=eid).all()
    if not aa or any(not a.state.get("submitted_at") or a.state.get("decision")!="APPROVED" for a in aa):raise HTTPException(409,"All allocations must be approved")
    learners={l.id:l for l in d.query(Learner).filter_by(school_id=u.school_id)}
    marks={(m.learner_id,m.subject):m for m in d.query(SubjectMark).filter_by(school_id=u.school_id,exam_id=eid)}
    groups=[]
    for cid in sorted({a.class_id for a in aa}):
        c=d.query(AcademicClass).filter_by(id=cid,school_id=u.school_id).first()
        if not c:continue
        allocations=[a for a in aa if a.class_id==cid]
        subjects=sorted({a.subject for a in allocations})
        rows=[]
        for lid in sorted({lid for a in allocations for lid in a.roster}):
            l=learners.get(lid)
            if not l:continue
            scores={}
            for a in allocations:
                m=marks.get((lid,a.subject))
                if lid in a.roster and m and m.status=="ASSESSED" and m.score is not None and m.maximum>0:scores[a.subject]=round(100*m.score/m.maximum,2)
            mean=round(sum(scores.values())/len(subjects),2) if len(scores)==len(subjects) and subjects else None
            rows.append({"id":lid,"name":l.first_name+" "+l.last_name,"admission":l.admission_number,"scores":scores,"mean":mean,"rank":None})
        rows.sort(key=lambda r:(r["mean"] is None,-(r["mean"] or 0),r["admission"]))
        last=None;rank=0
        for i,r in enumerate(rows,1):
            if r["mean"] is None:continue
            if r["mean"]!=last:rank=i;last=r["mean"]
            r["rank"]=rank
        groups.append({"class_id":cid,"class_name":c.name,"curriculum":c.curriculum,"subjects":subjects,"learners":rows})
    return {"exam":e.title,"category":"SPEED" if d.get(SpeedTest,e.id) else "MAIN","classes":groups}
