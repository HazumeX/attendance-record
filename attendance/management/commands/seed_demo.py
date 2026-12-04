from datetime import time, timedelta

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.utils import timezone

from attendance.models import AttendanceRecord, Instructor, Section, Student, Subject


class Command(BaseCommand):
    help = 'Seed Admin account, Sections, Instructors (Teacher accounts), Subjects, Students, and sample attendance.'

    def handle(self, *args, **options):
        admin_user, created = User.objects.get_or_create(
            username='ADMIN-001',
            defaults={
                'first_name': 'Ms. Clara',
                'is_staff': True,
                'is_superuser': True,
            },
        )
        if created:
            admin_user.set_password('admin123')
            admin_user.save()
            self.stdout.write(self.style.SUCCESS('Created default Admin: ADMIN-001 / admin123'))

        sec_3a, _ = Section.objects.get_or_create(name='BSIT 3A')
        sec_3b, _ = Section.objects.get_or_create(name='BSIT 3B')

        instructor_specs = [
            ('INS-001', 'Jonathan Grayda', 'teacher123'),
            ('INS-002', 'Shanelle Burlaza', 'teacher123'),
            ('INS-003', 'Clarisse Mendoza', 'teacher123'),
        ]
        instructors = {}
        for iid, name, pwd in instructor_specs:
            user, u_created = User.objects.get_or_create(
                username=iid,
                defaults={
                    'first_name': name,
                    'is_staff': True,
                    'is_superuser': False,
                },
            )
            if u_created:
                user.set_password(pwd)
                user.save()
            inst, _ = Instructor.objects.get_or_create(
                instructor_id=iid,
                defaults={'user': user, 'name': name},
            )
            instructors[iid] = inst

        subject_specs = [
            ('SUB-001', 'Programming', sec_3a, instructors['INS-001']),
            ('SUB-002', 'Database', sec_3a, instructors['INS-002']),
            ('SUB-003', 'Web Systems', sec_3a, instructors['INS-003']),
            ('SUB-004', 'Data Structures', sec_3b, instructors['INS-001']),
            ('SUB-005', 'Database', sec_3b, instructors['INS-002']),
        ]
        subjects = {}
        for code, name, section, instructor in subject_specs:
            sub, _ = Subject.objects.get_or_create(
                name=name,
                section=section,
                defaults={'code': code, 'instructor': instructor},
            )
            subjects[(name, section.name)] = sub

        student_specs = [
            ('STU-001', 'Alyssa Joyce M. Malate', sec_3a),
            ('STU-002', 'Gracy Q. Erediano', sec_3a),
            ('STU-003', 'Dianne Ashley Baladad', sec_3a),
            ('STU-004', 'Melver Escolar', sec_3a),
            ('STU-005', 'Camille R. Santos', sec_3b),
            ('STU-006', 'Hannah Mae Villanueva', sec_3b),
        ]
        students = {}
        for sid, name, section in student_specs:
            student, _ = Student.objects.get_or_create(
                student_id=sid,
                defaults={'name': name, 'section': section},
            )
            student.sync_section_subjects()
            students[sid] = student

        today = timezone.localdate()
        yesterday = today - timedelta(days=1)

        prog_3a = subjects[('Programming', 'BSIT 3A')]
        db_3a = subjects[('Database', 'BSIT 3A')]
        ds_3b = subjects[('Data Structures', 'BSIT 3B')]

        sample_attendance = [
            (students['STU-001'], prog_3a, today, time(7, 30), AttendanceRecord.STATUS_PRESENT, instructors['INS-001']),
            (students['STU-002'], prog_3a, today, time(7, 32), AttendanceRecord.STATUS_PRESENT, instructors['INS-001']),
            (students['STU-003'], prog_3a, today, time(7, 45), AttendanceRecord.STATUS_LATE, instructors['INS-001']),
            (students['STU-004'], prog_3a, today, None, AttendanceRecord.STATUS_ABSENT, instructors['INS-001']),
            (students['STU-001'], db_3a, today, time(9, 0), AttendanceRecord.STATUS_PRESENT, instructors['INS-002']),
            (students['STU-002'], db_3a, today, time(9, 2), AttendanceRecord.STATUS_PRESENT, instructors['INS-002']),
            (students['STU-005'], ds_3b, today, time(10, 0), AttendanceRecord.STATUS_PRESENT, instructors['INS-001']),
            (students['STU-006'], ds_3b, today, time(10, 5), AttendanceRecord.STATUS_PRESENT, instructors['INS-001']),
            (students['STU-001'], prog_3a, yesterday, time(7, 28), AttendanceRecord.STATUS_PRESENT, instructors['INS-001']),
            (students['STU-002'], prog_3a, yesterday, None, AttendanceRecord.STATUS_ABSENT, instructors['INS-001']),
            (students['STU-005'], ds_3b, yesterday, time(10, 12), AttendanceRecord.STATUS_LATE, instructors['INS-001']),
        ]
        for student, subject, rec_date, t_in, status, teacher in sample_attendance:
            AttendanceRecord.objects.get_or_create(
                student=student,
                subject=subject,
                date=rec_date,
                defaults={'time_in': t_in, 'status': status, 'marked_by': teacher},
            )

        self.stdout.write(
            self.style.SUCCESS(
                'Seeded Admin (ADMIN-001 / admin123), Teachers (INS-001..003 / teacher123), Sections, Subjects, Students, and Attendance!'
            )
        )
