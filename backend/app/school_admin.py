from .main import app,roles,Depends,dbdep,Session,AcademicClass,HTTPException,BaseModel,Field
import re
def class_level(name,curriculum):
    m=re.match(r"^\s*(grade|form)\s*(\d{1,2})(?!\d)",name,re.I)
    if not m:return "Unclassified"
    n=int(m.group(2))
    if curriculum=="844" and m.group(1).lower()=="form" and 1<=n<=4:return "High School (8-4-4)"
    if curriculum=="CBC" and m.group(1).lower()=="grade":
        if 1<=n<=3:return "Lower Primary"
        if 4<=n<=6:return "Upper Primary"
        if 7<=n<=9:return "Junior Secondary School"
        if 10<=n<=12:return "Senior Secondary School"
    return "Unclassified"
staff=roles("SCHOOL_ADMIN","TEACHER","DOS","PRINCIPAL")
class ClassInput(BaseModel):
    name:str=Field(min_length=1,max_length=100)
    curriculum:str="CBC"
@app.get("/api/v1/school/classes")
def classes(d:Session=Depends(dbdep),u=Depends(staff)):
    return [{"id":c.id,"name":c.name,"curriculum":c.curriculum,"level":class_level(c.name,c.curriculum)} for c in d.query(AcademicClass).filter_by(school_id=u.school_id)]
@app.post("/api/v1/school/classes")
def create_class(x:ClassInput,d:Session=Depends(dbdep),u=Depends(roles("SCHOOL_ADMIN","DOS"))):
    if x.curriculum not in ("CBC","844"): raise HTTPException(422,"Invalid curriculum")
    if d.query(AcademicClass).filter_by(school_id=u.school_id,name=x.name).first(): raise HTTPException(409,"Class exists")
    c=AcademicClass(school_id=u.school_id,**x.model_dump());d.add(c);d.commit();return {"id":c.id}

from .main import Base,engine,Mapped,mapped_column,String,JSON
from sqlalchemy import UniqueConstraint
LEVELS={"Lower Primary":"CBC","Upper Primary":"CBC","Junior Secondary School":"CBC","Senior Secondary School":"CBC","High School (8-4-4)":"844"}
class LevelPolicy(Base):
    __tablename__="jz_level_policies"
    school_id:Mapped[str]=mapped_column(String(36),primary_key=True)
    level:Mapped[str]=mapped_column(String(100),primary_key=True)
    policy:Mapped[dict]=mapped_column(JSON)
Base.metadata.create_all(engine)
class LevelInput(BaseModel):
    subjects:list[str]=Field(max_length=100)
    boundaries:list[dict]=Field(default_factory=list,max_length=30)
@app.get("/api/v1/school/level-policies")
def level_policies(d:Session=Depends(dbdep),u=Depends(staff)):
    saved={r.level:r.policy for r in d.query(LevelPolicy).filter_by(school_id=u.school_id)}
    return [{"level":l,"curriculum":c,**saved.get(l,{"subjects":[],"boundaries":[]})} for l,c in LEVELS.items()]
@app.put("/api/v1/school/level-policies/{level}")
def save_level_policy(level:str,x:LevelInput,d:Session=Depends(dbdep),u=Depends(roles("SCHOOL_ADMIN","DOS"))):
    if level not in LEVELS:raise HTTPException(422,"Unknown level")
    subjects=list(dict.fromkeys(s.strip().upper() for s in x.subjects if s.strip()))
    if not subjects or any(len(s)>100 for s in subjects):raise HTTPException(422,"Invalid subjects")
    try:
        bands=[{"label":str(b["label"]).strip(),"minimum":float(b["minimum"])} for b in x.boundaries]
        if any(not b["label"] or not 0<=b["minimum"]<=100 for b in bands) or any(a["minimum"]<=b["minimum"] for a,b in zip(bands,bands[1:])) or (bands and bands[-1]["minimum"]!=0):raise ValueError()
    except (ValueError,TypeError,KeyError):raise HTTPException(422,"Invalid grading boundaries")
    d.merge(LevelPolicy(school_id=u.school_id,level=level,policy={"subjects":subjects,"boundaries":bands}));d.commit()
    return {"saved":True}
