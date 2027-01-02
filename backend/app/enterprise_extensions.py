from .main import app,dbdep,roles,Depends,HTTPException,Session,Learner,AcademicClass,Exam,SpeedTest,User,BaseModel,UploadFile,File,uid
from .academic_management import AcademicRecord
from .exam_workflow import Allocation,allocation,window,locked
from .analytics import SubjectMark,exam_for
from .grading import GradePolicy
from collections import defaultdict
from datetime import datetime,timezone
from io import BytesIO
from openpyxl import load_workbook
import math
manager=roles("SCHOOL_ADMIN","DOS","PRINCIPAL")
class Promotion(BaseModel):
    source_class:str
    target_class:str
    learner_ids:list[str]
    confirm:bool=False
@app.post("/api/v1/extensions/promotion")
def promote(x:Promotion,d:Session=Depends(dbdep),u=Depends(roles("SCHOOL_ADMIN","DOS"))):
    classes={c.id:c for c in d.query(AcademicClass).filter_by(school_id=u.school_id)}
    if x.source_class not in classes or x.target_class not in classes or x.source_class==x.target_class or not x.learner_ids or len(set(x.learner_ids))!=len(x.learner_ids):raise HTTPException(422,"Invalid promotion selection")
    if classes[x.source_class].curriculum!=classes[x.target_class].curriculum:raise HTTPException(422,"Cross-curriculum promotion requires manual review")
    records=d.query(AcademicRecord).filter_by(school_id=u.school_id,kind="allocation").filter(AcademicRecord.key.in_(x.learner_ids)).with_for_update().all()
    if len(records)!=len(x.learner_ids) or any(r.payload.get("class_id")!=x.source_class for r in records):raise HTTPException(409,"Learner allocation changed or missing")
    if not x.confirm:return {"preview":True,"count":len(records),"source":classes[x.source_class].name,"target":classes[x.target_class].name}
    for r in records:
        d.add(AcademicRecord(school_id=u.school_id,kind="promotion_history",key=uid(),payload={"before":r.payload,"target_class":x.target_class,"actor":u.id,"date":datetime.now(timezone.utc).isoformat()}))
        r.payload={**r.payload,"class_id":x.target_class}
    d.commit()
    return {"promoted":len(records)}
@app.get("/api/v1/extensions/performance")
def performance(category:str="SPEED",d:Session=Depends(dbdep),u=Depends(manager)):
    if category not in ("SPEED","MAIN"):raise HTTPException(422,"Invalid category")
    ids=d.query(SpeedTest.exam_id)
    exams={e.id:e for e in d.query(Exam).filter(Exam.school_id==u.school_id,Exam.status=="PUBLISHED",Exam.id.in_(ids) if category=="SPEED" else ~Exam.id.in_(ids))}
    learners=defaultdict(list);teachers=defaultdict(lambda:{"allocated":0,"submitted":0,"approved":0})
    for m in d.query(SubjectMark).filter(SubjectMark.school_id==u.school_id,SubjectMark.exam_id.in_(list(exams)),SubjectMark.status=="ASSESSED",SubjectMark.maximum>0):
        if m.score is not None:learners[m.learner_id].append(100*(m.score/m.maximum))
    for a in d.query(Allocation).filter(Allocation.school_id==u.school_id,Allocation.exam_id.in_(list(exams))):
        t=teachers[a.teacher_id];t["allocated"]+=1;t["submitted"]+=bool(a.state.get("submitted_at"));t["approved"]+=a.state.get("decision")=="APPROVED" and bool(a.state.get("submitted_at"))
    return {"category":category,"exams":len(exams),"learners":sorted([{"learner_id":k,"mean":round(sum(v)/len(v),2),"assessments":len(v)} for k,v in learners.items()],key=lambda x:-x["mean"]),"teachers":[{"teacher_id":k,**v} for k,v in teachers.items()]}
@app.post("/api/v1/extensions/xlsx/{aid}")
def xlsx(aid:str,file:UploadFile=File(...),d:Session=Depends(dbdep),u=Depends(roles("DOS","TEACHER"))):
    a=allocation(d,u,aid)
    if locked(window(d,u,a.exam_id)) or a.state.get("submitted_at") or exam_for(d,u,a.exam_id).status!="DRAFT":raise HTTPException(409,"Marks entry locked")
    raw=file.file.read(2000001)
    if len(raw)>2000000:raise HTTPException(413,"Workbook too large")
    import zipfile
    try:
        with zipfile.ZipFile(BytesIO(raw)) as z:
            if sum(i.file_size for i in z.infolist())>20000000:raise ValueError()
        wb=load_workbook(BytesIO(raw),read_only=True,data_only=False)
        ws=wb.active
        if ws.max_row>5001 or ws.max_column>3:raise ValueError()
        data=list(ws.values);wb.close()
    except Exception:raise HTTPException(422,"Invalid workbook")
    if not data or tuple(data[0])!=("admission","score","maximum"):raise HTTPException(422,"Expected admission, score, maximum headers")
    roster=defaultdict(list)
    for l in d.query(Learner).filter(Learner.school_id==u.school_id,Learner.id.in_(a.roster)):roster[l.admission_number].append(l.id)
    result=[];seen=set()
    for i,row in enumerate(data[1:],2):
        if all(v is None for v in row):continue
        try:
            adm,score,maximum=row
            if not isinstance(adm,str) or len(roster[adm])!=1 or adm in seen or isinstance(score,bool) or isinstance(maximum,bool):raise ValueError()
            score=float(score);maximum=float(maximum)
            if not math.isfinite(score) or not math.isfinite(maximum) or not 0<=score<=maximum or maximum<=0:raise ValueError()
        except Exception:raise HTTPException(422,f"Invalid or duplicate row {i}")
        seen.add(adm);result.append({"learner_id":roster[adm][0],"score":score,"maximum":maximum})
    return {"rows":result,"preview":True}
