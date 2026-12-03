from sqlalchemy import Column, Integer, String, Float, ForeignKey, Boolean, DateTime, Index
from sqlalchemy.orm import relationship
from database import Base
import datetime
import uuid

def generate_uuid():
    return str(uuid.uuid4())

class School(Base):
    __tablename__ = "schools"
    id = Column(String, primary_key=True, default=generate_uuid)
    name = Column(String, index=True)
    slug = Column(String, unique=True, index=True)
    logo_url = Column(String, nullable=True)
    phone = Column(String, nullable=True)
    address = Column(String, nullable=True)
    subscription_plan = Column(String, default="basic") # 'freemium', 'basic', 'premium', 'entreprise'
    # 'Trial', 'Active', 'Past_Due' (expired, grace period), 'Expired' (read-only), 'Suspended'
    subscription_status = Column(String, default="Active")
    subscription_expires_at = Column(String, nullable=True)  # ISO date, last day covered (None: freemium)
    subscription_reminder = Column(String, nullable=True)    # last reminder sent, e.g. "2026-12-01:7"
    last_payment_ref = Column(String, nullable=True)
    student_limit = Column(Integer, default=200)
    is_active = Column(Boolean, default=True)
    created_at = Column(String, default=lambda: datetime.date.today().isoformat())

    # Shown on report cards (editable by the director)
    academy = Column(String, nullable=True)  # Inspection d'Académie (IA), e.g. "DAKAR"
    ief = Column(String, nullable=True)      # Inspection de l'Éducation et de la Formation
    motto = Column(String, nullable=True)
    # SMS cost money (Orange credit): sending is enabled school by school
    sms_enabled = Column(Boolean, nullable=False, default=False, server_default="0")
    # Numbers on which the school receives tuition without a payment gateway (shown to parents)
    payment_wave_phone = Column(String, nullable=True)
    payment_om_phone = Column(String, nullable=True)

    # Relationships
    users = relationship("User", back_populates="school", cascade="all, delete-orphan")
    classes = relationship("Class", back_populates="school", cascade="all, delete-orphan")
    students = relationship("Student", back_populates="school", cascade="all, delete-orphan")
    teachers = relationship("Teacher", back_populates="school", cascade="all, delete-orphan")
    parents = relationship("Parent", back_populates="school", cascade="all, delete-orphan")


class User(Base):
    __tablename__ = "users"
    id = Column(String, primary_key=True, default=generate_uuid)
    school_id = Column(String, ForeignKey("schools.id"), index=True, nullable=True)
    email = Column(String, unique=True, index=True, nullable=True)  # optional: parents may log in by phone
    password_hash = Column(String, nullable=True)  # None until the account is activated
    full_name = Column(String)
    phone = Column(String, nullable=True, index=True, unique=True)  # normalized (9 digits for Senegal); login identifier
    role = Column(String, index=True, default="director") # 'superadmin', 'director', 'accountant', 'teacher', 'parent', 'student'
    is_active = Column(Boolean, default=True)
    created_at = Column(String, default=lambda: datetime.date.today().isoformat())

    # One-time activation / password reset code (only its hash is stored)
    activation_code_hash = Column(String, nullable=True)
    activation_expires_at = Column(String, nullable=True)  # ISO datetime (UTC)
    activation_attempts = Column(Integer, default=0)

    # Incremented to revoke every session of the user at once (password change,
    # deactivation, new activation code). Tokens carry the version they were issued with.
    token_version = Column(Integer, nullable=False, default=0, server_default="0")

    # Relationships
    school = relationship("School", back_populates="users")
    # Teachers: classes and subjects they are assigned to (see TeachingAssignment)
    assignments = relationship("TeachingAssignment", foreign_keys="TeachingAssignment.teacher_user_id")


class Class(Base):
    __tablename__ = "classes"
    id = Column(Integer, primary_key=True, index=True)
    school_id = Column(String, ForeignKey("schools.id"), index=True, nullable=True)
    name = Column(String, index=True) # e.g. 3ème A, 4ème B
    level = Column(String, index=True) # e.g. 3ème, 4ème, 5ème, 6ème
    room = Column(String, nullable=True)
    
    # Relationships
    school = relationship("School", back_populates="classes")
    students = relationship("Student", back_populates="school_class")


class Teacher(Base):
    __tablename__ = "teachers"
    id = Column(Integer, primary_key=True, index=True)
    school_id = Column(String, ForeignKey("schools.id"), index=True, nullable=True)
    user_id = Column(String, ForeignKey("users.id"), nullable=True)
    name = Column(String, index=True)
    speciality = Column(String, index=True) # e.g. Mathématiques, Français, Sciences
    email = Column(String, nullable=True)
    phone = Column(String, nullable=True)

    # Relationships
    school = relationship("School", back_populates="teachers")


class Parent(Base):
    __tablename__ = "parents"
    id = Column(Integer, primary_key=True, index=True)
    school_id = Column(String, ForeignKey("schools.id"), index=True, nullable=True)
    user_id = Column(String, ForeignKey("users.id"), nullable=True)
    name = Column(String, index=True)
    phone = Column(String, index=True) # Main contact number; login identifier of the parent account
    email = Column(String, nullable=True)
    # Consent: the parent can refuse SMS (the in-app inbox keeps every message)
    sms_opt_out = Column(Boolean, nullable=False, default=False, server_default="0")
    
    # Relationships
    school = relationship("School", back_populates="parents")
    students = relationship("Student", back_populates="parent")


class Student(Base):
    __tablename__ = "students"
    __table_args__ = (
        Index("uq_students_school_number", "school_id", "student_number", unique=True),
    )
    id = Column(Integer, primary_key=True, index=True)
    school_id = Column(String, ForeignKey("schools.id"), index=True, nullable=True)
    user_id = Column(String, ForeignKey("users.id"), nullable=True)
    first_name = Column(String, index=True)
    last_name = Column(String, index=True)
    student_number = Column(String, index=True) # Matricule
    birth_date = Column(String, nullable=True)
    class_id = Column(Integer, ForeignKey("classes.id"), index=True)
    parent_id = Column(Integer, ForeignKey("parents.id"), index=True)
    photo_url = Column(String, nullable=True)
    has_disciplinary_history = Column(Boolean, default=False)
    previous_term_avg = Column(Float, nullable=True)
    
    # Relationships
    school = relationship("School", back_populates="students")
    school_class = relationship("Class", back_populates="students")
    parent = relationship("Parent", back_populates="students")
    grades = relationship("Grade", back_populates="student", cascade="all, delete-orphan")
    attendances = relationship("Attendance", back_populates="student", cascade="all, delete-orphan")
    payments = relationship("Payment", back_populates="student", cascade="all, delete-orphan")


class Grade(Base):
    __tablename__ = "grades"
    id = Column(Integer, primary_key=True, index=True)
    school_id = Column(String, ForeignKey("schools.id"), index=True, nullable=True)
    student_id = Column(Integer, ForeignKey("students.id"), index=True)
    teacher_id = Column(Integer, ForeignKey("teachers.id"), nullable=True)
    subject = Column(String, index=True) # e.g. Mathématiques, Histoire, Français
    score = Column(Float, index=True) # Note sur 20
    coefficient = Column(Integer, default=1)
    date = Column(String, default=lambda: datetime.date.today().isoformat())
    term = Column(String, default="Trimestre 1")
    comment = Column(String, nullable=True)
    kind = Column(String, nullable=False, default="devoir", server_default="devoir")  # 'devoir' | 'composition'

    # Relationships
    student = relationship("Student", back_populates="grades")


class Attendance(Base):
    __tablename__ = "attendances"
    __table_args__ = (
        Index("uq_attendances_student_date", "student_id", "date", unique=True),
    )
    id = Column(Integer, primary_key=True, index=True)
    school_id = Column(String, ForeignKey("schools.id"), index=True, nullable=True)
    student_id = Column(Integer, ForeignKey("students.id"), index=True)
    date = Column(String, index=True, default=lambda: datetime.date.today().isoformat())
    status = Column(String, index=True) # e.g. Présent, Absent
    reason = Column(String, nullable=True) # Motif de l'absence
    term = Column(String, default="Trimestre 1")
    is_justified = Column(Boolean, default=False)
    justification_text = Column(String, nullable=True)
    justification_status = Column(String, default="None") # None, Pending, Approved, Rejected
    
    # Relationships
    student = relationship("Student", back_populates="attendances")


class Payment(Base):
    """
    Money movements of a student's tuition (ledger). status:
      'En attente' (Mobile Money request awaiting confirmation), 'Confirmé' (money
      received: counts in the balance, has a receipt number), 'Rejeté'.
    """
    __tablename__ = "payments"
    __table_args__ = (
        Index("ix_payments_reference", "reference"),
    )
    id = Column(Integer, primary_key=True, index=True)
    school_id = Column(String, ForeignKey("schools.id"), index=True, nullable=True)
    student_id = Column(Integer, ForeignKey("students.id"), index=True)
    amount = Column(Float)
    date = Column(String, nullable=True)
    status = Column(String, index=True) # e.g. Payé, Impayé, Partiel
    method = Column(String, nullable=True) # e.g. Wave, Orange Money, Cash
    reference = Column(String, nullable=True)
    receipt_number = Column(String, nullable=True, unique=True, index=True)  # set when the money is confirmed
    note = Column(String, nullable=True)
    recorded_by = Column(String, ForeignKey("users.id"), nullable=True)
    confirmed_at = Column(DateTime, nullable=True)
    # Online payment gateway (PayDunya...): provider name and its checkout/invoice token
    provider = Column(String, nullable=True)
    provider_token = Column(String, nullable=True, index=True)
    checkout_url = Column(String, nullable=True)
    # Payment sent straight to the school's Wave / Orange Money number: who sent it and the
    # transaction ID of the operator's SMS, checked by the school before confirming
    payer_phone = Column(String, nullable=True)
    operator_ref = Column(String, nullable=True, index=True)

    # Relationships
    student = relationship("Student", back_populates="payments")


def utcnow_naive() -> datetime.datetime:
    """UTC 'now' without tzinfo: compared consistently on SQLite and PostgreSQL."""
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)


class LoginAttempt(Base):
    """Failed authentication attempts, used for rate limiting (works on serverless)."""
    __tablename__ = "login_attempts"
    id = Column(Integer, primary_key=True)
    key = Column(String, nullable=False, index=True)  # e.g. "login:id:771234567", "login:ip:1.2.3.4"
    created_at = Column(DateTime, nullable=False, default=utcnow_naive, index=True)


class UserSession(Base):
    """A login: named by every token it issued, so it can be ended (see services/sessions.py)."""
    __tablename__ = "user_sessions"
    id = Column(String, primary_key=True)
    user_id = Column(String, ForeignKey("users.id"), nullable=False, index=True)
    jti = Column(String, nullable=False)            # id of the refresh token currently valid
    previous_jti = Column(String, nullable=True)    # the one it replaced (short grace period)
    rotated_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow_naive)
    last_used_at = Column(DateTime, nullable=True)
    expires_at = Column(DateTime, nullable=False)
    revoked_at = Column(DateTime, nullable=True)


class AuditLog(Base):
    """Who did what on sensitive data (payments, accounts, grades, subscriptions...)."""
    __tablename__ = "audit_logs"
    id = Column(Integer, primary_key=True)
    created_at = Column(DateTime, nullable=False, default=utcnow_naive, index=True)
    school_id = Column(String, ForeignKey("schools.id"), nullable=True, index=True)
    user_id = Column(String, ForeignKey("users.id"), nullable=True, index=True)
    user_role = Column(String, nullable=True)
    action = Column(String, nullable=False, index=True)  # e.g. "payment.confirm"
    target_type = Column(String, nullable=True)
    target_id = Column(String, nullable=True)
    details = Column(String, nullable=True)  # JSON
    ip = Column(String, nullable=True)


class ReportCard(Base):
    """
    Published (archived) report card: an immutable snapshot of the data printed on
    the bulletin. Re-publishing creates a new version; the PDF is rebuilt from the
    snapshot, so an archived bulletin never changes afterwards.
    """
    __tablename__ = "report_cards"
    __table_args__ = (
        Index("uq_report_cards_version", "student_id", "term", "version", unique=True),
    )
    id = Column(Integer, primary_key=True)
    school_id = Column(String, ForeignKey("schools.id"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False, index=True)
    class_id = Column(Integer, ForeignKey("classes.id"), nullable=True, index=True)
    term = Column(String, nullable=False)
    school_year = Column(String, nullable=False)
    version = Column(Integer, nullable=False, default=1)
    data = Column(String, nullable=False)       # JSON snapshot
    checksum = Column(String, nullable=False)   # sha256 of the snapshot (printed on the PDF)
    created_at = Column(DateTime, nullable=False, default=utcnow_naive)
    created_by = Column(String, ForeignKey("users.id"), nullable=True)


class FeePlan(Base):
    """
    Tuition fees of a school year: for one class, or for the whole school when
    class_id is NULL (default plan). The payment schedule (échéancier) is derived
    from it: registration fee at the start, then one monthly fee per month.
    """
    __tablename__ = "fee_plans"
    id = Column(Integer, primary_key=True)
    school_id = Column(String, ForeignKey("schools.id"), nullable=False, index=True)
    class_id = Column(Integer, ForeignKey("classes.id"), nullable=True, index=True)
    school_year = Column(String, nullable=False)        # e.g. "2026 - 2027"
    registration_fee = Column(Integer, nullable=False, default=0)   # FCFA
    monthly_fee = Column(Integer, nullable=False, default=0)        # FCFA
    months = Column(Integer, nullable=False, default=9)             # number of monthly fees
    first_month = Column(Integer, nullable=False, default=10)       # 10 = October
    due_day = Column(Integer, nullable=False, default=5)            # day of month the fee is due
    updated_at = Column(DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive)


class Notification(Base):
    """
    Message for a phone number: shown in the in-app inbox and, when allowed, sent
    by SMS. The table is also the SMS outbox (sms_status), so nothing is lost when
    the server restarts or runs on several serverless instances.
      sms_status: 'none' (inbox only), 'queued', 'sent', 'failed', 'opted_out'
    """
    __tablename__ = "notifications"
    id = Column(Integer, primary_key=True)
    created_at = Column(DateTime, nullable=False, default=utcnow_naive, index=True)
    school_id = Column(String, ForeignKey("schools.id"), nullable=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=True)
    phone = Column(String, nullable=False, index=True)
    kind = Column(String, nullable=False, default="info")   # absence, grade, payment, bulletin, alert, account, saas, info
    text = Column(String, nullable=False)
    read_at = Column(DateTime, nullable=True)
    cleared_at = Column(DateTime, nullable=True)
    sms_status = Column(String, nullable=False, default="none", index=True)
    sms_attempts = Column(Integer, nullable=False, default=0)
    sms_error = Column(String, nullable=True)
    sms_provider_id = Column(String, nullable=True)
    sms_sent_at = Column(DateTime, nullable=True)


class TeachingAssignment(Base):
    """A teacher teaches a subject in a class. A teacher only sees and grades their classes/subjects."""
    __tablename__ = "teaching_assignments"
    __table_args__ = (
        Index("uq_assignment_class_subject", "class_id", "subject", unique=True),  # one teacher per subject and class
    )
    id = Column(Integer, primary_key=True)
    school_id = Column(String, ForeignKey("schools.id"), nullable=False, index=True)
    teacher_user_id = Column(String, ForeignKey("users.id"), nullable=False, index=True)
    class_id = Column(Integer, ForeignKey("classes.id"), nullable=False, index=True)
    subject = Column(String, nullable=False)

    teacher = relationship("User", foreign_keys=[teacher_user_id], overlaps="assignments")
    school_class = relationship("Class")


class TimetableSlot(Base):
    """One weekly lesson: day (1 = Monday ... 6 = Saturday), start/end time "HH:MM"."""
    __tablename__ = "timetable_slots"
    id = Column(Integer, primary_key=True)
    school_id = Column(String, ForeignKey("schools.id"), nullable=False, index=True)
    class_id = Column(Integer, ForeignKey("classes.id"), nullable=False, index=True)
    day = Column(Integer, nullable=False)
    start_time = Column(String, nullable=False)
    end_time = Column(String, nullable=False)
    subject = Column(String, nullable=False)
    room = Column(String, nullable=True)
    teacher_user_id = Column(String, ForeignKey("users.id"), nullable=True, index=True)

    teacher = relationship("User", foreign_keys=[teacher_user_id])


class Homework(Base):
    """Homework given to a class (cahier de textes)."""
    __tablename__ = "homework"
    id = Column(Integer, primary_key=True)
    school_id = Column(String, ForeignKey("schools.id"), nullable=False, index=True)
    class_id = Column(Integer, ForeignKey("classes.id"), nullable=False, index=True)
    subject = Column(String, nullable=False)
    description = Column(String, nullable=False)
    due_date = Column(String, nullable=False)  # ISO date
    created_by = Column(String, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow_naive)

    author = relationship("User", foreign_keys=[created_by])


class SubscriptionInvoice(Base):
    """A school's SaaS subscription payment (Wave / Orange Money to the EducSN merchant account).

    Created 'En attente' by the director; the super-admin confirms it after checking the
    merchant account, which extends the subscription by `months`.
    """
    __tablename__ = "subscription_invoices"
    id = Column(Integer, primary_key=True)
    school_id = Column(String, ForeignKey("schools.id"), nullable=False, index=True)
    plan = Column(String, nullable=False)
    months = Column(Integer, nullable=False)
    amount = Column(Integer, nullable=False)  # FCFA, computed by the server from the plan catalogue
    method = Column(String, nullable=False)
    payer_phone = Column(String, nullable=True)
    operator_ref = Column(String, nullable=True, index=True)  # transaction ID of the operator's SMS
    reference = Column(String, nullable=False, unique=True)
    status = Column(String, nullable=False, default="En attente")  # En attente | Confirmé | Rejeté
    period_start = Column(String, nullable=True)  # set on confirmation (ISO dates)
    period_end = Column(String, nullable=True)
    created_by = Column(String, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow_naive)
    confirmed_by = Column(String, ForeignKey("users.id"), nullable=True)
    confirmed_at = Column(DateTime, nullable=True)

    school = relationship("School")
