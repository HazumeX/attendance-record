from datetime import time

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import AttendanceRecord, Instructor, Section, Student, Subject


class AttendanceSystemTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username='ADMIN-001',
            first_name='Ms. Clara',
            password='password123',
            is_staff=True,
            is_superuser=True,
        )
        self.teacher_user = User.objects.create_user(
            username='INS-001',
            first_name='Jonathan Grayda',
            password='teacher123',
            is_staff=True,
            is_superuser=False,
        )
        self.teacher = Instructor.objects.create(
            user=self.teacher_user,
            instructor_id='INS-001',
            name='Jonathan Grayda',
        )
        self.other_teacher_user = User.objects.create_user(
            username='INS-002',
            first_name='Shanelle Burlaza',
            password='teacher123',
            is_staff=True,
            is_superuser=False,
        )
        self.other_teacher = Instructor.objects.create(
            user=self.other_teacher_user,
            instructor_id='INS-002',
            name='Shanelle Burlaza',
        )

        self.sec_3a = Section.objects.create(name='BSIT 3A')
        self.sec_3b = Section.objects.create(name='BSIT 3B')

        self.sub_prog = Subject.objects.create(
            code='SUB-001',
            name='Programming',
            section=self.sec_3a,
            instructor=self.teacher,
        )
        self.sub_db = Subject.objects.create(
            code='SUB-002',
            name='Database',
            section=self.sec_3a,
            instructor=self.other_teacher,
        )
        self.sub_ds = Subject.objects.create(
            code='SUB-003',
            name='Data Structures',
            section=self.sec_3b,
            instructor=self.teacher,
        )

    def test_role_based_login_and_portal_isolation(self):
        # Teacher login redirects to teacher dashboard
        resp = self.client.post(
            reverse('login'),
            {'user_id': 'INS-001', 'password': 'teacher123'},
        )
        self.assertRedirects(resp, reverse('teacher_dashboard'))

        # Teacher cannot access Admin routes
        resp = self.client.get(reverse('students'))
        self.assertRedirects(resp, reverse('teacher_dashboard'))

        # Admin login redirects to admin dashboard
        self.client.logout()
        resp = self.client.post(
            reverse('login'),
            {'user_id': 'ADMIN-001', 'password': 'password123'},
        )
        self.assertRedirects(resp, reverse('dashboard'))

        # Admin cannot access Teacher Portal
        resp = self.client.get(reverse('teacher_attendance'))
        self.assertRedirects(resp, reverse('dashboard'))

    def test_admin_cannot_mark_attendance(self):
        self.client.force_login(self.admin)

        # GET works (view only)
        resp = self.client.get(reverse('attendance'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'View Only')

        # POST is forbidden
        resp = self.client.post(reverse('attendance'), {'date': timezone.localdate().isoformat()})
        self.assertEqual(resp.status_code, 403)

    def test_adding_student_auto_enrolls_section_subjects(self):
        self.client.force_login(self.admin)

        resp = self.client.post(
            reverse('student_create'),
            {
                'student_id': 'STU-001',
                'name': 'Alyssa Joyce M. Malate',
                'section': self.sec_3a.id,
            },
        )
        self.assertRedirects(resp, reverse('students'))

        student = Student.objects.get(student_id='STU-001')
        enrolled_ids = set(student.subjects.values_list('id', flat=True))
        self.assertEqual(enrolled_ids, {self.sub_prog.id, self.sub_db.id})

        # Switching section re-syncs subjects automatically
        self.client.post(
            reverse('student_edit', args=[student.pk]),
            {
                'student_id': 'STU-001',
                'name': 'Alyssa Joyce M. Malate',
                'section': self.sec_3b.id,
            },
        )
        student.refresh_from_db()
        self.assertEqual(set(student.subjects.values_list('id', flat=True)), {self.sub_ds.id})

    def test_adding_subject_auto_enrolls_existing_section_students(self):
        self.client.force_login(self.admin)
        student = Student.objects.create(
            student_id='STU-010',
            name='Gracy Q. Erediano',
            section=self.sec_3a,
        )
        student.sync_section_subjects()

        resp = self.client.post(
            reverse('subject_create'),
            {
                'code': 'SUB-099',
                'name': 'Web Systems',
                'section': self.sec_3a.id,
                'instructor': self.teacher.id,
            },
        )
        self.assertRedirects(resp, reverse('subjects'))
        new_sub = Subject.objects.get(code='SUB-099')
        self.assertTrue(student.subjects.filter(pk=new_sub.pk).exists())

    def test_instructor_crud_creates_and_deletes_unique_teacher_account(self):
        self.client.force_login(self.admin)

        resp = self.client.post(
            reverse('instructor_create'),
            {
                'instructor_id': 'INS-005',
                'name': 'Prof. Mia Santos',
                'password': 'miapassword',
            },
        )
        self.assertRedirects(resp, reverse('instructors'))
        inst = Instructor.objects.get(instructor_id='INS-005')
        self.assertEqual(inst.user.username, 'INS-005')
        self.assertFalse(inst.user.is_superuser)

        # New teacher can log in to Teacher Portal
        self.client.logout()
        login_resp = self.client.post(
            reverse('login'),
            {'user_id': 'INS-005', 'password': 'miapassword'},
        )
        self.assertRedirects(login_resp, reverse('teacher_dashboard'))

        # Admin edits password and deletes instructor + user account
        self.client.force_login(self.admin)
        self.client.post(
            reverse('instructor_edit', args=[inst.pk]),
            {
                'instructor_id': 'INS-005',
                'name': 'Prof. Mia Reyes',
                'new_password': 'newpassword99',
            },
        )
        inst.refresh_from_db()
        self.assertEqual(inst.name, 'Prof. Mia Reyes')
        self.assertTrue(inst.user.check_password('newpassword99'))

        self.client.post(reverse('instructor_delete', args=[inst.pk]))
        self.assertFalse(Instructor.objects.filter(pk=inst.pk).exists())
        self.assertFalse(User.objects.filter(username='INS-005').exists())

    def test_teacher_marks_only_own_subject_and_admin_exports_pdf(self):
        student = Student.objects.create(
            student_id='STU-001',
            name='Alyssa Joyce M. Malate',
            section=self.sec_3a,
        )
        student.sync_section_subjects()

        self.client.force_login(self.teacher_user)
        today = timezone.localdate()

        # Teacher sees enrolled student
        list_resp = self.client.get(reverse('teacher_students'))
        self.assertContains(list_resp, 'Alyssa Joyce M. Malate')
        self.assertContains(list_resp, 'Programming')

        # Teacher marks attendance for own subject
        resp = self.client.post(
            reverse('teacher_attendance'),
            {
                'subject_id': str(self.sub_prog.id),
                'date': today.isoformat(),
                'student_ids': [str(student.id)],
                f'status_{student.id}': 'PRESENT',
                f'time_in_{student.id}': '07:30',
            },
        )
        self.assertEqual(resp.status_code, 302)
        rec = AttendanceRecord.objects.get(student=student, subject=self.sub_prog, date=today)
        self.assertEqual(rec.status, AttendanceRecord.STATUS_PRESENT)
        self.assertEqual(rec.time_in, time(7, 30))
        self.assertEqual(rec.marked_by, self.teacher)

        # Teacher cannot mark another teacher's subject (404)
        forbidden = self.client.post(
            reverse('teacher_attendance'),
            {
                'subject_id': str(self.sub_db.id),
                'date': today.isoformat(),
                'student_ids': [str(student.id)],
                f'status_{student.id}': 'ABSENT',
            },
        )
        self.assertEqual(forbidden.status_code, 404)

        # Admin views attendance & exports PDF report
        self.client.force_login(self.admin)
        admin_att = self.client.get(reverse('attendance'))
        self.assertContains(admin_att, 'Alyssa Joyce M. Malate')
        self.assertContains(admin_att, 'Programming')

        pdf_resp = self.client.get(
            reverse('reports_export_pdf'),
            {'start_date': today.isoformat(), 'end_date': today.isoformat()},
        )
        self.assertEqual(pdf_resp.status_code, 200)
        self.assertEqual(pdf_resp['Content-Type'], 'application/pdf')
        self.assertTrue(pdf_resp.content.startswith(b'%PDF'))
