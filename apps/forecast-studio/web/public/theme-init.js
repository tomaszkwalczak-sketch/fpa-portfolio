/* global window, document */
// Runs before the first paint (a plain script, because the site's Content-Security-Policy allows no inline script).
// It puts the visitor's saved colour mode on <html>; the stylesheet does the rest. Keep the key in step with src/theme.ts.
;(function () {
  var mode = 'dark' // a first visit is dark, whatever the device prefers
  try {
    var saved = window.localStorage.getItem('fs.theme')
    if (saved === 'light' || saved === 'dark' || saved === 'system') mode = saved
  } catch {
    /* storage blocked: dark */
  }
  document.documentElement.setAttribute('data-mode', mode)
})()
