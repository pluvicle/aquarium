import { createApp } from 'vue'
import App from './App.vue'
import SpeciesCatalog from '../catalog/SpeciesCatalog.vue'

const path = location.pathname
if (path === '/my-reservations/') {
  document.body.classList.add('deep-sea-nav')
}

const page = path === '/species-management/' ? SpeciesCatalog : App
createApp(page).mount('#app')
