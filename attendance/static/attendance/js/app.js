document.addEventListener('DOMContentLoaded', () => {
  const openModal = (id) => {
    const el = document.getElementById(id);
    if (el) el.classList.add('open');
  };
  const closeModal = (el) => {
    if (el) el.classList.remove('open');
  };

  // Delegated click handler so modals & edit triggers always work reliably
  document.addEventListener('click', (e) => {
    // Mobile sidebar toggle
    if (e.target.closest('#mobileMenuBtn')) {
      const sidebar = document.getElementById('sidebar');
      if (sidebar) sidebar.classList.toggle('open');
      return;
    }

    // Open generic modal
    const openBtn = e.target.closest('[data-open-modal]');
    if (openBtn) {
      openModal(openBtn.dataset.openModal);
      return;
    }

    // Close modal button
    const closeBtn = e.target.closest('[data-close-modal]');
    if (closeBtn) {
      closeModal(closeBtn.closest('.modal-backdrop'));
      return;
    }

    // Close modal on backdrop click
    if (e.target.classList && e.target.classList.contains('modal-backdrop')) {
      closeModal(e.target);
      return;
    }

    // Edit Section Modal
    const editSectionBtn = e.target.closest('[data-edit-section]');
    if (editSectionBtn) {
      const form = document.getElementById('editSectionForm');
      if (!form) return;
      form.action = editSectionBtn.dataset.url;
      form.querySelector('[name="name"]').value = editSectionBtn.dataset.name;
      openModal('editSectionModal');
      return;
    }

    // Edit Subject Modal
    const editSubjectBtn = e.target.closest('[data-edit-subject]');
    if (editSubjectBtn) {
      const form = document.getElementById('editSubjectForm');
      if (!form) return;
      form.action = editSubjectBtn.dataset.url;
      form.querySelector('[name="code"]').value = editSubjectBtn.dataset.code || '';
      form.querySelector('[name="name"]').value = editSubjectBtn.dataset.name;
      form.querySelector('[name="section"]').value = editSubjectBtn.dataset.sectionId;
      form.querySelector('[name="instructor"]').value = editSubjectBtn.dataset.instructorId || '';
      openModal('editSubjectModal');
      return;
    }

    // Edit Student Modal
    const editStudentBtn = e.target.closest('[data-edit-student]');
    if (editStudentBtn) {
      const form = document.getElementById('editStudentForm');
      if (!form) return;
      form.action = editStudentBtn.dataset.url;
      form.querySelector('[name="student_id"]').value = editStudentBtn.dataset.studentId;
      form.querySelector('[name="name"]').value = editStudentBtn.dataset.name;
      form.querySelector('[name="section"]').value = editStudentBtn.dataset.sectionId;
      openModal('editStudentModal');
      return;
    }

    // Edit Instructor Modal
    const editInstructorBtn = e.target.closest('[data-edit-instructor]');
    if (editInstructorBtn) {
      const form = document.getElementById('editInstructorForm');
      if (!form) return;
      form.action = editInstructorBtn.dataset.url;
      form.querySelector('[name="instructor_id"]').value = editInstructorBtn.dataset.instructorId;
      form.querySelector('[name="name"]').value = editInstructorBtn.dataset.name;
      const pwd = form.querySelector('[name="new_password"]');
      if (pwd) pwd.value = '';
      openModal('editInstructorModal');
    }
  });

  // Interactive Attendance Status Selects (Teacher Portal)
  document.querySelectorAll('.status-select').forEach((select) => {
    const syncRow = () => {
      select.classList.remove('is-PRESENT', 'is-LATE', 'is-ABSENT');
      select.classList.add(`is-${select.value}`);

      const row = select.closest('tr');
      const timeInput = row ? row.querySelector('.time-input') : null;
      if (!timeInput) return;

      if (select.value === 'ABSENT') {
        timeInput.value = '';
        timeInput.disabled = true;
      } else {
        timeInput.disabled = false;
        if (!timeInput.value) {
          timeInput.value = select.value === 'LATE' ? '07:45' : '07:30';
        }
      }
    };

    syncRow();
    select.addEventListener('change', syncRow);
  });
});
