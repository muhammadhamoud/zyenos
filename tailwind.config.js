/** @type {import('tailwindcss').Config} */

module.exports = {
  darkMode: 'class',

  content: [
    './templates/**/*.html',
    './apps/**/*.py',
    './static/**/*.js',
  ],


  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'ui-sans-serif', 'system-ui', 'sans-serif'],
      },

      colors: {
        brand: {
          50: '#edeff1',
          100: '#d7dce0',
          200: '#b8c0c8',
          300: '#909da8',
          400: '#5f7282',
          500: '#213b52',
          600: '#1e354a',
          700: '#1a2e40',
          800: '#152634',
          900: '#101e29',
          950: '#0c151e',
        },
      },

      boxShadow: {
        soft: '0 10px 30px rgba(2, 6, 23, 0.08)',
        panel: '0 8px 30px rgba(15, 23, 42, 0.18)',
      },
    },
  },

  plugins: [],
};


// const colors = [
//   'orange',
//   'sky',
//   'emerald',
//   'violet',
//   'cyan',
//   'amber',
//   'blue',
//   'indigo',
//   'rose',
//   'teal',
//   'red',
//   'pink',
// ];

// const colorClasses = colors.flatMap((color) => [
//   `hover:border-${color}-300`,
//   `dark:hover:border-${color}-700`,

//   `hover:ring-${color}-200`,
//   `dark:hover:ring-${color}-800`,

//   `bg-${color}-500`,
//   `bg-${color}-100`,
//   `dark:bg-${color}-500/10`,

//   `text-${color}-600`,
//   `dark:text-${color}-400`,

//   `group-hover:text-${color}-700`,
//   `dark:group-hover:text-${color}-400`,

//   `group-hover:bg-${color}-50`,
//   `group-hover:text-${color}-600`,
//   `group-hover:border-${color}-300`,

//   `dark:group-hover:bg-${color}-500/10`,
//   `dark:group-hover:text-${color}-400`,
//   `dark:group-hover:border-${color}-700`,

//   `bg-${color}-500`,
//   `dark:bg-${color}-400`,

//   `hover:bg-${color}-600`,
//   `dark:hover:bg-${color}-300`,
// ]);

// module.exports = {
//   darkMode: 'class',

//   content: [
//     './templates/**/*.html',
//     './apps/**/*.py',
//     './static/**/*.js',
//   ],

//  safelist: `
//     hover:border-orange-300 dark:hover:border-orange-700
//     hover:ring-orange-200 dark:hover:ring-orange-800
//     bg-orange-500 bg-orange-100 dark:bg-orange-500/10
//     text-orange-600 dark:text-orange-400
//     group-hover:text-orange-700 dark:group-hover:text-orange-400
//     group-hover:bg-orange-50 group-hover:text-orange-600 group-hover:border-orange-300
//     dark:group-hover:bg-orange-500/10 dark:group-hover:text-orange-400 dark:group-hover:border-orange-700
//     dark:bg-orange-400 hover:bg-orange-600 dark:hover:bg-orange-300

//     hover:border-sky-300 dark:hover:border-sky-700
//     hover:ring-sky-200 dark:hover:ring-sky-800
//     bg-sky-500 bg-sky-100 dark:bg-sky-500/10
//     text-sky-600 dark:text-sky-400
//     group-hover:text-sky-700 dark:group-hover:text-sky-400
//     group-hover:bg-sky-50 group-hover:text-sky-600 group-hover:border-sky-300
//     dark:group-hover:bg-sky-500/10 dark:group-hover:text-sky-400 dark:group-hover:border-sky-700
//     dark:bg-sky-400 hover:bg-sky-600 dark:hover:bg-sky-300

//     hover:border-emerald-300 dark:hover:border-emerald-700
//     hover:ring-emerald-200 dark:hover:ring-emerald-800
//     bg-emerald-500 bg-emerald-100 dark:bg-emerald-500/10
//     text-emerald-600 dark:text-emerald-400
//     group-hover:text-emerald-700 dark:group-hover:text-emerald-400
//     group-hover:bg-emerald-50 group-hover:text-emerald-600 group-hover:border-emerald-300
//     dark:group-hover:bg-emerald-500/10 dark:group-hover:text-emerald-400 dark:group-hover:border-emerald-700
//     dark:bg-emerald-400 hover:bg-emerald-600 dark:hover:bg-emerald-300

//     hover:border-violet-300 dark:hover:border-violet-700
//     hover:ring-violet-200 dark:hover:ring-violet-800
//     bg-violet-500 bg-violet-100 dark:bg-violet-500/10
//     text-violet-600 dark:text-violet-400
//     group-hover:text-violet-700 dark:group-hover:text-violet-400
//     group-hover:bg-violet-50 group-hover:text-violet-600 group-hover:border-violet-300
//     dark:group-hover:bg-violet-500/10 dark:group-hover:text-violet-400 dark:group-hover:border-violet-700
//     dark:bg-violet-400 hover:bg-violet-600 dark:hover:bg-violet-300

//     hover:border-cyan-300 dark:hover:border-cyan-700
//     hover:ring-cyan-200 dark:hover:ring-cyan-800
//     bg-cyan-500 bg-cyan-100 dark:bg-cyan-500/10
//     text-cyan-600 dark:text-cyan-400
//     group-hover:text-cyan-700 dark:group-hover:text-cyan-400
//     group-hover:bg-cyan-50 group-hover:text-cyan-600 group-hover:border-cyan-300
//     dark:group-hover:bg-cyan-500/10 dark:group-hover:text-cyan-400 dark:group-hover:border-cyan-700
//     dark:bg-cyan-400 hover:bg-cyan-600 dark:hover:bg-cyan-300

//     hover:border-amber-300 dark:hover:border-amber-700
//     hover:ring-amber-200 dark:hover:ring-amber-800
//     bg-amber-500 bg-amber-100 dark:bg-amber-500/10
//     text-amber-600 dark:text-amber-400
//     group-hover:text-amber-700 dark:group-hover:text-amber-400
//     group-hover:bg-amber-50 group-hover:text-amber-600 group-hover:border-amber-300
//     dark:group-hover:bg-amber-500/10 dark:group-hover:text-amber-400 dark:group-hover:border-amber-700
//     dark:bg-amber-400 hover:bg-amber-600 dark:hover:bg-amber-300

//     hover:border-blue-300 dark:hover:border-blue-700
//     hover:ring-blue-200 dark:hover:ring-blue-800
//     bg-blue-500 bg-blue-100 dark:bg-blue-500/10
//     text-blue-600 dark:text-blue-400
//     group-hover:text-blue-700 dark:group-hover:text-blue-400
//     group-hover:bg-blue-50 group-hover:text-blue-600 group-hover:border-blue-300
//     dark:group-hover:bg-blue-500/10 dark:group-hover:text-blue-400 dark:group-hover:border-blue-700
//     dark:bg-blue-400 hover:bg-blue-600 dark:hover:bg-blue-300

//     hover:border-indigo-300 dark:hover:border-indigo-700
//     hover:ring-indigo-200 dark:hover:ring-indigo-800
//     bg-indigo-500 bg-indigo-100 dark:bg-indigo-500/10
//     text-indigo-600 dark:text-indigo-400
//     group-hover:text-indigo-700 dark:group-hover:text-indigo-400
//     group-hover:bg-indigo-50 group-hover:text-indigo-600 group-hover:border-indigo-300
//     dark:group-hover:bg-indigo-500/10 dark:group-hover:text-indigo-400 dark:group-hover:border-indigo-700
//     dark:bg-indigo-400 hover:bg-indigo-600 dark:hover:bg-indigo-300

//     hover:border-rose-300 dark:hover:border-rose-700
//     hover:ring-rose-200 dark:hover:ring-rose-800
//     bg-rose-500 bg-rose-100 dark:bg-rose-500/10
//     text-rose-600 dark:text-rose-400
//     group-hover:text-rose-700 dark:group-hover:text-rose-400
//     group-hover:bg-rose-50 group-hover:text-rose-600 group-hover:border-rose-300
//     dark:group-hover:bg-rose-500/10 dark:group-hover:text-rose-400 dark:group-hover:border-rose-700
//     dark:bg-rose-400 hover:bg-rose-600 dark:hover:bg-rose-300

//     hover:border-teal-300 dark:hover:border-teal-700
//     hover:ring-teal-200 dark:hover:ring-teal-800
//     bg-teal-500 bg-teal-100 dark:bg-teal-500/10
//     text-teal-600 dark:text-teal-400
//     group-hover:text-teal-700 dark:group-hover:text-teal-400
//     group-hover:bg-teal-50 group-hover:text-teal-600 group-hover:border-teal-300
//     dark:group-hover:bg-teal-500/10 dark:group-hover:text-teal-400 dark:group-hover:border-teal-700
//     dark:bg-teal-400 hover:bg-teal-600 dark:hover:bg-teal-300

//     hover:border-red-300 dark:hover:border-red-700
//     hover:ring-red-200 dark:hover:ring-red-800
//     bg-red-500 bg-red-100 dark:bg-red-500/10
//     text-red-600 dark:text-red-400
//     group-hover:text-red-700 dark:group-hover:text-red-400
//     group-hover:bg-red-50 group-hover:text-red-600 group-hover:border-red-300
//     dark:group-hover:bg-red-500/10 dark:group-hover:text-red-400 dark:group-hover:border-red-700
//     dark:bg-red-400 hover:bg-red-600 dark:hover:bg-red-300

//     hover:border-pink-300 dark:hover:border-pink-700
//     hover:ring-pink-200 dark:hover:ring-pink-800
//     bg-pink-500 bg-pink-100 dark:bg-pink-500/10
//     text-pink-600 dark:text-pink-400
//     group-hover:text-pink-700 dark:group-hover:text-pink-400
//     group-hover:bg-pink-50 group-hover:text-pink-600 group-hover:border-pink-300
//     dark:group-hover:bg-pink-500/10 dark:group-hover:text-pink-400 dark:group-hover:border-pink-700
//     dark:bg-pink-400 hover:bg-pink-600 dark:hover:bg-pink-300
//   `.trim().split(/\s+/),


//   theme: {
//     extend: {
//       fontFamily: {
//         sans: ['Inter', 'ui-sans-serif', 'system-ui', 'sans-serif'],
//       },

//       colors: {
//         brand: {
//           50: '#edeff1',
//           100: '#d7dce0',
//           200: '#b8c0c8',
//           300: '#909da8',
//           400: '#5f7282',
//           500: '#213b52',
//           600: '#1e354a',
//           700: '#1a2e40',
//           800: '#152634',
//           900: '#101e29',
//           950: '#0c151e',
//         },
//       },

//       boxShadow: {
//         soft: '0 10px 30px rgba(2, 6, 23, 0.08)',
//         panel: '0 8px 30px rgba(15, 23, 42, 0.18)',
//       },
//     },
//   },

//   plugins: [],
// };