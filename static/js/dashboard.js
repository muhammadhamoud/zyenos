window.Zyenos = window.Zyenos || {};

// Chart.js (200 KB) is loaded only when a page draws a chart, not on every page.
(function () {
  var src = document.currentScript && document.currentScript.dataset.chartjs;
  var loading = null;
  window.Zyenos.loadChartJs = function () {
    if (window.Chart) return Promise.resolve(window.Chart);
    if (!loading) {
      loading = new Promise(function (resolve, reject) {
        var s = document.createElement('script');
        s.src = src; s.async = true;
        s.onload = function () { resolve(window.Chart); };
        s.onerror = reject;
        document.head.appendChild(s);
      });
    }
    return loading;
  };
})();

window.Zyenos.renderChartFromScript = function (canvasId, scriptId) {
  const canvas = document.getElementById(canvasId);
  const script = document.getElementById(scriptId);
  if (!canvas || !script) return;
  let config;
  try {
    config = JSON.parse(script.textContent);
  } catch (error) {
    console.error('Invalid chart config', error);
    return;
  }
  return window.Zyenos.loadChartJs().then(function (Chart) { return new Chart(canvas.getContext('2d'), config); });
};
