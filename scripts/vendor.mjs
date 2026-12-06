// Copy the browser libraries the Django pages use from node_modules into static/vendor/ (committed: the server
// runs only `git pull` + `collectstatic`, no npm). Versions are pinned in package.json. Run after changing one:
//   npm install && npm run vendor
import { cpSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';

const out = 'static/vendor';
rmSync(out, { recursive: true, force: true });
const copy = (from, to) => { mkdirSync(`${out}/${to}`.replace(/\/[^/]+$/, ''), { recursive: true }); cpSync(`node_modules/${from}`, `${out}/${to}`, { recursive: true }); };

copy('htmx.org/dist/htmx.min.js', 'htmx/htmx.min.js');
copy('alpinejs/dist/cdn.min.js', 'alpine/alpine.min.js');
copy('chart.js/dist/chart.umd.min.js', 'chartjs/chart.umd.min.js');
copy('powerbi-client/dist/powerbi.min.js', 'powerbi/powerbi.min.js');
copy('@fortawesome/fontawesome-free/css/all.min.css', 'fontawesome/css/all.min.css');
// Only the woff2 / woff webfonts: every current browser picks woff2 (the css lists eot/ttf/svg too, never fetched).
for (const f of ['fa-solid-900', 'fa-regular-400', 'fa-brands-400']) {
  for (const ext of ['woff2', 'woff']) copy(`@fortawesome/fontawesome-free/webfonts/${f}.${ext}`, `fontawesome/webfonts/${f}.${ext}`);
}
// ...and the stylesheet must name only those: Django's collectstatic (ManifestStaticFilesStorage) checks every url()
// in a CSS file and stops on a missing one, which leaves no manifest and breaks every page.
const faCss = `${out}/fontawesome/css/all.min.css`;
const faText = readFileSync(faCss, 'utf8').replace(
  /src:url\(\.\.\/webfonts\/(fa-[a-z]+-\d+)\.eot\);src:[^}]*/g,
  (_m, font) => `src:url(../webfonts/${font}.woff2) format("woff2"),url(../webfonts/${font}.woff) format("woff")`);
if (/\.(eot|ttf|svg)\b/.test(faText)) throw new Error('Font Awesome CSS still names fonts that are not copied (eot/ttf/svg)');
writeFileSync(faCss, faText);

// Source-map comments name .map files that are not copied; collectstatic checks those too. Drop them.
for (const f of ['htmx/htmx.min.js', 'alpine/alpine.min.js', 'chartjs/chart.umd.min.js', 'powerbi/powerbi.min.js',
                 'fontawesome/css/all.min.css']) {
  const path = `${out}/${f}`;
  writeFileSync(path, readFileSync(path, 'utf8').replace(/\/[/*][#@] sourceMappingURL=[^\s*]+(\s*\*\/)?/g, ''));
}

// Inter, latin, the five weights the design uses (was Google Fonts).
const weights = [400, 500, 600, 700, 800];
let css = '/* Inter (SIL Open Font License), self-hosted from @fontsource/inter. Latin subset. */\n';
for (const w of weights) {
  copy(`@fontsource/inter/files/inter-latin-${w}-normal.woff2`, `inter/inter-latin-${w}-normal.woff2`);
  css += `@font-face{font-family:'Inter';font-style:normal;font-display:swap;font-weight:${w};src:url('inter-latin-${w}-normal.woff2') format('woff2');` +
         `unicode-range:U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD}\n`;
}
writeFileSync(`${out}/inter/inter.css`, css);
console.log('static/vendor updated');
