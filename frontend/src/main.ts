import './assets/main.css'
import './components/batch/batchTabs.css'

import { createApp } from 'vue'
import App from './App.vue'
import { router } from './router'
import { APP_VERSION } from './version'
import { initUiMotion } from './services/uiMotion'
import { vFlash } from './directives/flash'

document.title = `Simposter (${APP_VERSION})`

initUiMotion()
createApp(App).use(router).directive('flash', vFlash).mount('#app')
