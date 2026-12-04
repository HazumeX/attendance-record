from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from django.db import transaction

from .models import Instructor, Section, Student, Subject


class PortalLoginForm(forms.Form):
    user_id = forms.CharField(
        label='User ID',
        max_length=150,
        widget=forms.TextInput(attrs={
            'placeholder': 'e.g. ADMIN-001 or INS-001',
            'autocomplete': 'username',
        }),
    )
    password = forms.CharField(
        label='Password',
        widget=forms.PasswordInput(attrs={
            'placeholder': 'Enter your password',
            'autocomplete': 'current-password',
        }),
    )

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        self.user_cache = None
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned = super().clean()
        user_id = cleaned.get('user_id', '').strip()
        password = cleaned.get('password')

        if user_id and password:
            user = authenticate(self.request, username=user_id, password=password)
            if user is None:
                raise forms.ValidationError('Invalid User ID or password.')
            is_admin = user.is_superuser
            is_teacher = hasattr(user, 'instructor_profile')
            if not user.is_active or not (is_admin or is_teacher):
                raise forms.ValidationError(
                    'Access restricted. Only Admin or Teacher accounts can sign in.'
                )
            self.user_cache = user
        return cleaned

    def get_user(self):
        return self.user_cache


class AdminRegisterForm(forms.Form):
    id_number = forms.CharField(
        label='ID Number',
        max_length=150,
        widget=forms.TextInput(attrs={'placeholder': 'e.g. ADMIN-002'}),
    )
    name = forms.CharField(
        label='Name',
        max_length=150,
        widget=forms.TextInput(attrs={'placeholder': 'Full name'}),
    )
    password = forms.CharField(
        label='Password',
        min_length=6,
        widget=forms.PasswordInput(attrs={'placeholder': 'At least 6 characters'}),
    )
    confirm_password = forms.CharField(
        label='Confirm Password',
        widget=forms.PasswordInput(attrs={'placeholder': 'Repeat password'}),
    )

    def clean_id_number(self):
        id_number = self.cleaned_data['id_number'].strip().upper()
        if User.objects.filter(username__iexact=id_number).exists():
            raise forms.ValidationError('This ID Number is already registered.')
        return id_number

    def clean(self):
        cleaned = super().clean()
        password = cleaned.get('password')
        confirm_password = cleaned.get('confirm_password')
        if password and confirm_password and password != confirm_password:
            self.add_error('confirm_password', 'Passwords do not match.')
        return cleaned

    def save(self):
        user = User.objects.create_user(
            username=self.cleaned_data['id_number'],
            first_name=self.cleaned_data['name'].strip(),
            password=self.cleaned_data['password'],
        )
        user.is_staff = True
        user.is_superuser = True
        user.save()
        return user


class SectionForm(forms.ModelForm):
    class Meta:
        model = Section
        fields = ['name']

    def clean_name(self):
        name = self.cleaned_data['name'].strip().upper()
        qs = Section.objects.filter(name__iexact=name)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError('A section with this name already exists.')
        return name


class SubjectForm(forms.ModelForm):
    class Meta:
        model = Subject
        fields = ['code', 'name', 'section', 'instructor']

    def clean_code(self):
        return self.cleaned_data.get('code', '').strip().upper()

    def clean_name(self):
        return self.cleaned_data['name'].strip()

    def save(self, commit=True):
        old_section_id = None
        if self.instance.pk:
            old_section_id = (
                Subject.objects.filter(pk=self.instance.pk)
                .values_list('section_id', flat=True)
                .first()
            )
        subject = super().save(commit=commit)
        if commit:
            if old_section_id and old_section_id != subject.section_id:
                subject.students.clear()
            section_students = Student.objects.filter(section=subject.section)
            subject.students.add(*section_students)
        return subject


class StudentForm(forms.ModelForm):
    class Meta:
        model = Student
        fields = ['student_id', 'name', 'section']

    def clean_student_id(self):
        return self.cleaned_data['student_id'].strip().upper()

    def clean_name(self):
        return self.cleaned_data['name'].strip()

    def save(self, commit=True):
        student = super().save(commit=commit)
        if commit:
            student.sync_section_subjects()
        return student


class InstructorCreateForm(forms.Form):
    instructor_id = forms.CharField(max_length=20)
    name = forms.CharField(max_length=150)
    password = forms.CharField(min_length=6, widget=forms.PasswordInput)

    def clean_instructor_id(self):
        instructor_id = self.cleaned_data['instructor_id'].strip().upper()
        if Instructor.objects.filter(instructor_id__iexact=instructor_id).exists():
            raise forms.ValidationError('An instructor with this ID already exists.')
        if User.objects.filter(username__iexact=instructor_id).exists():
            raise forms.ValidationError('This User ID is already taken by another account.')
        return instructor_id

    def clean_name(self):
        return self.cleaned_data['name'].strip()

    @transaction.atomic
    def save(self):
        instructor_id = self.cleaned_data['instructor_id']
        name = self.cleaned_data['name']
        password = self.cleaned_data['password']

        user = User.objects.create_user(
            username=instructor_id,
            first_name=name,
            password=password,
        )
        user.is_staff = True
        user.is_superuser = False
        user.save()

        return Instructor.objects.create(
            user=user,
            instructor_id=instructor_id,
            name=name,
        )


class InstructorEditForm(forms.Form):
    instructor_id = forms.CharField(max_length=20)
    name = forms.CharField(max_length=150)
    new_password = forms.CharField(
        min_length=6,
        required=False,
        widget=forms.PasswordInput,
    )

    def __init__(self, *args, instructor=None, **kwargs):
        self.instructor = instructor
        super().__init__(*args, **kwargs)

    def clean_instructor_id(self):
        instructor_id = self.cleaned_data['instructor_id'].strip().upper()
        if (
            Instructor.objects.filter(instructor_id__iexact=instructor_id)
            .exclude(pk=self.instructor.pk)
            .exists()
        ):
            raise forms.ValidationError('Another instructor already uses this ID.')
        if (
            User.objects.filter(username__iexact=instructor_id)
            .exclude(pk=self.instructor.user_id)
            .exists()
        ):
            raise forms.ValidationError('This User ID is already used by another account.')
        return instructor_id

    def clean_name(self):
        return self.cleaned_data['name'].strip()

    @transaction.atomic
    def save(self):
        instructor_id = self.cleaned_data['instructor_id']
        name = self.cleaned_data['name']
        new_password = self.cleaned_data.get('new_password')

        user = self.instructor.user
        user.username = instructor_id
        user.first_name = name
        if new_password:
            user.set_password(new_password)
        user.save()

        self.instructor.instructor_id = instructor_id
        self.instructor.name = name
        self.instructor.save()
        return self.instructor
