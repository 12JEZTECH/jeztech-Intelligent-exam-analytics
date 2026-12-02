"""Additive, school-scoped assessment analytics."""
from pydantic import BaseModel, Field
from .main import app, dbdep, roles, Depends, Session, Exam, Attempt, Answer, Question, ExamQuestion, Learner, HTTPException
from .exam_studio import Generate, generate
staff = roles("SCHOOL_ADMIN", "TEACHER", "DOS", "PRINCIPAL")

@app.post("/api/ai/exams/generate-paper")
def generate_paper(x: Generate, d: Session=Depends(dbdep), u=Depends(staff)):
    return generate(x,d,u)

@app.get("/api/analytics/exams/{exam_id}/awards")
def awards(exam_id: str, d: Session=Depends(dbdep), u=Depends(staff)):
    if not d.query(Exam).filter_by(id=exam_id,school_id=u.school_id).first():
        raise HTTPException(404,"Exam not found")
    rows=d.query(Attempt,Learner).join(Learner,Attempt.learner_id==Learner.id).filter(Attempt.exam_id==exam_id,Attempt.school_id==u.school_id,Learner.school_id==u.school_id,Attempt.status=="MARKED",Attempt.maximum>0).all()
    best={}
    for a,l in rows:
        pct=round(100*a.score/a.maximum,2)
        if l.id not in best or pct>best[l.id]["percentage"]:
            best[l.id]={"learner_id":l.id,"name":l.first_name+" "+l.last_name,"gender":l.gender,"percentage":pct}
    ranked=sorted(best.values(),key=lambda x:(-x["percentage"],x["learner_id"]))
    return {"basis":"Best completed attempt per learner","overall":ranked[:10],"boys":[x for x in ranked if x["gender"].lower() in ("male","boy","m")][:10],"girls":[x for x in ranked if x["gender"].lower() in ("female","girl","f")][:10]}

@app.get("/api/analytics/exams/{exam_id}/question-analysis")
def question_analysis(exam_id: str,d: Session=Depends(dbdep),u=Depends(staff)):
    if not d.query(Exam).filter_by(id=exam_id,school_id=u.school_id).first():
        raise HTTPException(404,"Exam not found")
    qs=d.query(Question).join(ExamQuestion,ExamQuestion.question_id==Question.id).filter(ExamQuestion.exam_id==exam_id,Question.school_id==u.school_id).distinct().all()
    out=[]
    for q in qs:
        answers=d.query(Answer).join(Attempt,Attempt.id==Answer.attempt_id).filter(Attempt.exam_id==exam_id,Attempt.school_id==u.school_id,Attempt.status=="MARKED",Answer.question_id==q.id,Answer.awarded.isnot(None)).all()
        pct=round(100*sum(a.awarded for a in answers)/(len(answers)*q.marks),2) if answers and q.marks>0 else None
        out.append({"question_id":q.id,"topic":q.topic,"subject":q.subject,"graded_responses":len(answers),"percentage":pct,"remediation":pct is not None and pct<50})
    return out

class KJSEAInput(BaseModel):
    kpsea:float=Field(ge=0,le=100)
    sba:float=Field(ge=0,le=100)
    kjsea:float=Field(ge=0,le=100)

@app.post("/api/analytics/kjsea/composite")
def composite(x:KJSEAInput,u=Depends(staff)):
    return {"percentage":round(.2*x.kpsea+.2*x.sba+.6*x.kjsea,2),"weights":{"kpsea":20,"sba":20,"kjsea":60},"advisory":True,"note":"Requested calculation; verify official rules before placement."}
