// Escape text before inserting it into HTML built in JavaScript (innerHTML / template literals).
window.escapeHtml = function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"'`]/g, (ch) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;', '`': '&#96;',
  }[ch]));
};
