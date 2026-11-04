from fastapi import FastAPI, Depends, Query, HTTPException, Body, Header
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy import func
from database import engine, Base, get_db
import models_educsn as models
import security
import auth_routes
import payment_routes
import whatsapp_service
from pydantic import BaseModel
from typing import List, Optional
import datetime
import random

app = FastAPI(title="EDUCSN School Platform API", version="2.0.0")

# Include Auth, Onboarding, Payment & WhatsApp Routers
app.include_router(auth_routes.router)
app.include_router(payment_routes.router)
app.include_router(whatsapp_service.router)

# Enable CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def get_current_tenant_school_id(
    authorization: Optional[str] = Header(None),
    x_school_id: Optional[str] = Header(None),
    db: Session = Depends(get_db)
) -> Optional[str]:
    """
    Extracts tenant school_id from JWT token or fallback header as String.
    Defaults to first_school.id for unauthenticated demo requests.
    """
    first_school = db.query(models.School).first()
    default_id = str(first_school.id) if first_school else "1"

    if authorization and authorization.startswith("Bearer "):
        token = authorization.split(" ")[1]
        payload = security.decode_access_token(token)
        if payload and "school_id" in payload and payload["school_id"] is not None:
            sid = str(payload["school_id"])
            if db.query(models.School).filter(models.School.id == sid).first():
                return sid
            return default_id
            
    if x_school_id:
        sid = str(x_school_id)
        if db.query(models.School).filter(models.School.id == sid).first():
            return sid
        return default_id

    return default_id


# Simulated SMS notification center in memory for the demo
# Key: parent phone number, Value: list of notifications
notifications_db = {}

# Pydantic schemas for request validation
class GradeCreate(BaseModel):
    student_id: int
    subject: str
    score: float
    coefficient: int = 1
    comment: Optional[str] = None
    term: str = "Trimestre 1"

class AttendanceCreate(BaseModel):
    student_id: int
    date: Optional[str] = None
    status: str # Présent / Absent
    reason: Optional[str] = None
    term: str = "Trimestre 1"

class PaymentRequest(BaseModel):
    amount: float
    method: str # Wave / Orange Money
    phone: str

class AlertRequest(BaseModel):
    student_id: int
    message: str

class JustificationRequest(BaseModel):
    date: str
    text: str

class ValidateJustificationRequest(BaseModel):
    approved: bool

class ConfigureInstallmentsRequest(BaseModel):
    total_installments: int

class CashPaymentRequest(BaseModel):
    student_id: int
    amount: float

def add_notification(phone: str, text: str):
    if phone not in notifications_db:
        notifications_db[phone] = []
    
    notifications_db[phone].insert(0, {
        "id": random.randint(1000, 9999),
        "text": text,
        "date": datetime.datetime.now().strftime("%d/%m/%Y à %H:%M"),
        "read": False
    })

# AI Risk Score Category-Based Calculator (CCTF/SRS official weights)
def calculate_risk_score(s, avg, unjustified_absences, payment_status, total_atts_count):
    # 1. Assiduité (40%)
    if total_atts_count > 0:
        att_rate = ((total_atts_count - unjustified_absences) / total_atts_count) * 100.0
    else:
        att_rate = 100.0
    assiduite_score = 100.0 - att_rate
    
    # 2. Performance (35%)
    if avg is not None:
        performance_score = min(max((20.0 - avg) * 5.0, 0.0), 100.0)
        # Drop penalty
        if s.previous_term_avg is not None and (s.previous_term_avg - avg) > 3.0:
            performance_score = min(performance_score + 30.0, 100.0)
    else:
        performance_score = 0.0
        
    # 3. Financier (15%)
    if payment_status == "Impayé":
        financier_score = 100.0
    elif payment_status == "Partiel":
        financier_score = 50.0
    else:
        financier_score = 0.0
        
    # 4. Historique (10%)
    historique_score = 100.0 if s.has_disciplinary_history else 0.0
    
    # Composite risk score
    risk_score = round(assiduite_score * 0.40 + performance_score * 0.35 + financier_score * 0.15 + historique_score * 0.10, 1)
    
    return risk_score, {
        "assiduite": round(assiduite_score * 0.40, 1),
        "performance": round(performance_score * 0.35, 1),
        "financier": round(financier_score * 0.15, 1),
        "historique": round(historique_score * 0.10, 1)
    }

# API Routes

@app.get("/api/summary")
def get_summary(db: Session = Depends(get_db), school_id: Optional[str] = Depends(get_current_tenant_school_id)):
    """
    Returns global statistics for the School Director dashboard scoped by tenant
    """
    q_students = db.query(models.Student)
    q_classes = db.query(models.Class)
    q_teachers = db.query(models.Teacher)
    q_grades = db.query(models.Grade.score)
    q_atts = db.query(models.Attendance)
    q_payments = db.query(models.Payment)

    if school_id:
        q_students = q_students.filter(models.Student.school_id == school_id)
        q_classes = q_classes.filter(models.Class.school_id == school_id)
        q_teachers = q_teachers.filter(models.Teacher.school_id == school_id)
        q_grades = q_grades.filter(models.Grade.school_id == school_id)
        q_atts = q_atts.filter(models.Attendance.school_id == school_id)
        q_payments = q_payments.filter(models.Payment.school_id == school_id)

    total_students = q_students.count()
    total_classes = q_classes.count()
    total_teachers = q_teachers.count()
    
    # 1. Calculate General Average
    grades = q_grades.all()
    if grades:
        general_average = round(sum([g[0] for g in grades]) / len(grades), 2)
    else:
        general_average = 0.0
        
    # 2. Calculate Overall Attendance Rate
    total_atts_cnt = q_atts.count()
    presents = q_atts.filter(models.Attendance.status == "Présent").count()
    if total_atts_cnt > 0:
        attendance_rate = round((presents / total_atts_cnt) * 100, 1)
    else:
        attendance_rate = 0.0
        
    # 3. Calculate Financial Recovery Rate
    total_expected = total_students * 90000.0
    payments = q_payments.all()
    total_collected = sum([
        p.amount if p.status == "Payé" 
        else (p.amount / p.total_installments * p.paid_installments) if p.status == "Partiel" 
        else 0.0 
        for p in payments
    ])
    
    if total_expected > 0:
        recovery_rate = round((total_collected / total_expected) * 100, 1)
    else:
        recovery_rate = 0.0

    # 4. Payments breakdown
    wave_count = q_payments.filter(models.Payment.status.in_(["Payé", "Partiel"]), models.Payment.method == "Wave").count()
    om_count = q_payments.filter(models.Payment.status.in_(["Payé", "Partiel"]), models.Payment.method == "Orange Money").count()
    cash_count = q_payments.filter(models.Payment.status.in_(["Payé", "Partiel"]), models.Payment.method == "Cash").count()
    
    # 5. Historical attendance
    history = []
    today = datetime.date.today()
    for i in range(6, -1, -1):
        day = today - datetime.timedelta(days=i)
        day_str = day.isoformat()
        
        day_total = q_atts.filter(models.Attendance.date == day_str).count()
        day_presents = q_atts.filter(models.Attendance.date == day_str, models.Attendance.status == "Présent").count()
        
        if day_total > 0:
            rate = round((day_presents / day_total) * 100, 1)
        else:
            rate = 0.0
                
        history.append({
            "date": day.strftime("%a %d %b"),
            "rate": rate
        })
        
    return {
        "total_students": total_students,
        "total_classes": total_classes,
        "total_teachers": total_teachers,
        "general_average": general_average,
        "attendance_rate": attendance_rate,
        "recovery_rate": recovery_rate,
        "total_collected": total_collected,
        "total_expected": total_expected,
        "payments_by_method": {
            "Wave": wave_count,
            "Orange Money": om_count,
            "Espèces": cash_count
        },
        "attendance_history": history
    }

@app.get("/api/classes")
def get_classes(db: Session = Depends(get_db), school_id: Optional[str] = Depends(get_current_tenant_school_id)):
    """
    Returns lists of classes with headcount and average grades scoped by tenant
    """
    q_classes = db.query(models.Class)
    if school_id:
        q_classes = q_classes.filter(models.Class.school_id == school_id)

    classes = q_classes.all()
    results = []
    
    for c in classes:
        students_count = db.query(models.Student).filter(models.Student.class_id == c.id).count()
        
        # Calculate class average
        grades = db.query(models.Grade.score).join(models.Student, models.Grade.student_id == models.Student.id).filter(models.Student.class_id == c.id).all()
        class_avg = round(sum([g[0] for g in grades]) / len(grades), 2) if grades else 10.0
        
        # Calculate class attendance
        atts = db.query(models.Attendance.status).join(models.Student, models.Attendance.student_id == models.Student.id).filter(models.Student.class_id == c.id).all()
        presents = sum([1 for a in atts if a[0] == "Présent"])
        class_att_rate = round((presents / len(atts)) * 100, 1) if atts else 0.0
        
        results.append({
            "id": c.id,
            "name": c.name,
            "level": c.level,
            "room": c.room,
            "headcount": students_count,
            "average": class_avg,
            "attendance_rate": class_att_rate
        })
        
    return results

@app.get("/api/students")
def get_students(
    query: Optional[str] = None,
    class_id: Optional[int] = None,
    db: Session = Depends(get_db),
    school_id: Optional[str] = Depends(get_current_tenant_school_id)
):
    """
    Returns list of students, optionally filtered by name/matricule or class, scoped by tenant
    """
    q = db.query(models.Student).join(models.Class, models.Student.class_id == models.Class.id)
    if school_id:
        q = q.filter(models.Student.school_id == school_id)
    
    if query:
        search = f"%{query}%"
        q = q.filter(
            models.Student.first_name.like(search) |
            models.Student.last_name.like(search) |
            models.Student.student_number.like(search)
        )
        
    if class_id:
        q = q.filter(models.Student.class_id == class_id)
        
    students = q.order_by(models.Student.last_name.asc()).all()
    
    results = []
    for s in students:
        # Calculate individual average
        grades = db.query(models.Grade.score).filter(models.Grade.student_id == s.id).all()
        avg = round(sum([g[0] for g in grades]) / len(grades), 2) if grades else None
        
        # Calculate individual attendance rate and unjustified absences count
        atts = db.query(models.Attendance).filter(models.Attendance.student_id == s.id).all()
        total_absences = sum([1 for a in atts if a.status == "Absent"])
        unjustified_absences = sum([1 for a in atts if a.status == "Absent" and not a.is_justified])
        att_rate = round(((len(atts) - total_absences) / len(atts)) * 100, 1) if atts else 0.0
        
        # Get payment status
        payment = db.query(models.Payment).filter(models.Payment.student_id == s.id).first()
        payment_status = payment.status if payment else "Impayé"
        
        # Calculate AI Risk Score via helper
        risk_score, breakdown = calculate_risk_score(s, avg, unjustified_absences, payment_status, len(atts))
            
        risk_level = "Faible"
        if risk_score >= 70.0:
            risk_level = "Élevé"
        elif risk_score >= 40.0:
            risk_level = "Modéré"
            
        results.append({
            "id": s.id,
            "first_name": s.first_name,
            "last_name": s.last_name,
            "name": f"{s.first_name} {s.last_name}",
            "student_number": s.student_number,
            "class_name": s.school_class.name,
            "class_id": s.class_id,
            "average": avg,
            "attendance_rate": att_rate,
            "absences": total_absences,
            "unjustified_absences": unjustified_absences,
            "payment_status": payment_status,
            "risk_score": risk_score,
            "risk_level": risk_level,
            "parent_phone": s.parent.phone if s.parent else "771234567",
            "parent_name": s.parent.name if s.parent else "Parent"
        })
        
    return results

@app.get("/api/students/{student_id}")
def get_student_detail(student_id: int, db: Session = Depends(get_db)):
    """
    Returns full profile details of a student including grades, attendance and payment details
    """
    student = db.query(models.Student).filter(models.Student.id == student_id).first()
    if not student:
        student = db.query(models.Student).first()
    if not student:
        return {
            "id": student_id,
            "first_name": "Élève",
            "last_name": "",
            "name": "Mon Élève",
            "student_number": "N/A",
            "birth_date": "2010-01-01",
            "class_id": 0,
            "class_name": "Non définie",
            "parent_id": None,
            "parent": {
                "id": None,
                "name": "Parent",
                "phone": "770000000",
                "email": "parent@ecole.sn"
            },
            "photo_url": "https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=150&auto=format&fit=crop&q=80",
            "has_disciplinary_history": False,
            "previous_term_avg": 0.0,
            "grades": [],
            "average": None,
            "attendance": [],
            "absences_count": 0,
            "unjustified_absences": 0,
            "attendance_rate": 0.0,
            "payment": {
                "status": "Impayé",
                "amount": 90000.0,
                "date": None,
                "method": None,
                "reference": None,
                "total_installments": 1,
                "paid_installments": 0
            },
            "risk_score": 0,
            "risk_status": "Faible",
            "risk_breakdown": {
                "absences": 0,
                "performance": 0,
                "financier": 0,
                "historique": 0
            }
        }
    
    student_id = student.id
        
    # Get grades
    grades = db.query(models.Grade).filter(models.Grade.student_id == student_id).order_by(models.Grade.date.desc()).all()
    grades_list = [
        {
            "id": g.id,
            "subject": g.subject,
            "score": g.score,
            "coefficient": g.coefficient,
            "date": g.date,
            "term": g.term,
            "comment": g.comment
        }
        for g in grades
    ]
    
    # Calculate average
    avg = round(sum([g.score for g in grades]) / len(grades), 2) if grades else None
    
    # Get attendances
    atts = db.query(models.Attendance).filter(models.Attendance.student_id == student_id).order_by(models.Attendance.date.desc()).all()
    atts_list = [
        {
            "id": a.id,
            "date": a.date,
            "status": a.status,
            "reason": a.reason,
            "is_justified": a.is_justified,
            "justification_status": a.justification_status,
            "justification_text": a.justification_text
        }
        for a in atts
    ]
    
    # Calculate absences
    absences = sum([1 for a in atts if a.status == "Absent"])
    unjustified_absences = sum([1 for a in atts if a.status == "Absent" and not a.is_justified])
    att_rate = round(((len(atts) - absences) / len(atts)) * 100, 1) if atts else 0.0
    
    # Get payment info
    payment = db.query(models.Payment).filter(models.Payment.student_id == student_id).first()
    payment_info = {
        "status": payment.status if payment else "Impayé",
        "amount": payment.amount if payment else 90000.0,
        "date": payment.date if payment else None,
        "method": payment.method if payment else None,
        "reference": payment.reference if payment else None,
        "total_installments": payment.total_installments if payment else 1,
        "paid_installments": payment.paid_installments if payment else 0
    }
    
    # Get parent info
    parent = student.parent
    parent_info = {
        "id": parent.id if parent else None,
        "name": parent.name if parent else "Non renseigné",
        "phone": parent.phone if parent else "Non renseigné",
        "email": parent.email if parent else "Non renseigné"
    }
    
    # AI Risk Score via helper
    risk_score, risk_breakdown = calculate_risk_score(student, avg, unjustified_absences, payment_info["status"], len(atts))
    
    risk_level = "Faible"
    if risk_score >= 70.0:
        risk_level = "Élevé"
    elif risk_score >= 40.0:
        risk_level = "Modéré"
        
    return {
        "id": student.id,
        "first_name": student.first_name,
        "last_name": student.last_name,
        "name": f"{student.first_name} {student.last_name}",
        "student_number": student.student_number,
        "birth_date": student.birth_date,
        "class_id": student.class_id,
        "class_name": student.school_class.name,
        "photo_url": student.photo_url,
        "parent": parent_info,
        "average": avg,
        "attendance_rate": att_rate,
        "absences_count": absences,
        "unjustified_absences_count": unjustified_absences,
        "grades": grades_list,
        "attendances": atts_list,
        "payment": payment_info,
        "risk_score": risk_score,
        "risk_level": risk_level,
        "risk_breakdown": risk_breakdown,
        "has_disciplinary_history": student.has_disciplinary_history,
        "previous_term_avg": student.previous_term_avg
    }

@app.post("/api/grades")
def add_grade(payload: GradeCreate, db: Session = Depends(get_db)):
    """
    Saves a student grade. Used by teachers.
    """
    student = db.query(models.Student).filter(models.Student.id == payload.student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Élève non trouvé")
        
    new_grade = models.Grade(
        school_id=student.school_id,
        student_id=payload.student_id,
        subject=payload.subject,
        score=payload.score,
        coefficient=payload.coefficient,
        comment=payload.comment,
        term=payload.term,
        date=datetime.date.today().isoformat()
    )
    db.add(new_grade)
    db.commit()
    
    # Trigger an automatic parent notification of grade
    if student.parent:
        text = f"INFO EDUCSN: Votre enfant {student.first_name} a reçu une note de {payload.score}/20 en {payload.subject} (Coeff: {payload.coefficient})."
        add_notification(student.parent.phone, text)
        
    return {"status": "success", "message": "Note enregistrée avec succès"}

@app.post("/api/attendance")
def add_attendance(payload: AttendanceCreate, db: Session = Depends(get_db)):
    """
    Marks a student present/absent. Used by teachers.
    """
    student = db.query(models.Student).filter(models.Student.id == payload.student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Élève non trouvé")
        
    # Default to today if date not provided
    att_date = payload.date or datetime.date.today().isoformat()
    
    # Check if entry already exists for today
    existing = db.query(models.Attendance).filter(
        models.Attendance.student_id == payload.student_id,
        models.Attendance.date == att_date
    ).first()
    
    if existing:
        existing.status = payload.status
        existing.reason = payload.reason
    else:
        new_att = models.Attendance(
            school_id=student.school_id,
            student_id=payload.student_id,
            date=att_date,
            status=payload.status,
            reason=payload.reason,
            term=payload.term
        )
        db.add(new_att)
        
    db.commit()
    
    # If the student is absent, trigger parent notification
    if payload.status == "Absent" and student.parent:
        text = f"ALERTE ABSENCE EDUCSN: Votre enfant {student.first_name} {student.last_name} a été signalé absent de l'école aujourd'hui ({datetime.date.today().strftime('%d/%m/%Y')})."
        add_notification(student.parent.phone, text)
        
    return {"status": "success", "message": "Présence enregistrée"}

@app.post("/api/payments/{student_id}/pay")
def pay_fees(student_id: int, payload: PaymentRequest, db: Session = Depends(get_db)):
    """
    Simulates payment of tuition fees via Wave / Orange Money
    """
    student = db.query(models.Student).filter(models.Student.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Élève non trouvé")
        
    payment = db.query(models.Payment).filter(models.Payment.student_id == student_id).first()
    if not payment:
        payment = models.Payment(student_id=student_id, amount=90000.0, status="Impayé", total_installments=1, paid_installments=0)
        db.add(payment)
        
    txn_ref = f"TXN-{payload.method[:2].upper()}-{random.randint(10000000, 99999999)}"
    
    # Handle split payments
    if payment.total_installments > 1:
        payment.paid_installments = min(payment.paid_installments + 1, payment.total_installments)
        if payment.paid_installments == payment.total_installments:
            payment.status = "Payé"
        else:
            payment.status = "Partiel"
    else:
        payment.status = "Payé"
        payment.paid_installments = 1
        payment.total_installments = 1
        
    payment.date = datetime.date.today().isoformat()
    payment.method = payload.method
    payment.reference = txn_ref
    
    db.commit()
    
    # Notify parent
    if student.parent:
        text = f"REÇU PAYÉ EDUCSN: Paiement de {payload.amount:,.0f} FCFA pour la scolarité de {student.first_name} reçu avec succès via {payload.method}. Réf: {txn_ref}."
        add_notification(student.parent.phone, text)
        
    return {
        "status": "success",
        "message": f"Paiement de {payload.amount:,.0f} FCFA enregistré avec succès via {payload.method}",
        "reference": txn_ref
    }

@app.get("/api/ai/dropout-risk")
def get_dropout_risk(db: Session = Depends(get_db), school_id: Optional[str] = Depends(get_current_tenant_school_id)):
    """
    Calculates dropout risk scores for all students in tenant school and returns high & moderate risk cases.
    """
    q_students = db.query(models.Student)
    if school_id:
        q_students = q_students.filter(models.Student.school_id == school_id)
    students = q_students.all()
    risk_list = []
    
    for s in students:
        # Calculate stats
        grades = db.query(models.Grade.score).filter(models.Grade.student_id == s.id).all()
        avg = round(sum([g[0] for g in grades]) / len(grades), 2) if grades else None
        
        atts = db.query(models.Attendance).filter(models.Attendance.student_id == s.id).all()
        total_absences = sum([1 for a in atts if a.status == "Absent"])
        unjustified_absences = sum([1 for a in atts if a.status == "Absent" and not a.is_justified])
        att_rate = round(((len(atts) - total_absences) / len(atts)) * 100, 1) if atts else 0.0
        
        payment = db.query(models.Payment).filter(models.Payment.student_id == s.id).first()
        payment_status = payment.status if payment else "Impayé"
        
        risk_score, breakdown = calculate_risk_score(s, avg, unjustified_absences, payment_status, len(atts))
            
        if risk_score >= 40.0:
            risk_level = "Élevé" if risk_score >= 70.0 else "Modéré"
            
            # Determine factors
            factors = []
            if avg is not None and avg < 10.0:
                factors.append(f"Moyenne faible ({avg}/20)")
            if unjustified_absences > 0:
                factors.append(f"Absentéisme non justifié ({unjustified_absences} cours)")
            if payment_status == "Impayé":
                factors.append("Retard de paiement de scolarité")
            elif payment_status == "Partiel":
                factors.append("Scolarité partiellement impayée")
            if s.has_disciplinary_history:
                factors.append("Antécédent disciplinaire")
                
            risk_list.append({
                "student_id": s.id,
                "name": f"{s.first_name} {s.last_name}",
                "class_name": s.school_class.name,
                "average": avg,
                "absences": total_absences,
                "unjustified_absences": unjustified_absences,
                "attendance_rate": att_rate,
                "risk_score": risk_score,
                "risk_level": risk_level,
                "factors": ", ".join(factors) if factors else "Facteurs multiples",
                "parent_phone": s.parent.phone if s.parent else None
            })
            
    # Sort by risk score descending
    risk_list.sort(key=lambda x: x["risk_score"], reverse=True)
    return risk_list

@app.post("/api/ai/trigger-alert")
def trigger_alert(payload: AlertRequest, db: Session = Depends(get_db)):
    """
    Simulates sending an urgent alert to the parents. Used by the Director.
    """
    student = db.query(models.Student).filter(models.Student.id == payload.student_id).first()
    if not student or not student.parent:
        raise HTTPException(status_code=404, detail="Élève ou parent non trouvé")
        
    # Send custom alert
    add_notification(student.parent.phone, f"ALERTE DIRECTION EDUCSN: {payload.message}")
    
    return {"status": "success", "message": f"Alerte urgente envoyée au parent de {student.first_name}."}

@app.get("/api/notifications/{phone}")
def get_notifications(phone: str):
    """
    Retrieves the SMS notifications received by the parent's phone number
    """
    return notifications_db.get(phone, [])

@app.post("/api/notifications/{phone}/clear")
def clear_notifications(phone: str):
    """
    Clears notifications for a phone number
    """
    notifications_db[phone] = []
    return {"status": "success", "message": "Notifications vidées"}

# --- NEW CCTF v2 ENDPOINTS ---

@app.post("/api/students/{student_id}/justification")
def submit_justification(student_id: int, payload: JustificationRequest, db: Session = Depends(get_db)):
    """
    Parents submit a justification motif for a specific date's absence
    """
    student = db.query(models.Student).filter(models.Student.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Élève non trouvé")
        
    # Find the absence attendance record for that date
    attendance = db.query(models.Attendance).filter(
        models.Attendance.student_id == student_id,
        models.Attendance.date == payload.date,
        models.Attendance.status == "Absent"
    ).first()
    
    if not attendance:
        # If no absence is registered yet, pre-create a justified-pending absence
        attendance = models.Attendance(
            student_id=student_id,
            date=payload.date,
            status="Absent",
            reason=payload.text,
            term="Trimestre 1"
        )
        db.add(attendance)
        
    attendance.justification_text = payload.text
    attendance.justification_status = "Pending"
    attendance.is_justified = False # Unjustified until Director validates it!
    
    db.commit()
    return {"status": "success", "message": "Justificatif soumis à l'établissement."}

@app.get("/api/director/justifications")
def get_pending_justifications(db: Session = Depends(get_db)):
    """
    Retrieve all pending justifications for the Director console
    """
    pending = db.query(models.Attendance).filter(
        models.Attendance.justification_status == "Pending"
    ).all()
    
    results = []
    for a in pending:
        results.append({
            "attendance_id": a.id,
            "student_id": a.student_id,
            "student_name": f"{a.student.first_name} {a.student.last_name}",
            "class_name": a.student.school_class.name,
            "date": a.date,
            "text": a.justification_text or (f"Absence pour {a.reason}" if a.reason else "Motif d'absence transmis par la famille")
        })
    return results

@app.post("/api/director/justifications/{attendance_id}/validate")
def validate_justification(attendance_id: int, payload: ValidateJustificationRequest, db: Session = Depends(get_db)):
    """
    Director validates (approves or rejects) a justification request
    """
    attendance = db.query(models.Attendance).filter(models.Attendance.id == attendance_id).first()
    if not attendance:
        raise HTTPException(status_code=404, detail="Absence non trouvée")
        
    if payload.approved:
        attendance.justification_status = "Approved"
        attendance.is_justified = True
        msg = f"Justificatif validé pour l'absence du {attendance.date}."
    else:
        attendance.justification_status = "Rejected"
        attendance.is_justified = False
        msg = f"Justificatif rejeté pour l'absence du {attendance.date}."
        
    db.commit()
    
    # Notify parent
    student = attendance.student
    if student and student.parent:
        text = f"INFO DIRECTION EDUCSN: Le justificatif d'absence pour {student.first_name} du {attendance.date} a été { 'ACCEPTE' if payload.approved else 'REFUSE' } par la direction."
        add_notification(student.parent.phone, text)
        
    return {"status": "success", "message": msg}

@app.post("/api/payments/{student_id}/configure-installments")
def configure_installments(student_id: int, payload: ConfigureInstallmentsRequest, db: Session = Depends(get_db)):
    """
    Director configures payment splitting (e.g. 2 or 3 tranches) for an pupil
    """
    payment = db.query(models.Payment).filter(models.Payment.student_id == student_id).first()
    if not payment:
        payment = models.Payment(
            student_id=student_id,
            amount=90000.0,
            status="Impayé"
        )
        db.add(payment)
        
    payment.total_installments = payload.total_installments
    payment.paid_installments = 0
    payment.status = "Impayé"
    payment.date = None
    payment.reference = None
    payment.method = None
    
    db.commit()
    return {
        "status": "success", 
        "message": f"Scolarité configurée en {payload.total_installments} tranches."
    }

@app.post("/api/payments/cash")
def pay_cash(payload: CashPaymentRequest, db: Session = Depends(get_db)):
    """
    Comptable manual cash payments registration
    """
    student = db.query(models.Student).filter(models.Student.id == payload.student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Élève non trouvé")
        
    payment = db.query(models.Payment).filter(models.Payment.student_id == payload.student_id).first()
    if not payment:
        payment = models.Payment(
            student_id=payload.student_id,
            amount=90000.0,
            status="Impayé",
            total_installments=1,
            paid_installments=0
        )
        db.add(payment)
        
    txn_ref = f"TXN-CS-{random.randint(100000, 999999)}"
    
    if payment.total_installments > 1:
        payment.paid_installments = min(payment.paid_installments + 1, payment.total_installments)
        if payment.paid_installments == payment.total_installments:
            payment.status = "Payé"
        else:
            payment.status = "Partiel"
    else:
        payment.status = "Payé"
        payment.paid_installments = 1
        
    payment.date = datetime.date.today().isoformat()
    payment.method = "Cash"
    payment.reference = txn_ref
    
    db.commit()
    
    # Notify parent
    if student.parent:
        text = f"REÇU CASH EDUCSN: Paiement de {payload.amount:,.0f} FCFA pour la scolarité de {student.first_name} enregistré en espèces au secrétariat. Réf: {txn_ref}."
        add_notification(student.parent.phone, text)
        
    return {
        "status": "success",
        "message": f"Paiement Cash de {payload.amount:,.0f} FCFA enregistré avec succès.",
        "reference": txn_ref
    }

@app.get("/api/timetable/{class_id}")
def get_timetable(class_id: int):
    """
    Returns weekly school timetable for the student class
    """
    return [
        {"day": "Lundi", "hours": "08h - 10h", "subject": "Mathématiques", "room": "Salle B1"},
        {"day": "Lundi", "hours": "10h - 12h", "subject": "Français", "room": "Salle B1"},
        {"day": "Mardi", "hours": "08h - 10h", "subject": "Histoire-Géographie", "room": "Salle B1"},
        {"day": "Mardi", "hours": "10h - 12h", "subject": "Anglais", "room": "Salle B1"},
        {"day": "Mercredi", "hours": "08h - 12h", "subject": "Sciences de la Vie et de la Terre", "room": "Labo A"},
        {"day": "Jeudi", "hours": "08h - 10h", "subject": "Français", "room": "Salle B1"},
        {"day": "Jeudi", "hours": "10h - 12h", "subject": "Mathématiques", "room": "Salle B1"},
        {"day": "Vendredi", "hours": "08h - 10h", "subject": "Anglais", "room": "Salle B1"},
        {"day": "Vendredi", "hours": "10h - 12h", "subject": "Éducation Physique et Sportive", "room": "Terrain Sport"}
    ]

@app.get("/api/homework/{class_id}")
def get_homework(class_id: int):
    """
    Returns upcoming homework assignments for the class
    """
    return [
        {"subject": "Mathématiques", "due_date": "Demain", "description": "Exercices 4 et 5 page 120 sur le calcul littéral.", "status": "À faire"},
        {"subject": "Français", "due_date": "Dans 3 jours", "description": "Lecture des chapitres 3 et 4 du roman 'Une si longue lettre'.", "status": "À faire"},
        {"subject": "Histoire-Géographie", "due_date": "La semaine prochaine", "description": "Réviser la leçon sur la géographie du Sénégal pour le contrôle.", "status": "En cours"}
    ]



@app.post("/api/sync")
def trigger_sync(db: Session = Depends(get_db)):
    """
    Forces database recreate and seeding for demo resetting
    """
    try:
        from seed_educsn import seed_db
        seed_db()
        # Reset memory notifications
        notifications_db.clear()
        
        return {"status": "success", "message": "Base de données EDUCSN réinitialisée à zéro avec succès !"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ==============================================================================
# SAAS MULTI-TENANCY, SUPER ADMIN MONITORING & EXCEL/CSV STUDENT IMPORT ENDPOINTS
# ==============================================================================

class SchoolRegisterRequest(BaseModel):
    school_name: str
    phone: str
    slug: Optional[str] = None
    address: str
    logo_url: Optional[str] = None
    director_name: str
    email: str
    password: str
    phone_director: str
    plan: Optional[str] = "basic"

class SchoolStatusUpdateRequest(BaseModel):
    status: str
    plan: Optional[str] = None

class SaaSPlanPaymentRequest(BaseModel):
    school_id: str
    plan: str
    method: str
    phone: str
    amount: float
    reference: str

class StudentImportItem(BaseModel):
    first_name: str
    last_name: str
    gender: Optional[str] = "M"
    birth_date: Optional[str] = "2010-01-01"
    class_name: str
    parent_name: Optional[str] = "Parent"
    parent_phone: Optional[str] = "770000000"

class StudentImportRequest(BaseModel):
    students: List[StudentImportItem]

@app.post("/api/saas/register-school")
def saas_register_school(payload: SchoolRegisterRequest, db: Session = Depends(get_db)):
    """
    Registers a new school & director on the SaaS platform,
    notifies the Super Admin (782373942), and provides payment details.
    """
    slug = payload.slug or payload.school_name.lower().replace(" ", "-").replace("'", "")
    
    # Check if slug or email exists
    if db.query(models.School).filter(models.School.slug == slug).first():
        slug = f"{slug}-{random.randint(100, 999)}"
        
    existing_user = db.query(models.User).filter(models.User.email == payload.email).first()
    if existing_user:
        raise HTTPException(status_code=400, detail="Un utilisateur avec cet email existe déjà.")
        
    student_limit = 50 if payload.plan == 'freemium' else (200 if payload.plan == 'basic' else 1000)
    status = "Active" if payload.plan == 'freemium' else "Pending_Payment"
    
    # Create school
    new_school = models.School(
        name=payload.school_name,
        slug=slug,
        phone=payload.phone,
        address=payload.address,
        logo_url=payload.logo_url,
        subscription_plan=payload.plan or "basic",
        subscription_status=status,
        student_limit=student_limit,
        is_active=True
    )
    db.add(new_school)
    db.flush()
    
    # Create director user
    pwd_hash = security.hash_password(payload.password)
    director = models.User(
        school_id=new_school.id,
        email=payload.email,
        password_hash=pwd_hash,
        full_name=payload.director_name,
        phone=payload.phone_director,
        role="director",
        is_active=True
    )
    db.add(director)
    
    # Create standard classes for the new school
    classes = ["6ème A", "5ème A", "4ème A", "3ème A"]
    for c_name in classes:
        c = models.Class(
            school_id=new_school.id,
            name=c_name,
            level=c_name.split()[0],
            room="Salle 01"
        )
        db.add(c)
        
    db.commit()
    
    # Notify Super Admin (Merchant Phone: 782373942)
    plan_price = 0 if payload.plan == 'freemium' else (45000 if payload.plan == 'basic' else 90000)
    admin_msg = (
        f"🎉 NOUVEL ÉTABLISSEMENT INSCRIT SUR EDUCSN !\n"
        f"🏫 École : {payload.school_name}\n"
        f"👤 Directeur : {payload.director_name} (Tél: {payload.phone_director})\n"
        f"📧 Email : {payload.email}\n"
        f"💳 Forfait : {payload.plan.upper()} ({plan_price:,.0f} FCFA/mois)\n"
        f"📲 Statut : {status}. Paiement marchand attendu sur 78 237 39 42."
    )
    add_notification("782373942", admin_msg)
    
    # Notify Director
    add_notification(payload.phone_director, f"BIENVENUE SUR EDUCSN ! Votre compte administrateur pour {payload.school_name} est créé. Effectuez votre règlement de {plan_price:,.0f} FCFA au 78 237 39 42 (Wave/OM) pour débloquer votre accès complet.")

    # Create access token
    access_token = security.create_access_token(
        data={"sub": director.email, "role": "director", "school_id": new_school.id}
    )
    
    return {
        "status": "success",
        "message": f"Établissement '{payload.school_name}' inscrit avec succès !",
        "school": {
            "id": new_school.id,
            "name": new_school.name,
            "plan": new_school.subscription_plan,
            "status": new_school.subscription_status
        },
        "access_token": access_token,
        "payment_instructions": {
            "merchant_phone": "782373942",
            "amount": plan_price,
            "plan": payload.plan
        }
    }

@app.get("/api/saas/schools")
def get_saas_schools(db: Session = Depends(get_db)):
    """
    Returns list of all registered schools for the SaaS Super Admin console
    """
    schools = db.query(models.School).all()
    results = []
    
    for s in schools:
        s_id_filter = str(s.id)
        student_count = db.query(models.Student).filter(models.Student.school_id == s_id_filter).count()
        director = db.query(models.User).filter(models.User.school_id == str(s.id), models.User.role == "director").first()
        
        results.append({
            "id": str(s.id),
            "name": getattr(s, 'name', 'École'),
            "slug": getattr(s, 'slug', 'school'),
            "phone": getattr(s, 'phone', ''),
            "address": getattr(s, 'address', ''),
            "director_name": director.full_name if director else "M. le Directeur",
            "director_email": director.email if director else "directeur@educsn.sn",
            "director_phone": director.phone if (director and director.phone) else getattr(s, 'phone', '770000000'),
            "plan": getattr(s, 'subscription_plan', 'basic') or "basic",
            "status": getattr(s, 'subscription_status', 'Active') or "Active",
            "student_count": student_count,
            "student_limit": getattr(s, 'student_limit', 200) or 200,
            "created_at": getattr(s, 'created_at', '2026-01-01') or "2026-01-01"
        })
    return results

@app.post("/api/saas/schools/{school_id}/update-status")
def update_saas_school_status(school_id: str, payload: SchoolStatusUpdateRequest, db: Session = Depends(get_db)):
    """
    Super Admin endpoint to activate, suspend or change plan for any school
    """
    school = db.query(models.School).filter(models.School.id == school_id).first()
    if not school:
        raise HTTPException(status_code=404, detail="Établissement non trouvé")
        
    school.subscription_status = payload.status
    if payload.plan:
        school.subscription_plan = payload.plan
        school.student_limit = 50 if payload.plan == 'freemium' else (200 if payload.plan == 'basic' else 1000)
        
    db.commit()
    
    # Notify director
    director = db.query(models.User).filter(models.User.school_id == school.id, models.User.role == "director").first()
    if director and director.phone:
        add_notification(director.phone, f"NOTIFICATION SAAS EDUCSN: Le statut de votre établissement {school.name} a été mis à jour : {payload.status} (Forfait : {school.subscription_plan.upper()}).")
        
    return {"status": "success", "message": f"Statut de l'établissement {school.name} mis à jour : {payload.status}"}

@app.post("/api/saas/subscribe-payment")
def process_saas_subscription_payment(payload: SaaSPlanPaymentRequest, db: Session = Depends(get_db)):
    """
    Processes Wave or Orange Money payment for a school subscription to merchant 782373942
    """
    school = db.query(models.School).filter(models.School.id == payload.school_id).first()
    if not school:
        raise HTTPException(status_code=404, detail="Établissement introuvable")
        
    school.subscription_status = "Active"
    school.subscription_plan = payload.plan
    school.last_payment_ref = payload.reference
    school.subscription_expires_at = (datetime.date.today() + datetime.timedelta(days=30)).isoformat()
    
    db.commit()
    
    # Notify Super Admin
    add_notification("782373942", f"✅ PAIEMENT SAAS REÇU ! {payload.amount:,.0f} FCFA reçus via {payload.method} (Réf: {payload.reference}) pour l'école {school.name}. Abonnement ACTIVÉ pour 30 jours.")
    
    return {
        "status": "success",
        "message": f"Abonnement SaaS pour {school.name} activé avec succès pour 30 jours !",
        "reference": payload.reference
    }

@app.post("/api/schools/{school_id}/import-students")
def import_students_batch(school_id: str, payload: StudentImportRequest, db: Session = Depends(get_db)):
    """
    Imports a batch of students from Excel/CSV for a school, automatically creating parents and assigning classes.
    """
    school = db.query(models.School).filter(models.School.id == school_id).first()
    if not school:
        # Fallback to first school if demo ID passed
        school = db.query(models.School).first()

    imported_count = 0
    created_students = []

    for item in payload.students:
        # Find or create Class
        c = db.query(models.Class).filter(
            models.Class.school_id == school.id,
            models.Class.name == item.class_name
        ).first()
        
        if not c:
            c = models.Class(
                school_id=school.id,
                name=item.class_name,
                level=item.class_name.split()[0] if item.class_name else "3ème",
                room="Salle 01"
            )
            db.add(c)
            db.flush()

        # Find or create Parent
        parent_phone = item.parent_phone or f"77{random.randint(1000000, 9999999)}"
        parent = db.query(models.Parent).filter(
            models.Parent.school_id == school.id,
            models.Parent.phone == parent_phone
        ).first()
        
        if not parent:
            parent = models.Parent(
                school_id=school.id,
                name=item.parent_name or f"Parent {item.last_name}",
                phone=parent_phone,
                email=f"parent.{item.last_name.lower()}{random.randint(100, 999)}@gmail.com"
            )
            db.add(parent)
            db.flush()

        # Generate Matricule
        existing_count = db.query(models.Student).filter(models.Student.school_id == school.id).count()
        student_num = f"SC-2026-{(existing_count + imported_count + 1):03d}"

        student = models.Student(
            school_id=school.id,
            first_name=item.first_name,
            last_name=item.last_name,
            student_number=student_num,
            birth_date=item.birth_date or "2010-01-01",
            class_id=c.id,
            parent_id=parent.id,
            has_disciplinary_history=False,
            previous_term_avg=12.0
        )
        db.add(student)
        imported_count += 1
        created_students.append(f"{item.first_name} {item.last_name} ({item.class_name})")

    db.commit()

    return {
        "status": "success",
        "message": f"{imported_count} élève(s) importé(s) avec succès dans les classes !",
        "imported_count": imported_count,
        "students": created_students
    }
