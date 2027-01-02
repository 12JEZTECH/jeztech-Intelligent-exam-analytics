from .main import app,Base,engine,dbdep,roles,Depends,Session,Mapped,mapped_column,String,Exam
from sqlalchemy import text
from datetime import datetime
from zoneinfo import ZoneInfo
class ExamYear(Base):
    __tablename__="jz_exam_years"
    exam_id:Mapped[str]=mapped_column(String(36),primary_key=True)
    school_id:Mapped[str]=mapped_column(String(36),index=True)
    year:Mapped[int]
Base.metadata.create_all(engine)
staff=roles("SCHOOL_ADMIN","DOS","PRINCIPAL","TEACHER")
def current_year():return datetime.now(ZoneInfo("Africa/Nairobi")).year
@app.get("/api/v1/academic-years")
def years(d:Session=Depends(dbdep),u=Depends(staff)):
    n=datetime.now(ZoneInfo("Africa/Nairobi"))
    records={x.exam_id:x.year for x in d.query(ExamYear).filter_by(school_id=u.school_id)}
    return {"current_year":n.year,"server_time":n.isoformat(),"timezone":"Africa/Nairobi","exams":[{"id":e.id,"title":e.title,"year":records.get(e.id),"status":e.status} for e in d.query(Exam).filter_by(school_id=u.school_id)]}
