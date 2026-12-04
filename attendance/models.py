from django.contrib.auth.models import User
from django.db import models
from django.utils import timezone


class Section(models.Model):
    name = models.CharField(max_length=50, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class Instructor(models.Model):
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='instructor_profile',
    )
    instructor_id = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=150)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['instructor_id']

    def __str__(self):
        return f'{self.instructor_id} - {self.name}'


class Subject(models.Model):
    code = models.CharField(max_length=20, blank=True)
    name = models.CharField(max_length=120)
    section = models.ForeignKey(
        Section,
        on_delete=models.CASCADE,
        related_name='subjects',
    )
    instructor = models.ForeignKey(
        Instructor,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='subjects',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['section__name', 'name']
        constraints = [
            models.UniqueConstraint(
                fields=['name', 'section'],
                name='unique_subject_per_section',
            )
        ]

    def __str__(self):
        return f'{self.name} ({self.section.name})'


class Student(models.Model):
    student_id = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=150)
    section = models.ForeignKey(
        Section,
        on_delete=models.PROTECT,
        related_name='students',
    )
    subjects = models.ManyToManyField(
        Subject,
        blank=True,
        related_name='students',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['student_id']

    def sync_section_subjects(self):
        """Automatically enroll this student in all subjects of their section."""
        section_subjects = Subject.objects.filter(section=self.section)
        self.subjects.set(section_subjects)

    def __str__(self):
        return f'{self.student_id} - {self.name}'


class AttendanceRecord(models.Model):
    STATUS_PRESENT = 'PRESENT'
    STATUS_LATE = 'LATE'
    STATUS_ABSENT = 'ABSENT'

    STATUS_CHOICES = [
        (STATUS_PRESENT, 'Present'),
        (STATUS_LATE, 'Late'),
        (STATUS_ABSENT, 'Absent'),
    ]

    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name='attendance_records',
    )
    subject = models.ForeignKey(
        Subject,
        on_delete=models.CASCADE,
        related_name='attendance_records',
    )
    date = models.DateField(default=timezone.localdate)
    time_in = models.TimeField(null=True, blank=True)
    status = models.CharField(
        max_length=10,
        choices=STATUS_CHOICES,
        default=STATUS_PRESENT,
    )
    marked_by = models.ForeignKey(
        Instructor,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='marked_records',
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-date', 'subject__name', 'student__student_id']
        constraints = [
            models.UniqueConstraint(
                fields=['student', 'subject', 'date'],
                name='unique_student_subject_daily_attendance',
            )
        ]

    def __str__(self):
        return f'{self.student.name} · {self.subject.name} ({self.date}) - {self.get_status_display()}'
