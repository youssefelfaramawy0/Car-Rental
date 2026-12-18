document.addEventListener("DOMContentLoaded", function () {
  // Mobile navbar toggle
  const navToggle = document.getElementById("navToggle");
  const navMenu = document.getElementById("navMenu");
  if (navToggle && navMenu) {
    navToggle.addEventListener("click", function () {
      const isOpen = navMenu.classList.toggle("open");
      navToggle.setAttribute("aria-expanded", String(isOpen));
    });
  }

  // Account dropdown menu
  const accountBtn = document.getElementById("accountMenuBtn");
  const accountDropdown = document.getElementById("accountDropdown");
  if (accountBtn && accountDropdown) {
    accountBtn.addEventListener("click", function (e) {
      e.stopPropagation();
      const isOpen = accountDropdown.classList.toggle("open");
      accountBtn.setAttribute("aria-expanded", String(isOpen));
    });

    document.addEventListener("click", function (e) {
      if (!accountDropdown.contains(e.target) && !accountBtn.contains(e.target)) {
        accountDropdown.classList.remove("open");
        accountBtn.setAttribute("aria-expanded", "false");
      }
    });

    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape") {
        accountDropdown.classList.remove("open");
        accountBtn.setAttribute("aria-expanded", "false");
      }
    });
  }

  // Compact sidebar mobile toggle
  const toggleBtn = document.getElementById("sidebarToggleBtn");
  const sidebar = document.getElementById("roleSidebar");
  if (toggleBtn && sidebar) {
    toggleBtn.addEventListener("click", function () {
      const isOpen = sidebar.classList.toggle("open");
      toggleBtn.setAttribute("aria-expanded", String(isOpen));
    });
  }

  // Dismissible alert messages
  document.querySelectorAll(".alert-close").forEach(function (btn) {
    btn.addEventListener("click", function () {
      const alertEl = btn.closest(".alert");
      if (alertEl) {
        alertEl.remove();
      }
    });
  });

  // Confirmation modal for destructive/cancel POST actions
  const modal = document.getElementById("confirmModal");
  const modalMessage = document.getElementById("confirmModalMessage");
  const modalCancel = document.getElementById("confirmModalCancel");
  const modalConfirm = document.getElementById("confirmModalConfirm");
  let pendingForm = null;

  function closeConfirmModal() {
    if (modal) {
      modal.classList.remove("open");
    }
    pendingForm = null;
  }

  if (modal && modalCancel && modalConfirm) {
    modalCancel.addEventListener("click", closeConfirmModal);
    modal.addEventListener("click", function (e) {
      if (e.target === modal) {
        closeConfirmModal();
      }
    });
    modalConfirm.addEventListener("click", function () {
      if (pendingForm) {
        const formToSubmit = pendingForm;
        formToSubmit.dataset.confirmed = "true";
        closeConfirmModal();
        lockSubmitButtons(formToSubmit);
        formToSubmit.submit();
      }
    });
  }

  function lockSubmitButtons(form) {
    form.querySelectorAll('button[type="submit"]').forEach(function (btn) {
      btn.disabled = true;
      if (!btn.dataset.originalText) {
        btn.dataset.originalText = btn.textContent.trim();
      }
      btn.textContent = "Processing...";
    });
  }

  document.querySelectorAll("form").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      const confirmMsg = form.dataset.confirm;
      if (confirmMsg && form.dataset.confirmed !== "true") {
        event.preventDefault();
        if (modal && modalMessage) {
          pendingForm = form;
          modalMessage.textContent = confirmMsg;
          modal.classList.add("open");
        } else if (window.confirm(confirmMsg)) {
          form.dataset.confirmed = "true";
          lockSubmitButtons(form);
          form.submit();
        }
        return;
      }

      if (form.method && form.method.toUpperCase() === "POST") {
        if (form.dataset.submitting === "true") {
          event.preventDefault();
          return;
        }
        form.dataset.submitting = "true";
        lockSubmitButtons(form);
      }
    });
  });
});
