import './assets/main.css'
import './components/batch/batchTabs.css'

import { createApp } from 'vue'
import App from './App.vue'
import { router } from './router'
import { APP_VERSION } from './version'
import { initUiMotion } from './services/uiMotion'
import { vFlash } from './directives/flash'
import { vColumns } from './directives/columns'

document.title = `Simposter (${APP_VERSION})`

// v2.2.0: with the optional login on, a call made after the session ended gets 401.
// Send the page to the login page once, and come back here afterwards.
const _fetch = window.fetch.bind(window)
let _toLogin = false
window.fetch = async (...args: Parameters<typeof fetch>) => {
  const res = await _fetch(...args)
  if (res.status === 401 && res.headers.get('X-Simposter-Auth') === 'required' && !_toLogin) {
    _toLogin = true
    const here = window.location.pathname + window.location.search
    window.location.assign('/login?next=' + encodeURIComponent(here))
  }
  return res
}

initUiMotion()
createApp(App).use(router).directive('flash', vFlash).directive('columns', vColumns).mount('#app')
