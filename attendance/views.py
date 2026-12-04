from datetime import date, datetime
from functools import wraps
from io import BytesIO
import re

from django.contrib import messages
from django.contrib.auth import login, logout
from django.db.models import Count, ProtectedError, Q
from django.http import HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .forms import (
    AdminRegisterForm,
    InstructorCreateForm,
    InstructorEditForm,
    PortalLoginForm,
    SectionForm,
    StudentForm,
    SubjectForm,
)
from .models import AttendanceRecord, Instructor, Section, Student, Subject


def _is_admin(user):
    return user.is_authenticated and user.is_superuser


def _is_teacher(user):
    return user.is_authenticated and hasattr(user, 'instructor_profile') and not user.is_superuser


def admin_only(view_func):
    """Allow only authenticated Admin accounts."""
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect(f"{reverse('login')}?next={request.get_full_path()}")
        if _is_teacher(request.user):
            return redirect('teacher_dashboard')
        if not _is_admin(request.user):
            logout(request)
            messages.error(request, 'Admin account required.')
            return redirect('login')
        return view_func(request, *args, **kwargs)

    return _wrapped


def teacher_only(view_func):
    """Allow only authenticated Instructor/Teacher accounts."""
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect(f"{reverse('login')}?next={request.get_full_path()}")
        if _is_admin(request.user):
            messages.info(request, 'Only teacher accounts can access the Teacher Portal and mark attendance.')
            return redirect('dashboard')
        if not _is_teacher(request.user):
            logout(request)
            messages.error(request, 'Teacher account required.')
            return redirect('login')
        return view_func(request, *args, **kwargs)

    return _wrapped


def _next_code(queryset, field_name, prefix):
    """Suggest the next sequential ID like STU-001, INS-001, or SUB-001."""
    max_num = 0
    pattern = re.compile(rf'^{re.escape(prefix)}-(\d+)$', re.IGNORECASE)
    for value in queryset.values_list(field_name, flat=True):
        if not value:
            continue
        match = pattern.match(value.strip())
        if match:
            max_num = max(max_num, int(match.group(1)))
    return f'{prefix}-{max_num + 1:03d}'


def _parse_date(raw_value, fallback):
    if not raw_value:
        return fallback
    try:
        return date.fromisoformat(raw_value)
    except ValueError:
        return fallback


def _flash_form_errors(request, form):
    for field, errors in form.errors.items():
        label = '' if field == '__all__' else f'{field.replace("_", " ").title()}: '
        for err in errors:
            messages.error(request, f'{label}{err}')


def _get_report_data(request):
    today = timezone.localdate()
    default_start = today.replace(day=1)

    start_date = _parse_date(request.GET.get('start_date'), default_start)
    end_date = _parse_date(request.GET.get('end_date'), today)
    if start_date > end_date:
        start_date, end_date = end_date, start_date

    section_id = request.GET.get('section', '').strip()
    subject_id = request.GET.get('subject', '').strip()

    records = AttendanceRecord.objects.filter(
        date__range=(start_date, end_date)
    ).select_related('student', 'student__section', 'subject', 'marked_by')

    selected_section_obj = None
    if section_id.isdigit():
        selected_section_obj = Section.objects.filter(pk=int(section_id)).first()
        if selected_section_obj:
            records = records.filter(student__section=selected_section_obj)

    selected_subject_obj = None
    if subject_id.isdigit():
        selected_subject_obj = Subject.objects.filter(pk=int(subject_id)).first()
        if selected_subject_obj:
            records = records.filter(subject=selected_subject_obj)

    present_count = records.filter(status=AttendanceRecord.STATUS_PRESENT).count()
    late_count = records.filter(status=AttendanceRecord.STATUS_LATE).count()
    absent_count = records.filter(status=AttendanceRecord.STATUS_ABSENT).count()

    return {
        'start_date': start_date,
        'end_date': end_date,
        'sections': Section.objects.all(),
        'subjects': Subject.objects.select_related('section').all(),
        'selected_section': str(selected_section_obj.id) if selected_section_obj else '',
        'selected_section_name': selected_section_obj.name if selected_section_obj else 'All Sections',
        'selected_subject': str(selected_subject_obj.id) if selected_subject_obj else '',
        'selected_subject_name': str(selected_subject_obj) if selected_subject_obj else 'All Subjects',
        'records': records.order_by('-date', 'subject__name', 'student__student_id'),
        'present_count': present_count,
        'late_count': late_count,
        'absent_count': absent_count,
        'total_records': records.count(),
    }


# ---------------------------------------------------------------------------
# Auth Views
# ---------------------------------------------------------------------------

def login_view(request):
    if _is_admin(request.user):
        return redirect('dashboard')
    if _is_teacher(request.user):
        return redirect('teacher_dashboard')

    form = PortalLoginForm(request=request, data=request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.get_user()
        login(request, user)
        if _is_teacher(user):
            return redirect('teacher_dashboard')
        next_url = request.GET.get('next')
        if next_url and next_url.startswith('/'):
            return redirect(next_url)
        return redirect('dashboard')

    return render(request, 'attendance/login.html', {'form': form})


def register_view(request):
    if _is_admin(request.user):
        return redirect('dashboard')
    if _is_teacher(request.user):
        return redirect('teacher_dashboard')

    form = AdminRegisterForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, f'Welcome, {user.first_name or user.username}! Your admin account is ready.')
        return redirect('dashboard')

    return render(request, 'attendance/register.html', {'form': form})


@require_POST
def logout_view(request):
    logout(request)
    messages.info(request, 'You have been signed out.')
    return redirect('login')


# ---------------------------------------------------------------------------
# Admin Portal Views
# ---------------------------------------------------------------------------

@admin_only
def dashboard_view(request):
    today = timezone.localdate()
    total_students = Student.objects.count()
    total_instructors = Instructor.objects.count()
    total_subjects = Subject.objects.count()

    today_records = AttendanceRecord.objects.filter(date=today).select_related(
        'student', 'student__section', 'subject', 'marked_by'
    )
    present_count = today_records.filter(status=AttendanceRecord.STATUS_PRESENT).count()
    late_count = today_records.filter(status=AttendanceRecord.STATUS_LATE).count()
    absent_count = today_records.filter(status=AttendanceRecord.STATUS_ABSENT).count()

    today_total = today_records.count()
    attendance_rate = round((present_count / today_total) * 100) if today_total else 0

    recent_records = today_records.order_by('-updated_at', 'student__student_id')[:6]
    showing_today = True
    if not recent_records.exists():
        recent_records = (
            AttendanceRecord.objects.select_related('student', 'student__section', 'subject', 'marked_by')
            .order_by('-date', '-updated_at')[:6]
        )
        showing_today = False

    context = {
        'active_page': 'dashboard',
        'today': today,
        'total_students': total_students,
        'total_instructors': total_instructors,
        'total_subjects': total_subjects,
        'present_count': present_count,
        'late_count': late_count,
        'absent_count': absent_count,
        'today_total': today_total,
        'attendance_rate': attendance_rate,
        'recent_records': recent_records,
        'showing_today': showing_today,
    }
    return render(request, 'attendance/dashboard.html', context)


# --- Sections & Subjects CRUD (Admin) ---

@admin_only
def subjects_view(request):
    query = request.GET.get('q', '').strip()
    section_filter = request.GET.get('section', '').strip()

    sections = Section.objects.annotate(
        subject_count=Count('subjects', distinct=True),
        student_count=Count('students', distinct=True),
    )

    subjects = Subject.objects.select_related('section', 'instructor').annotate(
        enrolled_count=Count('students', distinct=True)
    )
    if section_filter.isdigit():
        subjects = subjects.filter(section_id=int(section_filter))
    if query:
        subjects = subjects.filter(
            Q(code__icontains=query)
            | Q(name__icontains=query)
            | Q(section__name__icontains=query)
            | Q(instructor__name__icontains=query)
        )

    context = {
        'active_page': 'subjects',
        'sections': sections,
        'subjects': subjects,
        'instructors': Instructor.objects.all(),
        'query': query,
        'selected_section': section_filter,
        'next_subject_code': _next_code(Subject.objects.all(), 'code', 'SUB'),
    }
    return render(request, 'attendance/subjects.html', context)


@admin_only
@require_POST
def section_create_view(request):
    form = SectionForm(request.POST)
    if form.is_valid():
        section = form.save()
        messages.success(request, f'Added section {section.name}.')
    else:
        _flash_form_errors(request, form)
    return redirect('subjects')


@admin_only
@require_POST
def section_edit_view(request, pk):
    section = get_object_or_404(Section, pk=pk)
    form = SectionForm(request.POST, instance=section)
    if form.is_valid():
        section = form.save()
        messages.success(request, f'Updated section to {section.name}.')
    else:
        _flash_form_errors(request, form)
    return redirect('subjects')


@admin_only
@require_POST
def section_delete_view(request, pk):
    section = get_object_or_404(Section, pk=pk)
    name = section.name
    try:
        section.delete()
        messages.success(request, f'Removed section {name}.')
    except ProtectedError:
        messages.error(
            request,
            f'Cannot delete section {name} while students are still enrolled in it.',
        )
    return redirect('subjects')


@admin_only
@require_POST
def subject_create_view(request):
    form = SubjectForm(request.POST)
    if form.is_valid():
        subject = form.save()
        enrolled = subject.students.count()
        messages.success(
            request,
            f'Added subject {subject.name} to {subject.section.name} ({enrolled} student{"s" if enrolled != 1 else ""} auto-enrolled).',
        )
    else:
        _flash_form_errors(request, form)
    return redirect('subjects')


@admin_only
@require_POST
def subject_edit_view(request, pk):
    subject = get_object_or_404(Subject, pk=pk)
    form = SubjectForm(request.POST, instance=subject)
    if form.is_valid():
        subject = form.save()
        messages.success(request, f'Updated subject {subject.name} ({subject.section.name}).')
    else:
        _flash_form_errors(request, form)
    return redirect('subjects')


@admin_only
@require_POST
def subject_delete_view(request, pk):
    subject = get_object_or_404(Subject, pk=pk)
    label = str(subject)
    subject.delete()
    messages.success(request, f'Removed subject {label}.')
    return redirect('subjects')


# --- Students CRUD (Admin) ---

@admin_only
def students_view(request):
    query = request.GET.get('q', '').strip()
    section_filter = request.GET.get('section', '').strip()

    students = Student.objects.select_related('section').prefetch_related('subjects')
    if section_filter.isdigit():
        students = students.filter(section_id=int(section_filter))
    if query:
        students = students.filter(
            Q(student_id__icontains=query)
            | Q(name__icontains=query)
            | Q(section__name__icontains=query)
        )

    context = {
        'active_page': 'students',
        'students': students,
        'sections': Section.objects.prefetch_related('subjects').all(),
        'query': query,
        'selected_section': section_filter,
        'next_student_id': _next_code(Student.objects.all(), 'student_id', 'STU'),
    }
    return render(request, 'attendance/students.html', context)


@admin_only
@require_POST
def student_create_view(request):
    form = StudentForm(request.POST)
    if form.is_valid():
        student = form.save()
        sub_count = student.subjects.count()
        messages.success(
            request,
            f'Added {student.name} ({student.section.name}) — automatically enrolled in {sub_count} subject{"s" if sub_count != 1 else ""}.',
        )
    else:
        _flash_form_errors(request, form)
    return redirect('students')


@admin_only
@require_POST
def student_edit_view(request, pk):
    student = get_object_or_404(Student, pk=pk)
    form = StudentForm(request.POST, instance=student)
    if form.is_valid():
        student = form.save()
        sub_count = student.subjects.count()
        messages.success(
            request,
            f'Updated {student.name} ({student.section.name}, {sub_count} subject{"s" if sub_count != 1 else ""} synced).',
        )
    else:
        _flash_form_errors(request, form)
    return redirect('students')


@admin_only
@require_POST
def student_delete_view(request, pk):
    student = get_object_or_404(Student, pk=pk)
    name = student.name
    student.delete()
    messages.success(request, f'Removed student {name}.')
    return redirect('students')


# --- Instructors CRUD + Teacher Accounts (Admin) ---

@admin_only
def instructors_view(request):
    query = request.GET.get('q', '').strip()
    instructors = Instructor.objects.select_related('user').prefetch_related('subjects__section')
    if query:
        instructors = instructors.filter(
            Q(instructor_id__icontains=query)
            | Q(name__icontains=query)
            | Q(subjects__name__icontains=query)
        ).distinct()

    context = {
        'active_page': 'instructors',
        'instructors': instructors,
        'query': query,
        'next_instructor_id': _next_code(Instructor.objects.all(), 'instructor_id', 'INS'),
    }
    return render(request, 'attendance/instructors.html', context)


@admin_only
@require_POST
def instructor_create_view(request):
    form = InstructorCreateForm(request.POST)
    if form.is_valid():
        instructor = form.save()
        messages.success(
            request,
            f'Added instructor {instructor.name} with Teacher Portal login ID "{instructor.instructor_id}".',
        )
    else:
        _flash_form_errors(request, form)
    return redirect('instructors')


@admin_only
@require_POST
def instructor_edit_view(request, pk):
    instructor = get_object_or_404(Instructor, pk=pk)
    form = InstructorEditForm(request.POST, instructor=instructor)
    if form.is_valid():
        instructor = form.save()
        messages.success(request, f'Updated instructor {instructor.name} ({instructor.instructor_id}).')
    else:
        _flash_form_errors(request, form)
    return redirect('instructors')


@admin_only
@require_POST
def instructor_delete_view(request, pk):
    instructor = get_object_or_404(Instructor, pk=pk)
    name = instructor.name
    instructor.user.delete()
    messages.success(request, f'Removed instructor {name} and their Teacher Portal account.')
    return redirect('instructors')


# --- Admin Attendance (VIEW ONLY) ---

@admin_only
def attendance_view(request):
    if request.method == 'POST':
        return HttpResponseForbidden('Only teachers can mark or update student attendance.')

    today = timezone.localdate()
    selected_date = _parse_date(request.GET.get('date'), today)
    section_filter = request.GET.get('section', '').strip()
    subject_filter = request.GET.get('subject', '').strip()
    status_filter = request.GET.get('status', '').strip().upper()

    records = AttendanceRecord.objects.filter(date=selected_date).select_related(
        'student', 'student__section', 'subject', 'marked_by'
    )
    if section_filter.isdigit():
        records = records.filter(student__section_id=int(section_filter))
    if subject_filter.isdigit():
        records = records.filter(subject_id=int(subject_filter))
    if status_filter in {
        AttendanceRecord.STATUS_PRESENT,
        AttendanceRecord.STATUS_LATE,
        AttendanceRecord.STATUS_ABSENT,
    }:
        records = records.filter(status=status_filter)

    context = {
        'active_page': 'attendance',
        'selected_date': selected_date,
        'selected_section': section_filter,
        'selected_subject': subject_filter,
        'selected_status': status_filter,
        'sections': Section.objects.all(),
        'subjects': Subject.objects.select_related('section').all(),
        'records': records.order_by('subject__name', 'student__student_id'),
    }
    return render(request, 'attendance/attendance.html', context)


# --- Admin Reports & PDF Export ---

@admin_only
def reports_view(request):
    context = _get_report_data(request)
    context['active_page'] = 'reports'
    return render(request, 'attendance/reports.html', context)


@admin_only
def reports_export_pdf_view(request):
    data = _get_report_data(request)

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        rightMargin=0.55 * inch,
        leftMargin=0.55 * inch,
        topMargin=0.6 * inch,
        bottomMargin=0.6 * inch,
    )

    styles = getSampleStyleSheet()
    rose_dark = colors.HexColor('#4A2535')
    rose_accent = colors.HexColor('#C95B82')
    rose_soft = colors.HexColor('#FDEEF3')
    rose_border = colors.HexColor('#F3C8D7')

    title_style = ParagraphStyle(
        'ReportTitle',
        parent=styles['Heading1'],
        fontName='Helvetica-Bold',
        fontSize=17,
        textColor=rose_dark,
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        'ReportSub',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=9.5,
        textColor=colors.HexColor('#7D5868'),
        spaceAfter=14,
    )

    period_label = (
        f"{data['start_date'].strftime('%b %d, %Y')} – {data['end_date'].strftime('%b %d, %Y')}"
    )

    elements = [
        Paragraph('Attendance Record — Summary Report', title_style),
        Paragraph(
            f"Period: {period_label} &nbsp;|&nbsp; Section: {data['selected_section_name']} &nbsp;|&nbsp; Subject: {data['selected_subject_name']}",
            subtitle_style,
        ),
    ]

    summary_table = Table(
        [
            ['Present Records', 'Late Records', 'Absent Records', 'Total Records'],
            [
                str(data['present_count']),
                str(data['late_count']),
                str(data['absent_count']),
                str(data['total_records']),
            ],
        ],
        colWidths=[1.85 * inch] * 4,
    )
    summary_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), rose_soft),
        ('TEXTCOLOR', (0, 0), (-1, 0), rose_dark),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 9),
        ('FONTNAME', (0, 1), (-1, 1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 1), (-1, 1), 15),
        ('TEXTCOLOR', (0, 1), (-1, 1), rose_accent),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ('BOX', (0, 0), (-1, -1), 0.75, rose_border),
        ('INNERGRID', (0, 0), (-1, -1), 0.5, rose_border),
    ]))
    elements.append(summary_table)
    elements.append(Spacer(1, 16))

    rows = [['Date', 'Student', 'Section', 'Subject', 'Time In', 'Status']]
    for rec in data['records']:
        time_display = rec.time_in.strftime('%I:%M %p').lstrip('0') if rec.time_in else '-'
        rows.append([
            rec.date.strftime('%b %d, %Y'),
            f'{rec.student.name} ({rec.student.student_id})',
            rec.student.section.name,
            rec.subject.name,
            time_display,
            rec.get_status_display(),
        ])

    if len(rows) == 1:
        rows.append(['—', 'No attendance records found for this filter.', '—', '—', '—', '—'])

    detail_table = Table(
        rows,
        colWidths=[0.95 * inch, 2.25 * inch, 0.9 * inch, 1.4 * inch, 0.9 * inch, 0.95 * inch],
        repeatRows=1,
    )
    detail_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), rose_accent),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 8.5),
        ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 1), (-1, -1), 8),
        ('TEXTCOLOR', (0, 1), (-1, -1), rose_dark),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#FFF8FA')]),
        ('GRID', (0, 0), (-1, -1), 0.4, rose_border),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('LEFTPADDING', (0, 0), (-1, -1), 5),
        ('RIGHTPADDING', (0, 0), (-1, -1), 5),
    ]))
    elements.append(detail_table)

    doc.build(elements)
    pdf_bytes = buffer.getvalue()
    buffer.close()

    filename = f"attendance_report_{data['start_date'].isoformat()}_to_{data['end_date'].isoformat()}.pdf"
    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


# ---------------------------------------------------------------------------
# Teacher Portal Views
# ---------------------------------------------------------------------------

@teacher_only
def teacher_dashboard_view(request):
    instructor = request.user.instructor_profile
    today = timezone.localdate()

    my_subjects = (
        Subject.objects.filter(instructor=instructor)
        .select_related('section')
        .annotate(enrolled_count=Count('students', distinct=True))
    )
    enrolled_students_count = (
        Student.objects.filter(subjects__in=my_subjects).distinct().count()
    )

    today_records = AttendanceRecord.objects.filter(
        subject__in=my_subjects,
        date=today,
    ).select_related('student', 'student__section', 'subject')

    present_count = today_records.filter(status=AttendanceRecord.STATUS_PRESENT).count()
    late_count = today_records.filter(status=AttendanceRecord.STATUS_LATE).count()
    absent_count = today_records.filter(status=AttendanceRecord.STATUS_ABSENT).count()

    total_expected = sum(sub.enrolled_count for sub in my_subjects)
    attendance_rate = round((present_count / total_expected) * 100) if total_expected else 0

    recent_records = today_records.order_by('-updated_at', 'student__student_id')[:6]
    showing_today = True
    if not recent_records.exists():
        recent_records = (
            AttendanceRecord.objects.filter(subject__in=my_subjects)
            .select_related('student', 'student__section', 'subject')
            .order_by('-date', '-updated_at')[:6]
        )
        showing_today = False

    context = {
        'active_page': 'teacher_dashboard',
        'instructor': instructor,
        'today': today,
        'my_subjects': my_subjects,
        'enrolled_students_count': enrolled_students_count,
        'present_count': present_count,
        'late_count': late_count,
        'absent_count': absent_count,
        'total_expected': total_expected,
        'attendance_rate': attendance_rate,
        'recent_records': recent_records,
        'showing_today': showing_today,
    }
    return render(request, 'attendance/teacher_dashboard.html', context)


@teacher_only
def teacher_students_view(request):
    instructor = request.user.instructor_profile
    my_subjects = Subject.objects.filter(instructor=instructor).select_related('section')

    selected_subject_id = request.GET.get('subject', '').strip()
    query = request.GET.get('q', '').strip()

    filtered_subjects = my_subjects
    if selected_subject_id.isdigit():
        filtered_subjects = my_subjects.filter(pk=int(selected_subject_id))

    enrollments = []
    for subject in filtered_subjects.prefetch_related('students__section'):
        students = subject.students.all()
        if query:
            students = students.filter(
                Q(student_id__icontains=query)
                | Q(name__icontains=query)
                | Q(section__name__icontains=query)
            )
        for student in students.order_by('student_id'):
            enrollments.append({
                'student': student,
                'subject': subject,
            })

    context = {
        'active_page': 'teacher_students',
        'instructor': instructor,
        'my_subjects': my_subjects,
        'selected_subject': selected_subject_id,
        'query': query,
        'enrollments': enrollments,
    }
    return render(request, 'attendance/teacher_students.html', context)


@teacher_only
def teacher_attendance_view(request):
    instructor = request.user.instructor_profile
    today = timezone.localdate()
    my_subjects = list(
        Subject.objects.filter(instructor=instructor).select_related('section')
    )

    if request.method == 'POST':
        subject_id = request.POST.get('subject_id', '').strip()
        selected_date = _parse_date(request.POST.get('date'), today)
        selected_status = request.POST.get('filter_status', '').strip().upper()

        subject = get_object_or_404(Subject, pk=subject_id, instructor=instructor)
        enrolled_ids = set(subject.students.values_list('id', flat=True))
        valid_statuses = {choice[0] for choice in AttendanceRecord.STATUS_CHOICES}

        saved_count = 0
        for raw_id in request.POST.getlist('student_ids'):
            try:
                sid = int(raw_id)
            except ValueError:
                continue
            if sid not in enrolled_ids:
                continue

            status_val = request.POST.get(f'status_{sid}', '').strip().upper()
            if status_val not in valid_statuses:
                continue

            time_raw = request.POST.get(f'time_in_{sid}', '').strip()
            parsed_time = None
            if status_val != AttendanceRecord.STATUS_ABSENT and time_raw:
                try:
                    parsed_time = datetime.strptime(time_raw, '%H:%M').time()
                except ValueError:
                    parsed_time = None

            AttendanceRecord.objects.update_or_create(
                student_id=sid,
                subject=subject,
                date=selected_date,
                defaults={
                    'status': status_val,
                    'time_in': parsed_time,
                    'marked_by': instructor,
                },
            )
            saved_count += 1

        messages.success(
            request,
            f'Saved {subject.name} ({subject.section.name}) attendance for {saved_count} student{"s" if saved_count != 1 else ""} on {selected_date.strftime("%b %d, %Y")}.',
        )

        redirect_url = f"{reverse('teacher_attendance')}?subject={subject.id}&date={selected_date.isoformat()}"
        if selected_status:
            redirect_url += f'&status={selected_status}'
        return redirect(redirect_url)

    selected_date = _parse_date(request.GET.get('date'), today)
    selected_status = request.GET.get('status', '').strip().upper()
    subject_param = request.GET.get('subject', '').strip()

    selected_subject = None
    if my_subjects:
        if subject_param.isdigit():
            selected_subject = next(
                (s for s in my_subjects if s.id == int(subject_param)),
                my_subjects[0],
            )
        else:
            selected_subject = my_subjects[0]

    rows = []
    if selected_subject:
        existing_map = {
            rec.student_id: rec
            for rec in AttendanceRecord.objects.filter(
                subject=selected_subject,
                date=selected_date,
            )
        }
        for student in selected_subject.students.select_related('section').order_by('student_id'):
            record = existing_map.get(student.id)
            current_status = record.status if record else ''
            if selected_status:
                if selected_status == 'UNMARKED' and current_status:
                    continue
                if selected_status != 'UNMARKED' and current_status != selected_status:
                    continue
            rows.append({
                'student': student,
                'status': current_status or AttendanceRecord.STATUS_PRESENT,
                'is_marked': record is not None,
                'time_in': record.time_in.strftime('%H:%M') if (record and record.time_in) else '',
            })

    context = {
        'active_page': 'teacher_attendance',
        'instructor': instructor,
        'my_subjects': my_subjects,
        'selected_subject': selected_subject,
        'selected_date': selected_date,
        'selected_status': selected_status,
        'rows': rows,
    }
    return render(request, 'attendance/teacher_attendance.html', context)
