import sys
import os
import random
import datetime
from sqlalchemy.orm import Session
from database import engine, Base, SessionLocal
import models_educsn as models
import security

def seed_db():
    print("Initializing multi-tenant database schema...")
    # Drop all tables first to start clean
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    
    db: Session = SessionLocal()
    
    try:
        print("Seeding schools...")
        school1 = models.School(
            name="Collège Sacré-Cœur de Dakar",
            slug="sacre-coeur",
            logo_url="https://images.unsplash.com/photo-1580582932707-520aed937b7b?w=150&auto=format&fit=crop&q=80",
            address="Avenue Cheikh Anta Diop, Dakar",
            phone="338250000",
            subscription_plan="basic",
            student_limit=200
        )
        school2 = models.School(
            name="Lycée Excellence de Dakar",
            slug="lycee-excellence",
            logo_url="https://images.unsplash.com/photo-1541829070764-84a7d30dd3f3?w=150&auto=format&fit=crop&q=80",
            address="Point E, Dakar",
            phone="338640000",
            subscription_plan="premium",
            student_limit=1000
        )
        db.add_all([school1, school2])
        db.flush()
        
        print("Seeding demo user accounts with hashed passwords...")
        hashed_pw = security.hash_password("password123")
        
        users_data = [
            # School 1 (Collège Sacré-Cœur)
            (school1.id, "director@educsn.sn", "M. le Directeur", "director"),
            (school1.id, "comptable@educsn.sn", "Mme Ndèye Fatou (Comptable)", "accountant"),
            (school1.id, "enseignant@educsn.sn", "M. Seydina Wade (Prof)", "teacher"),
            (school1.id, "parent@educsn.sn", "M. Ousmane Diop (Parent)", "parent"),
            (school1.id, "student@educsn.sn", "Moussa Diop (Élève)", "student"),
            
            # School 2 (Lycée Excellence)
            (school2.id, "director2@educsn.sn", "Dr. Mamadou Ndiaye", "director"),
        ]
        
        users_map = {}
        for sch_id, email, full_name, role in users_data:
            u = models.User(
                school_id=sch_id,
                email=email,
                password_hash=hashed_pw,
                full_name=full_name,
                role=role
            )
            db.add(u)
            db.flush()
            users_map[role] = u

        print("Seeding classes...")
        class_names = [
            ("6ème A", "6ème", "Salle 101"),
            ("5ème A", "5ème", "Salle 102"),
            ("4ème A", "4ème", "Salle 201"),
            ("3ème A", "3ème", "Salle 202")
        ]
        classes = []
        for name, lvl, room in class_names:
            c = models.Class(school_id=school1.id, name=name, level=lvl, room=room)
            db.add(c)
            classes.append(c)
        db.flush()
        
        print("Seeding teachers...")
        teachers_data = [
            ("M. Seydina Wade", "Mathématiques", "seydina.wade@educsn.sn", "771234567"),
            ("Mme Aby Faye", "Français", "aby.faye@educsn.sn", "772345678"),
            ("M. Yero Ba", "Histoire-Géographie", "yero.ba@educsn.sn", "773456789"),
            ("M. Cheikh M.F", "Sciences de la Vie et de la Terre", "cheikh.mf@educsn.sn", "774567890"),
            ("M. Ibrahima Ndiaye", "Anglais", "ibrahima.n@educsn.sn", "775678901")
        ]
        teachers = []
        for name, spec, email, phone in teachers_data:
            t = models.Teacher(school_id=school1.id, name=name, speciality=spec, email=email, phone=phone)
            db.add(t)
            teachers.append(t)
        db.flush()
        
        print("Seeding parents and students...")
        
        # 1. Moussa Diop (3ème A)
        p1 = models.Parent(school_id=school1.id, user_id=users_map['parent'].id, name="Ousmane Diop", phone="776543210", email="parent@educsn.sn")
        db.add(p1)
        db.flush()
        
        s1 = models.Student(
            school_id=school1.id,
            user_id=users_map['student'].id,
            first_name="Moussa",
            last_name="Diop",
            student_number="SC-2024-001",
            birth_date="2009-04-12",
            class_id=classes[3].id, # 3ème A
            parent_id=p1.id,
            photo_url="https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=150&auto=format&fit=crop&q=80",
            has_disciplinary_history=False,
            previous_term_avg=14.5
        )
        db.add(s1)
        db.flush()
        
        # 2. Mariama Sow (4ème A)
        p2 = models.Parent(school_id=school1.id, name="Ibrahima Sow", phone="776543211", email="ibrahima.sow@gmail.com")
        db.add(p2)
        db.flush()
        
        s2 = models.Student(
            school_id=school1.id,
            first_name="Mariama",
            last_name="Sow",
            student_number="SC-2024-002",
            birth_date="2010-08-25",
            class_id=classes[2].id, # 4ème A
            parent_id=p2.id,
            photo_url="https://images.unsplash.com/photo-1517841905240-472988babdf9?w=150&auto=format&fit=crop&q=80",
            has_disciplinary_history=True,
            previous_term_avg=11.2
        )
        db.add(s2)
        db.flush()
        
        # 3. Awa Gaye (6ème A)
        p3 = models.Parent(school_id=school1.id, name="Babacar Gaye", phone="776543212", email="babacar.gaye@gmail.com")
        db.add(p3)
        db.flush()
        
        s3 = models.Student(
            school_id=school1.id,
            first_name="Awa",
            last_name="Gaye",
            student_number="SC-2024-003",
            birth_date="2012-01-15",
            class_id=classes[0].id, # 6ème A
            parent_id=p3.id,
            photo_url="https://images.unsplash.com/photo-1494790108377-be9c29b29330?w=150&auto=format&fit=crop&q=80",
            has_disciplinary_history=False,
            previous_term_avg=16.8
        )
        db.add(s3)
        db.flush()
        
        # Generate random students to reach exactly 118 for School 1 with unique authentic names
        print("Generating random students to reach exactly 118 with unique Senegalese names...")
        first_names_male = [
            "Abdoulaye", "Mamadou", "Cheikh", "Modou", "Ousmane", "Ibrahima", "Alioune", "Demba", 
            "Lamine", "Babacar", "Birame", "Cheikhou", "El Hadji", "Mor", "Oumar", "Tidiane", 
            "Mansour", "Seydou", "Saliou", "Papa", "Pape", "Alpha", "Djiby", "Moustapha", 
            "Serigne", "Assane", "Usmane", "Pape Alioune", "Abdou", "Badara", "Boubacar", "Moussa"
        ]
        first_names_female = [
            "Fatou", "Khady", "Awa", "Aminata", "Sokhna", "Coumba", "Ndeye", "Kine", "Astou", 
            "Binta", "Khadija", "Yacine", "Ramatoulaye", "Adama", "Aissatou", "Dieynaba", "Fama", 
            "Marieme", "NDèye Fatou", "Oumou", "Seynabou", "Maimouna", "Nafi", "Ndeye Sokhna", 
            "Arame", "Binetou", "Dior", "Safietou", "Salimata", "Zahra", "Rokhy", "Ndèye Awa"
        ]
        last_names = [
            "Ndiaye", "Diop", "Fall", "Sow", "Gaye", "Faye", "Ba", "Diallo", "Cisse", "Sy", 
            "Sarr", "Kane", "Gueye", "Seck", "Mbacke", "Touré", "Samb", "Thiam", "Dramé", "Ndao", 
            "Badji", "Mané", "Camara", "Mendy", "Sané", "Diedhiou", "Coly", "Niang", "Diatta", 
            "Badiane", "Mbengue", "Sonko", "Ndoky", "Ndour", "Bodian", "Tine", "Keita", "Basse"
        ]
        
        students_list = [s1, s2, s3]
        used_names = {f"{s1.first_name} {s1.last_name}", f"{s2.first_name} {s2.last_name}", f"{s3.first_name} {s3.last_name}"}
        
        all_first_names = first_names_male + first_names_female
        
        for i in range(4, 119):
            fn = random.choice(all_first_names)
            ln = random.choice(last_names)
            while f"{fn} {ln}" in used_names:
                fn = random.choice(all_first_names)
                ln = random.choice(last_names)
            used_names.add(f"{fn} {ln}")
            
            c = random.choice(classes)
            parent_fn = random.choice(first_names_male if fn in first_names_female else first_names_female)
            
            # Create parent
            p = models.Parent(
                school_id=school1.id,
                name=f"{parent_fn} {ln}",
                phone=f"77{random.randint(1000000, 9999999)}",
                email=f"{fn.lower()}.{ln.lower()}{i}@gmail.com"
            )
            db.add(p)
            db.flush()
            
            st = models.Student(
                school_id=school1.id,
                first_name=fn,
                last_name=ln,
                student_number=f"SC-2024-{i:03d}",
                birth_date=f"{random.randint(2008, 2013)}-{random.randint(1, 12):02d}-{random.randint(1, 28):02d}",
                class_id=c.id,
                parent_id=p.id,
                has_disciplinary_history=random.random() < 0.08, # 8% chance
                previous_term_avg=round(random.uniform(9.0, 17.5), 1)
            )
            db.add(st)
            students_list.append(st)
            
        db.flush()

        # Seed grades, attendances, payments for School 1
        print("Seeding grades, attendances, and payments for School 1...")
        subjects = ["Mathématiques", "Français", "Histoire-Géographie", "SVT", "Anglais"]
        
        pending_justification_count = 0
        target_pending_justifications = 5
        
        for s in students_list:
            # 2 to 4 grades per student
            for _ in range(random.randint(2, 4)):
                subj = random.choice(subjects)
                t_id = random.choice(teachers).id
                grade = models.Grade(
                    school_id=school1.id,
                    student_id=s.id,
                    teacher_id=t_id,
                    subject=subj,
                    score=round(random.uniform(7.5, 19.0), 1),
                    coefficient=random.choice([1, 2, 3]),
                    date=(datetime.date.today() - datetime.timedelta(days=random.randint(1, 60))).isoformat()
                )
                db.add(grade)
                
            # 3 to 6 attendance records per student (~92% attendance rate)
            att_count = random.randint(3, 6)
            for _ in range(att_count):
                status_choice = "Présent" if random.random() < 0.92 else "Absent"
                reason = None
                is_justif = False
                justif_text = None
                justif_status = "None"
                
                if status_choice == "Absent":
                    reason = random.choice(["Maladie", "Raison familiale", "Retard de transport", "Rendez-vous médical"])
                    # Control number of pending justifications total across school
                    if pending_justification_count < target_pending_justifications and random.random() < 0.4:
                        justif_status = "Pending"
                        justif_text = f"Motif soumis par le parent {s.parent.name} : {reason} (justificatif médical/familial à valider)"
                        pending_justification_count += 1
                    elif random.random() < 0.5:
                        is_justif = True
                        justif_status = "Approved"
                        justif_text = f"Certificat transmis par le parent {s.parent.name}"
                    else:
                        is_justif = False
                        justif_status = "None"
                
                att = models.Attendance(
                    school_id=school1.id,
                    student_id=s.id,
                    status=status_choice,
                    reason=reason,
                    date=(datetime.date.today() - datetime.timedelta(days=random.randint(1, 45))).isoformat(),
                    is_justified=is_justif,
                    justification_text=justif_text,
                    justification_status=justif_status
                )
                db.add(att)
                
            # Payment status
            # 65% Payé, 25% Impayé, 10% Partiel
            pay_rand = random.random()
            if pay_rand < 0.65:
                p_status = "Payé"
                p_amount = 90000.0
                p_method = random.choice(["Wave", "Orange Money", "Cash"])
                p_inst = 1
                p_paid_inst = 1
            elif pay_rand < 0.90:
                p_status = "Impayé"
                p_amount = 90000.0
                p_method = None
                p_inst = 1
                p_paid_inst = 0
            else:
                p_status = "Partiel"
                p_amount = 90000.0
                p_method = random.choice(["Wave", "Cash"])
                p_inst = 3
                p_paid_inst = 1 # 30 000 FCFA paid out of 90 000
                
            payment = models.Payment(
                school_id=school1.id,
                student_id=s.id,
                amount=p_amount,
                date=(datetime.date.today() - datetime.timedelta(days=random.randint(5, 30))).isoformat() if p_status != "Impayé" else None,
                status=p_status,
                method=p_method,
                reference=f"TXN-{random.randint(100000, 999999)}" if p_status != "Impayé" else None,
                total_installments=p_inst,
                paid_installments=p_paid_inst
            )
            db.add(payment)

        db.commit()
        print("Database seeded successfully with 2 schools and 118 students!")
        
    except Exception as e:
        db.rollback()
        print(f"Error seeding database: {e}")
        raise e
    finally:
        db.close()

if __name__ == "__main__":
    seed_db()
