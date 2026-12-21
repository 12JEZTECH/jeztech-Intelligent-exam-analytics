import base64,re,datetime
import os,json,urllib.request,urllib.parse
from decimal import Decimal
from pydantic import BaseModel, Field
from sqlalchemy import String,Text,JSON,ForeignKey,UniqueConstraint
from sqlalchemy.orm import Mapped,mapped_column
from .main import app,Base,engine,uid,dbdep,roles,Depends,Session,HTTPException,User,Learner,Exam,School,Message
from .report_cards import card
admin=roles("SCHOOL_ADMIN","PRINCIPAL","DOS")
staff=roles("SCHOOL_ADMIN","PRINCIPAL","DOS","TEACHER")
class Department(Base):
 __tablename__="jz_departments"
 id:Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
 school_id:Mapped[str]=mapped_column(ForeignKey("schools.id"))
 name:Mapped[str]=mapped_column(String(100))
 __table_args__=(UniqueConstraint("school_id","name"),)
class DepartmentMember(Base):
 __tablename__="jz_department_members"
 department_id:Mapped[str]=mapped_column(ForeignKey("jz_departments.id"),primary_key=True)
 user_id:Mapped[str]=mapped_column(ForeignKey("users.id"),primary_key=True)
 responsibility:Mapped[str]=mapped_column(String(30))
class ReportProfile(Base):
 __tablename__="jz_report_profiles"
 learner_id:Mapped[str]=mapped_column(ForeignKey("learners.id"),primary_key=True)
 data:Mapped[dict]=mapped_column(JSON,default=dict)
class ReportRelease(Base):
 __tablename__="jz_report_releases"
 exam_id:Mapped[str]=mapped_column(ForeignKey("exams.id"),primary_key=True)
 learner_id:Mapped[str]=mapped_column(ForeignKey("learners.id"),primary_key=True)
 snapshot:Mapped[dict]=mapped_column(JSON)
 approved_by:Mapped[str]=mapped_column(ForeignKey("users.id"))
 released_at:Mapped[str]=mapped_column(String(40))
class FeeReportBalance(Base):
 __tablename__="jz_fee_report_balances"
 exam_id:Mapped[str]=mapped_column(ForeignKey("exams.id"),primary_key=True)
 learner_id:Mapped[str]=mapped_column(ForeignKey("learners.id"),primary_key=True)
 data:Mapped[dict]=mapped_column(JSON)
Base.metadata.create_all(engine)
class FeeBalanceIn(BaseModel):
 opening:Decimal=Field(ge=0,le=100000000,decimal_places=2)
 billed:Decimal=Field(ge=0,le=100000000,decimal_places=2)
 paid:Decimal=Field(ge=0,le=100000000,decimal_places=2)
 adjustments:Decimal=Field(ge=-100000000,le=100000000,decimal_places=2)
 as_of:datetime.date
@app.put("/api/v2/report-fees/{eid}/{lid}")
def save_report_fees(eid:str,lid:str,x:FeeBalanceIn,d:Session=Depends(dbdep),u=Depends(roles("SCHOOL_ADMIN","PRINCIPAL"))):
 learner(d,u,lid)
 if not d.query(Exam).filter_by(id=eid,school_id=u.school_id).first():raise HTTPException(404,"Exam not found")
 v=x.model_dump(mode="json")
 v.update(balance=str(x.opening+x.billed+x.adjustments-x.paid),currency="KES",updated_by=u.id,updated_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),source="Manual finance statement")
 row=d.get(FeeReportBalance,(eid,lid))
 if row:row.data=v
 else:d.add(FeeReportBalance(exam_id=eid,learner_id=lid,data=v))
 d.commit()
 return {"saved":True}

@app.get("/api/v2/departments")
def departments(d:Session=Depends(dbdep),u=Depends(admin)):
 return [{"id":x.id,"name":x.name,"members":[{"user_id":m.user_id,"responsibility":m.responsibility} for m in d.query(DepartmentMember).filter_by(department_id=x.id)]} for x in d.query(Department).filter_by(school_id=u.school_id)]
@app.post("/api/v2/departments")
def create_department(data:dict,d:Session=Depends(dbdep),u=Depends(admin)):
 name=str(data.get("name","")).strip()
 if not 1<=len(name)<=100: raise HTTPException(422,"Department name required")
 if d.query(Department).filter_by(school_id=u.school_id,name=name).first(): raise HTTPException(409,"Department exists")
 x=Department(school_id=u.school_id,name=name);d.add(x);d.commit();return {"id":x.id}
@app.put("/api/v2/departments/{did}/members/{userid}")
def assign(did:str,userid:str,data:dict,d:Session=Depends(dbdep),u=Depends(admin)):
 if not d.query(Department).filter_by(id=did,school_id=u.school_id).first() or not d.query(User).filter(User.id==userid,User.school_id==u.school_id,User.role.in_(["TEACHER","DOS","PRINCIPAL","SCHOOL_ADMIN"])).first(): raise HTTPException(404,"Department or staff member not found")
 role=data.get("responsibility")
 if role not in ["HEAD","MEMBER","EXAM_COORDINATOR"]: raise HTTPException(422,"Invalid responsibility")
 m=d.get(DepartmentMember,(did,userid))
 if m:m.responsibility=role
 else:d.add(DepartmentMember(department_id=did,user_id=userid,responsibility=role))
 d.commit();return {"saved":True}
def learner(d,u,lid):
 l=d.query(Learner).filter_by(id=lid,school_id=u.school_id).first()
 if not l:raise HTTPException(404,"Learner not found")
 return l
@app.put("/api/v2/report-profile/{lid}")
def profile(lid:str,data:dict,d:Session=Depends(dbdep),u=Depends(admin)):
 l=learner(d,u,lid)
 photo=data.get("photo","")
 if photo:
  if not isinstance(photo,str) or not re.fullmatch(r"data:image/(jpeg|png);base64,[A-Za-z0-9+/=]+",photo) or len(photo)>700000:raise HTTPException(422,"JPEG or PNG portrait under 500 KB required")
  try:raw=base64.b64decode(photo.split(",",1)[1],validate=True)
  except Exception:raise HTTPException(422,"Invalid portrait")
  if not (raw.startswith(b"\xff\xd8\xff") or raw.startswith(b"\x89PNG\r\n\x1a\n")):raise HTTPException(422,"Invalid image")
 channel=data.get("channel","NONE")
 if channel not in ["NONE","SMS","WHATSAPP","BOTH"]:raise HTTPException(422,"Invalid channel")
 phone=str(data.get("phone",l.guardian_phone)).strip()
 if phone.startswith("0"):phone="+254"+phone[1:]
 if channel!="NONE" and (not re.fullmatch(r"\+254[17]\d{8}",phone) or data.get("consent") is not True):raise HTTPException(422,"Verified guardian phone and consent required")
 v={"photo":photo,"channel":channel,"consent":data.get("consent") is True,"phone":phone,"teacher_remark":str(data.get("teacher_remark",""))[:500],"principal_remark":str(data.get("principal_remark",""))[:500]}
 p=d.get(ReportProfile,lid)
 if p:p.data=v
 else:d.add(ReportProfile(learner_id=lid,data=v))
 d.commit();return {"saved":True}
@app.get("/api/v2/standard-report/{eid}/{lid}")
def standard(eid:str,lid:str,d:Session=Depends(dbdep),u=Depends(staff)):
 l=learner(d,u,lid);p=d.get(ReportProfile,lid);s=d.get(School,u.school_id)
 fees=None
 fee_status="RESTRICTED"
 if u.role in ("SCHOOL_ADMIN","PRINCIPAL"):
  fee_status="UNAVAILABLE"
  try:
   mapping=json.loads(os.environ.get("FINANCE_INSTITUTION_MAP","{}")).get(str(s.code))
   base=os.environ.get("FINANCE_API_URL","")
   if mapping and base.startswith("https://"):
    url=base.rstrip("/")+"/api/integration/learner-fees?"+urllib.parse.urlencode({"institution":mapping["institution"],"admission":l.admission_number})
    req=urllib.request.Request(url,headers={"Authorization":"Bearer "+mapping["token"],"Accept":"application/json"})
    class NoRedirect(urllib.request.HTTPRedirectHandler):
     def redirect_request(self,*args,**kwargs):return None
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=5) as response:
     v=json.loads(response.read(32768))
    if v["institution"]==mapping["institution"] and v["admission"]==l.admission_number and v["currency"]=="KES":
     if all(Decimal(str(v[k])).is_finite() for k in ("opening","billed","paid","adjustments","balance")):
      fees=v;fee_status="VERIFIED"
  except Exception:
   pass
 return {**card(eid,lid,d,u),"fees":fees,"fee_status":fee_status,"school":s.name,"profile":p.data if p else {"phone":l.guardian_phone,"channel":"NONE"},"released":bool(d.get(ReportRelease,(eid,lid)))}
@app.post("/api/v2/report-release/{eid}/{lid}")
def release(eid:str,lid:str,d:Session=Depends(dbdep),u=Depends(admin)):
 result=standard(eid,lid,d,u)
 if not result["subjects"] or any(x["percentage"] is None for x in result["subjects"]) or not result["policy_configured"]:raise HTTPException(422,"Complete assessed marks and grading policy required")
 if result["released"]:return {"status":"ALREADY_RELEASED"}
 p=result.pop("profile");result.pop("released");result.pop("fees",None);result.pop("fee_status",None)
 d.add(ReportRelease(exam_id=eid,learner_id=lid,snapshot=result,approved_by=u.id,released_at=datetime.datetime.now(datetime.timezone.utc).isoformat()))
 channels=["SMS","WHATSAPP"] if p.get("channel")=="BOTH" else [p.get("channel")]
 count=0
 if p.get("consent"):
  for ch in channels:
   if ch in ["SMS","WHATSAPP"]:
    d.add(Message(school_id=u.school_id,channel=ch,recipient=p["phone"],body=f"{result['school']}: An approved academic report is available. Please sign in to the parent portal or contact the school office.",status="QUEUED"));count+=1
 d.commit();return {"status":"RELEASED","queued":count}
