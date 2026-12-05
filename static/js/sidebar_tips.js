/* Collapsed desktop sidebar (html.sidebar-collapsed): show the name of the icon under the pointer or the
   keyboard focus in a label to its right. One fixed element on <body>, so the sidebar's scroll area
   cannot clip it. Links opt in with data-tip="Name" (partials/sidebar_menu.html, the settings link). */
(function () {
  const sidebar = document.getElementById('sidebar');
  if (!sidebar) return;
  const tip = document.createElement('div');
  tip.className = 'sidebar-tip';
  tip.setAttribute('role', 'tooltip');
  tip.id = 'sidebar-tip';
  document.body.appendChild(tip);

  const collapsed = () => document.documentElement.classList.contains('sidebar-collapsed') && window.innerWidth >= 1024;

  function show(el) {
    if (!collapsed()) return hide();
    const r = el.getBoundingClientRect();
    tip.textContent = el.dataset.tip;
    tip.style.left = Math.round(r.right + 12) + 'px';
    tip.style.top = Math.round(r.top + r.height / 2) + 'px';
    tip.classList.add('is-shown');
    el.setAttribute('aria-describedby', 'sidebar-tip');
  }
  function hide() {
    tip.classList.remove('is-shown');
  }

  sidebar.addEventListener('mouseover', (e) => { const el = e.target.closest('[data-tip]'); if (el) show(el); });
  sidebar.addEventListener('mouseout', (e) => {
    const el = e.target.closest('[data-tip]');
    if (el && !el.contains(e.relatedTarget)) hide();
  });
  sidebar.addEventListener('focusin', (e) => { const el = e.target.closest('[data-tip]'); if (el) show(el); });
  sidebar.addEventListener('focusout', hide);
  sidebar.addEventListener('scroll', hide, true);
  sidebar.addEventListener('click', hide);
  window.addEventListener('resize', hide);
})();
