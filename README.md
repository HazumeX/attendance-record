# Attendance Record (Django)

A clean, minimal, blush-rose **Attendance Record** web application built with Django featuring role-separated **Admin** and **Teacher** portals.

## Features

- **Role-Based Authentication**
  - **Admin Portal (`/`)**: Full CRUD for Sections, Subjects (by section), Students (with section dropdown & automatic subject enrollment), and Instructors (automatically provisioning unique Teacher Portal login accounts). Attendance is **view-only** for admins, with filterable **Reports**, **Print**, and **PDF Export** (ReportLab).
  - **Teacher Portal (`/teacher/`)**: Each instructor signs in with their unique `INS-00X` account to view their assigned subjects, see enrolled students, and mark/save daily attendance (`Present`, `Late`, `Absent`, and `Time In`).
- **Auto-Enrollment Logic**
  - Adding a student to a section automatically enrolls them in all subjects assigned to that section.
  - Adding a new subject to a section automatically enrolls all existing students in that section.

## Quick Start

```bash
python -m venv .venv
# Windows PowerShell
.\.venv\Scripts\Activate.ps1

pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

## Demo Accounts (after `seed_demo`)

| Role | User ID | Password |
| :--- | :--- | :--- |
| Admin | `ADMIN-001` | `admin123` |
| Teacher 1 | `INS-001` | `teacher123` |
| Teacher 2 | `INS-002` | `teacher123` |
| Teacher 3 | `INS-003` | `teacher123` |

## Tests

```bash
python manage.py test
```
