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
