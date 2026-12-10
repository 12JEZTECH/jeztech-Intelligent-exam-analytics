from .main import app,dbdep,roles,Depends,HTTPException,Session,Learner,AcademicClass,School,Exam
from .academic_management import AcademicRecord,save
from .senior_sne_policy import LEVELS,validate,entry_config,SUPPORT
from pydantic import BaseModel,Field
staff=roles("SCHOOL_ADMIN","DOS","PRINCIPAL")
def records(d,u,kind):
 return d.query(AcademicRecord).filter_by(school_id=u.school_id,kind=kind)
def learner(d,u,lid):
 if not d.query(Learner).filter_by(id=lid,school_id=u.school_id).first(): raise HTTPException(404,"Learner not found")
def lock(d,u):
 d.query(School).filter_by(id=u.school_id).with_for_update().one()
class Combination(BaseModel):
 code:str=Field(min_length=1,max_length=20)
 pathway:str
 track:str
 required_math:str="EITHER"
 electives:list[str]
 class_id:str
 capacity:int=Field(ge=1,le=500)
 verified:bool=False
class Allocation(BaseModel):
 learner_id:str
 code:str
 year:int=Field(ge=2026,le=2100)
 language:str="KISW"
 math:str="CORE_MATH"
class Goal(BaseModel):
 learner_id:str
 term:str
 domain:str
 baseline:str
 target:str
 support:int=Field(ge=1,le=4)
 note:str=""
@app.get("/api/v1/inclusive/levels")
def levels(u=Depends(staff)):
 return [{"code":c,"band":b,**entry_config(b)} for c,b in LEVELS]
@app.get("/api/v1/inclusive/register")
def register(d:Session=Depends(dbdep),u=Depends(staff)):
 return {k:[r.payload for r in records(d,u,k)] for k in ("senior_combo","senior_alloc","sne_goal","senior_capacity")}
@app.post("/api/v1/inclusive/combinations")
def combo(x:Combination,d:Session=Depends(dbdep),u=Depends(staff)):
 lock(d,u)
 if not d.query(AcademicClass).filter_by(id=x.class_id,school_id=u.school_id).first(): raise HTTPException(404,"Class not found")
 if x.required_math not in ("EITHER","CORE_MATH","ESSENTIAL_MATH"): raise HTTPException(422,"Invalid mathematics requirement")
 errors=validate(x.pathway,"ESSENTIAL_MATH" if x.required_math=="ESSENTIAL_MATH" else "CORE_MATH",x.electives,x.required_math)
 if errors: raise HTTPException(422,"; ".join(errors))
 return save(d,u,"senior_combo",x.code,x.model_dump())
@app.post("/api/v1/inclusive/allocate")
def allocate(x:Allocation,d:Session=Depends(dbdep),u=Depends(staff)):
 lock(d,u);learner(d,u,x.learner_id)
 if x.language not in ("KISW","KSL"): raise HTTPException(422,"Invalid language")
 r=records(d,u,"senior_combo").filter_by(key=x.code).first()
 if not r or not r.payload["verified"]: raise HTTPException(422,"Combination must be verified by school")
 c=r.payload
 errors=validate(c["pathway"],x.math,c["electives"],c["required_math"])
 if errors: raise HTTPException(422,"; ".join(errors))
 key=f"{x.learner_id}:{x.year}"
 existing=records(d,u,"senior_alloc").filter_by(key=key).first()
 active=[a.payload for a in records(d,u,"senior_alloc") if a.key!=key and a.payload["year"]==x.year and a.payload["status"]=="APPROVED"]
 cap=records(d,u,"senior_capacity").filter_by(key=c["class_id"]).first()
 if not cap: raise HTTPException(422,"Configure stream capacity first")
 full=sum(a["code"]==x.code for a in active)>=c["capacity"] or sum(a["class_id"]==c["class_id"] for a in active)>=cap.payload["capacity"]
 if full and existing and existing.payload["status"]=="APPROVED": raise HTTPException(409,"Existing allocation retained; requested stream full")
 data={**x.model_dump(),"class_id":c["class_id"],"pathway":c["pathway"],"status":"WAITLISTED" if full else "APPROVED","subjects":[] if full else ["ENG",x.language,x.math,"CSL",*c["electives"]]}
 save(d,u,"senior_alloc",key,data)
 return data
class Capacity(BaseModel):
 class_id:str
 capacity:int=Field(ge=1,le=500)
@app.post("/api/v1/inclusive/capacity")
def capacity(x:Capacity,d:Session=Depends(dbdep),u=Depends(staff)):
 lock(d,u)
 if not d.query(AcademicClass).filter_by(id=x.class_id,school_id=u.school_id).first(): raise HTTPException(404,"Class not found")
 return save(d,u,"senior_capacity",x.class_id,x.model_dump())
@app.get("/api/v1/inclusive/roster")
def roster(class_id:str,subject:str,year:int,d:Session=Depends(dbdep),u=Depends(staff)):
 ids={r.payload["learner_id"] for r in records(d,u,"senior_alloc") if r.payload["class_id"]==class_id and r.payload["year"]==year and r.payload["status"]=="APPROVED" and subject in r.payload["subjects"]}
 return [{"id":l.id,"name":l.first_name+" "+l.last_name,"admission":l.admission_number} for l in d.query(Learner).filter(Learner.school_id==u.school_id,Learner.id.in_(ids))]
@app.post("/api/v1/inclusive/goals")
def goal(x:Goal,d:Session=Depends(dbdep),u=Depends(staff)):
 learner(d,u,x.learner_id)
 from .main import uid
 return save(d,u,"sne_goal",uid(),{**x.model_dump(),"descriptor":SUPPORT[x.support]})

class Profile(BaseModel):
 learner_id:str
 track:str
 accommodations:list[str]=[]
@app.post("/api/v1/inclusive/profiles")
def profile(x:Profile,d:Session=Depends(dbdep),u=Depends(staff)):
 learner(d,u,x.learner_id)
 if x.track not in ("SNE_ADAPTED","SNE_STAGE_BASED"): raise HTTPException(422,"Invalid track")
 return save(d,u,"sne_profile",x.learner_id,x.model_dump())
class Readiness(BaseModel):
 learner_id:str
 scores:dict[str,float]
 preferred_pathway:str=""
@app.post("/api/v1/inclusive/readiness")
def readiness(x:Readiness,d:Session=Depends(dbdep),u=Depends(staff)):
 learner(d,u,x.learner_id)
 if any(not 0<=v<=100 for v in x.scores.values()): raise HTTPException(422,"Scores must be 0–100")
 return save(d,u,"senior_readiness",x.learner_id,x.model_dump())
@app.get("/api/v1/inclusive/recommendations")
def recommend(learner_id:str,year:int,d:Session=Depends(dbdep),u=Depends(staff)):
 learner(d,u,learner_id)
 r=records(d,u,"senior_readiness").filter_by(key=learner_id).first()
 scores=r.payload["scores"] if r else {}
 active=[a.payload for a in records(d,u,"senior_alloc") if a.payload["year"]==year and a.payload["status"]=="APPROVED" and a.payload["learner_id"]!=learner_id]
 caps={a.key:a.payload["capacity"] for a in records(d,u,"senior_capacity")}
 out=[]
 for row in records(d,u,"senior_combo"):
  c=row.payload
  if not c["verified"]: continue
  vals=[scores[s] for s in c["electives"] if s in scores]
  fit=round(sum(vals)/3,2) if len(vals)==3 else None
  seats=max(0,min(c["capacity"]-sum(a["code"]==c["code"] for a in active),caps.get(c["class_id"],0)-sum(a["class_id"]==c["class_id"] for a in active)))
  out.append({**c,"fit":fit,"seats":seats,"evidence_count":len(vals)})
 return sorted(out,key=lambda x:(x["seats"]>0,x["fit"] if x["fit"] is not None else -1),reverse=True)
class Mark(BaseModel):
 learner_id:str
 exam_id:str
 class_id:str
 year:int
 subject:str
 level:str
 score:float|None=None
 maximum:float=100
 rubric:str|None=None
 support:int|None=None
 status:str="PRESENT"
 note:str=""
@app.post("/api/v1/inclusive/marks")
def mark(x:Mark,d:Session=Depends(dbdep),u=Depends(staff)):
 learner(d,u,x.learner_id)
 if not d.query(Exam).filter_by(id=x.exam_id,school_id=u.school_id).first(): raise HTTPException(404,"Exam not found")
 band=dict(LEVELS).get(x.level)
 if not band: raise HTTPException(422,"Invalid level")
 if band=="SENIOR_SCHOOL":
  a=records(d,u,"senior_alloc").filter_by(key=f"{x.learner_id}:{x.year}").first()
  if not a or a.payload["status"]!="APPROVED" or a.payload["class_id"]!=x.class_id or x.subject not in a.payload["subjects"]: raise HTTPException(422,"Learner not enrolled")
 else:
  a=records(d,u,"allocation").filter_by(key=x.learner_id).first()
  if not a or a.payload["class_id"]!=x.class_id: raise HTTPException(422,"Learner not allocated to class")
 if x.status not in ("PRESENT","ABSENT","EXEMPT"): raise HTTPException(422,"Invalid status")
 if x.status=="PRESENT":
  if band=="SNE_STAGE_BASED":
   if x.support not in SUPPORT or x.score is not None: raise HTTPException(422,"Use support level only")
  elif band in ("PRE_PRIMARY","LOWER_PRIMARY"):
   if x.rubric not in ("EE","ME","AE","BE"): raise HTTPException(422,"Select competency rubric")
  elif x.score is None or not 0<=x.score<=x.maximum or x.maximum<=0: raise HTTPException(422,"Invalid score")
 data=x.model_dump()
 if x.status!="PRESENT": data.update(score=None,support=None,rubric=None)
 return save(d,u,"inclusive_mark",f"{x.exam_id}:{x.learner_id}:{x.subject}",data)
@app.get("/api/v1/inclusive/report")
def report(learner_id:str,year:int,d:Session=Depends(dbdep),u=Depends(staff)):
 learner(d,u,learner_id)
 return {"learner_id":learner_id,"year":year,"marks":[r.payload for r in records(d,u,"inclusive_mark") if r.payload["learner_id"]==learner_id and r.payload["year"]==year],"goals":[r.payload for r in records(d,u,"sne_goal") if r.payload["learner_id"]==learner_id],"competitive_rank":None}

@app.get("/api/v1/inclusive/assessment-register")
def assessment_register(exam_id:str,subject:str,class_id:str,year:int,d:Session=Depends(dbdep),u=Depends(staff)):
 roster_rows=roster(class_id,subject,year,d,u)
 marks={r.payload["learner_id"]:r.payload for r in records(d,u,"inclusive_mark") if r.payload["exam_id"]==exam_id and r.payload["subject"]==subject and r.payload["year"]==year}
 return [{"learner":x,"assessment":marks.get(x["id"])} for x in roster_rows]
@app.get("/api/v1/inclusive/profiles/{learner_id}")
def get_profile(learner_id:str,d:Session=Depends(dbdep),u=Depends(staff)):
 learner(d,u,learner_id)
 r=records(d,u,"sne_profile").filter_by(key=learner_id).first()
 return r.payload if r else None
@app.get("/api/v1/inclusive/capacity-report")
def capacity_report(year:int,d:Session=Depends(dbdep),u=Depends(staff)):
 active=[r.payload for r in records(d,u,"senior_alloc") if r.payload["year"]==year and r.payload["status"]=="APPROVED"]
 return [{"class_id":r.key,"capacity":r.payload["capacity"],"allocated":sum(a["class_id"]==r.key for a in active),"remaining":max(0,r.payload["capacity"]-sum(a["class_id"]==r.key for a in active))} for r in records(d,u,"senior_capacity")]
