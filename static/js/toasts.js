// Django messages as snackbars (partials/toasts.html): close with ×, or by themselves when the time bar runs out
// (it pauses while the pointer is on the snackbar, CSS .snackbar:hover).
document.addEventListener('DOMContentLoaded', () => {
  document.querySelectorAll('[data-toast]').forEach((toast) => {
    const close = () => toast.remove();
    toast.querySelector('.toast-dismiss')?.addEventListener('click', close);
    toast.querySelector('.snackbar-bar')?.addEventListener('animationend', close);
  });
});
