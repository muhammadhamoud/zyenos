(function () {
  // Signed-in users: the theme saved on their profile wins (base.html sets __themeSaveUrl).
  // Signed-out pages (login etc.) fall back to the last theme used in this browser.
  const signedIn = !!window.__themeSaveUrl;
  const preferred = signedIn
    ? (window.__themePreference || 'system')
    : (localStorage.getItem('theme') || 'system');
  if (signedIn) localStorage.setItem('theme', preferred);
  const shouldDark = preferred === 'dark' || ((preferred === 'system' || preferred === 'auto') && window.matchMedia('(prefers-color-scheme: dark)').matches);
  document.documentElement.classList.toggle('dark', shouldDark);
})();
