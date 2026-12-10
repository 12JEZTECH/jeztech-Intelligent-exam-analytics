from collections import defaultdict, Counter
from pydantic import BaseModel, Field
from .main import app, dbdep, roles, Depends, Session, Exam, Learner, AcademicClass, HTTPException
from .analytics import SubjectMark
from .academic_management import AcademicRecord, save
staff=roles("SCHOOL_ADMIN","TEACHER","DOS","PRINCIPAL")
admin=roles("SCHOOL_ADMIN","DOS","PRINCIPAL")
class SeriesMeta(BaseModel):
    category:str
    series:str=Field(max_length=100)
    year:int=Field(ge=2000,le=2100)
    term:int=Field(ge=1,le=3)
@app.put("/api/v2/results/metadata/{eid}")
def metadata(eid:str,x:SeriesMeta,d:Session=Depends(dbdep),u=Depends(admin)):
    if not d.query(Exam).filter_by(id=eid,school_id=u.school_id).first():raise HTTPException(404,"Exam not found")
    if x.category not in ("CAT","SERIES","OPENER","MIDTERM","ENDTERM","MOCK","SBA","PRACTICAL","KJSEA"):raise HTTPException(422,"Invalid category")
    return save(d,u,"exam_series",eid,{"exam_id":eid,**x.model_dump()})
@app.get("/api/v2/results/catalog")
def catalog(d:Session=Depends(dbdep),u=Depends(staff)):
    meta={r.key:r.payload for r in d.query(AcademicRecord).filter_by(school_id=u.school_id,kind="exam_series")}
    return {"exams":[{"id":e.id,"title":e.title,"curriculum":e.curriculum,**meta.get(e.id,{})} for e in d.query(Exam).filter_by(school_id=u.school_id)],"classes":[{"id":c.id,"name":c.name} for c in d.query(AcademicClass).filter_by(school_id=u.school_id)]}
class Component(BaseModel):
    exam_id:str
    weight:float=Field(gt=0,le=100)
class ResultsInput(BaseModel):
    components:list[Component]=Field(min_length=1,max_length=30)
    class_id:str|None=None
    baseline_id:str|None=None
def rubric(p):
    return next((code,points) for minimum,code,points in [(90,"EE1",8),(75,"EE2",7),(58,"ME1",6),(41,"ME2",5),(31,"AE1",4),(21,"AE2",3),(11,"BE1",2),(0,"BE2",1)] if p>=minimum)
def grade(p):
    return next((code,points) for minimum,code,points in zip([80,75,70,65,60,55,50,45,40,35,30,0],["A","A-","B+","B","B-","C+","C","C-","D+","D","D-","E"],range(12,0,-1)) if p>=minimum)
def mean(v):return round(sum(v)/len(v),2) if v else None
@app.post("/api/v2/results/rank")
def rank(x:ResultsInput,d:Session=Depends(dbdep),u=Depends(staff)):
    ids=[c.exam_id for c in x.components]
    if len(set(ids))!=len(ids) or abs(sum(c.weight for c in x.components)-100)>0.001:raise HTTPException(422,"Unique examinations and weights totalling 100 required")
    exams={e.id:e for e in d.query(Exam).filter(Exam.school_id==u.school_id,Exam.id.in_(ids+([x.baseline_id] if x.baseline_id else [])))}
    if any(i not in exams for i in ids) or (x.baseline_id and x.baseline_id not in exams):raise HTTPException(404,"Exam not found")
    if len({e.curriculum for e in exams.values()})!=1:raise HTTPException(422,"Select one curriculum only")
    cbc=exams[ids[0]].curriculum.upper() not in ("844","8-4-4")
    band=rubric if cbc else grade
    classes={c.id:c.name for c in d.query(AcademicClass).filter_by(school_id=u.school_id)}
    if x.class_id and x.class_id not in classes:raise HTTPException(404,"Class not found")
    alloc={r.payload["learner_id"]:r.payload["class_id"] for r in d.query(AcademicRecord).filter_by(school_id=u.school_id,kind="allocation")}
    learners={l.id:l for l in d.query(Learner).filter_by(school_id=u.school_id) if not x.class_id or alloc.get(l.id)==x.class_id}
    marks=defaultdict(dict); expected=defaultdict(set)
    for m in d.query(SubjectMark).filter(SubjectMark.school_id==u.school_id,SubjectMark.exam_id.in_(list(exams))):
        if m.learner_id not in learners:continue
        if m.exam_id in ids:expected[alloc.get(m.learner_id)].add(m.subject)
        if m.status=="ASSESSED" and m.score is not None and m.maximum>0:marks[m.learner_id,m.subject][m.exam_id]=100*m.score/m.maximum
    rows=[]
    for lid,l in learners.items():
        cid=alloc.get(lid); subjects=[]; changes=[]
        for s in sorted(expected[cid]):
            values=marks.get((lid,s),{})
            if not all(i in values for i in ids):continue
            p=round(sum(values[c.exam_id]*c.weight/100 for c in x.components),2)
            code,points=band(p);subjects.append({"subject":s,"percentage":p,"grade":code,"points":points})
            if x.baseline_id in values:changes.append(p-values[x.baseline_id])
        complete=bool(subjects) and len(subjects)==len(expected[cid])
        avg=mean([s["percentage"] for s in subjects]); pts=mean([s["points"] for s in subjects])
        rows.append({"learner_id":lid,"name":l.first_name+" "+l.last_name,"admission":l.admission_number,"gender":l.gender,"class_id":cid,"class_name":classes.get(cid,"Unallocated"),"mean":avg,"points":pts,"grade":band(avg)[0] if avg is not None else None,"subjects":subjects,"complete":complete,"missing_subjects":len(expected[cid])-len(subjects),"change":mean(changes),"matched_subjects":len(changes),"best_seven_points":sum(sorted([s["points"] for s in subjects],reverse=True)[:7]) if not cbc and len(subjects)>=7 else None})
    groups=defaultdict(list)
    for row in rows:groups[row["class_id"]].append(row)
    summaries=[]
    for cid,group in groups.items():
        eligible=sorted([r for r in group if r["complete"]],key=lambda r:-r["mean"])
        last=None
        for i,row in enumerate(eligible,1):
            if row["mean"]!=last:position=i;last=row["mean"]
            row["rank"]=position
        summaries.append({"class_name":classes.get(cid,"Unallocated"),"assessed":len(eligible),"registered":len(group),"mean":mean([r["mean"] for r in eligible]),"distribution":dict(Counter(r["grade"] for r in eligible)),"best":eligible[:5],"needs_support":list(reversed(eligible[-5:])),"improved":sorted([r for r in eligible if r["change"] is not None and r["change"]>0],key=lambda r:-r["change"])[:5]})
    return {"curriculum":exams[ids[0]].curriculum,"components":[{"title":exams[c.exam_id].title,"weight":c.weight} for c in x.components],"rows":sorted(rows,key=lambda r:(r["class_name"],r.get("rank",999999),r["name"])),"classes":summaries,"policy":"Internal class rankings by mean percentage; incomplete records excluded. Current class allocations and observed subject roster used. Rubric thresholds supplied by school reference, not certified national grades. Best seven is indicative only."}
