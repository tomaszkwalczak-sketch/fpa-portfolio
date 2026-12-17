// Wakes the forecast API while the visitor reads this page: after a quiet period the API needs about half a minute to start, and this
// way it is often awake by the time the visitor opens Forecast Studio. One request to /health, which touches no data.
// The address is put in by the deploy workflow (.github/workflows/deploy-site.yml); in a local copy the placeholder stays and nothing runs.
(function () {
  var api = '__API_ORIGIN__'
  if (api.indexOf('__') === 0) return
  try {
    fetch(api + '/api/forecast/health', { mode: 'cors', cache: 'no-store', credentials: 'omit' }).catch(function () {})
  } catch (e) {
    /* nothing to do: this is only a courtesy request */
  }
})()
