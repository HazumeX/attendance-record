from django.contrib import admin
from .models import AttendanceRecord, Instructor, Section, Student, Subject


@admin.register(Section)
class SectionAdmin(admin.ModelAdmin):
    list_display = ('name', 'created_at')
    search_fields = ('name',)


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'section', 'instructor', 'created_at')
    list_filter = ('section', 'instructor')
    search_fields = ('code', 'name', 'section__name', 'instructor__name')


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ('student_id', 'name', 'section', 'created_at')
    search_fields = ('student_id', 'name', 'section__name')
    list_filter = ('section',)


@admin.register(Instructor)
class InstructorAdmin(admin.ModelAdmin):
    list_display = ('instructor_id', 'name', 'user', 'created_at')
    search_fields = ('instructor_id', 'name', 'user__username')


@admin.register(AttendanceRecord)
class AttendanceRecordAdmin(admin.ModelAdmin):
    list_display = ('student', 'subject', 'date', 'time_in', 'status', 'marked_by', 'updated_at')
    list_filter = ('date', 'status', 'subject', 'student__section')
    search_fields = ('student__student_id', 'student__name', 'subject__name')
