from django.urls import path
from . import views

urlpatterns = [
    path('login/', views.login_view, name='login'),
    path('register/', views.register_view, name='register'),
    path('logout/', views.logout_view, name='logout'),

    # Admin Portal
    path('', views.dashboard_view, name='dashboard'),

    path('subjects/', views.subjects_view, name='subjects'),
    path('sections/add/', views.section_create_view, name='section_create'),
    path('sections/<int:pk>/edit/', views.section_edit_view, name='section_edit'),
    path('sections/<int:pk>/delete/', views.section_delete_view, name='section_delete'),
    path('subjects/add/', views.subject_create_view, name='subject_create'),
    path('subjects/<int:pk>/edit/', views.subject_edit_view, name='subject_edit'),
    path('subjects/<int:pk>/delete/', views.subject_delete_view, name='subject_delete'),

    path('students/', views.students_view, name='students'),
    path('students/add/', views.student_create_view, name='student_create'),
    path('students/<int:pk>/edit/', views.student_edit_view, name='student_edit'),
    path('students/<int:pk>/delete/', views.student_delete_view, name='student_delete'),

    path('instructors/', views.instructors_view, name='instructors'),
    path('instructors/add/', views.instructor_create_view, name='instructor_create'),
    path('instructors/<int:pk>/edit/', views.instructor_edit_view, name='instructor_edit'),
    path('instructors/<int:pk>/delete/', views.instructor_delete_view, name='instructor_delete'),

    path('attendance/', views.attendance_view, name='attendance'),

    path('reports/', views.reports_view, name='reports'),
    path('reports/export-pdf/', views.reports_export_pdf_view, name='reports_export_pdf'),

    # Teacher Portal
    path('teacher/', views.teacher_dashboard_view, name='teacher_dashboard'),
    path('teacher/students/', views.teacher_students_view, name='teacher_students'),
    path('teacher/attendance/', views.teacher_attendance_view, name='teacher_attendance'),
]
