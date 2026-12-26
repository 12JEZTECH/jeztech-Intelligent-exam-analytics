import secrets,hashlib
from datetime import datetime,timezone,timedelta
from .main import app,Base,engine,dbdep,roles,Depends,HTTPException,Session,Mapped,mapped_column,String,JSON,User,School,BaseModel,Field,pwd,make_token
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
class Invite(Base):
    __tablename__="jz_user_invites"
    digest:Mapped[str]=mapped_column(String(64),primary_key=True)
    school_id:Mapped[str]=mapped_column(String(36),index=True)
    details:Mapped[dict]=mapped_column(JSON)
Base.metadata.create_all(engine)
class Issue(BaseModel):
    email:str=Field(max_length=200)
    role:str
class Redeem(BaseModel):
    school_code:str
    invitation:str=Field(min_length=20,max_length=200)
    name:str=Field(min_length=2,max_length=200)
    email:str=Field(max_length=200)
    password:str=Field(min_length=10,max_length=72)
def digest(v):return hashlib.sha256(v.encode()).hexdigest()
@app.post("/api/v1/invitations")
def issue(x:Issue,d:Session=Depends(dbdep),u=Depends(roles("SCHOOL_ADMIN"))):
    email=x.email.strip().lower()
    if email.count("@")!=1 or not all(email.split("@")) or x.role not in {"TEACHER","DOS","PRINCIPAL","SECRETARY","STUDENT","PARENT"}:raise HTTPException(422,"Valid email and role required")
    if d.query(User).filter(func.lower(User.email)==email).first():raise HTTPException(409,"Email already registered")
    token=secrets.token_urlsafe(32)
    d.add(Invite(digest=digest(token),school_id=u.school_id,details={"email":email,"role":x.role,"issuer":u.id,"expires":(datetime.now(timezone.utc)+timedelta(hours=24)).isoformat(),"used":False}));d.commit()
    return {"invitation":token,"school_code":d.get(School,u.school_id).code,"expires_in_hours":24}
@app.post("/api/v1/auth/register-user")
def redeem(x:Redeem,d:Session=Depends(dbdep)):
    i=d.query(Invite).filter_by(digest=digest(x.invitation.strip())).with_for_update().first()
    email=x.email.strip().lower()
    if not i or i.details["used"] or datetime.fromisoformat(i.details["expires"])<=datetime.now(timezone.utc) or i.details["email"]!=email:raise HTTPException(403,"Invalid or expired invitation")
    school=d.get(School,i.school_id)
    if not school or school.code!=x.school_code.strip() or len(x.password.encode())>72:raise HTTPException(422,"Invalid institution code or password")
    if d.query(User).filter(func.lower(User.email)==email).first():raise HTTPException(409,"Email already registered")
    u=User(school_id=i.school_id,name=x.name.strip(),email=email,password_hash=pwd.hash(x.password),role=i.details["role"])
    d.add(u);i.details={**i.details,"used":True}
    try:d.commit()
    except IntegrityError:d.rollback();raise HTTPException(409,"Registration conflict")
    return {"access_token":make_token(u),"user":{"name":u.name,"role":u.role}}
