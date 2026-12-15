<!-- web/src/App.vue -->

<script setup>
// manages component's reactivity, network requests & utility funcs w/ Vue3's Composition API

import { ref, reactive, computed, watch, onMounted } from 'vue'

// create state obj to contain query filters / parameters
const queryState = reactive({
    searchMode: 'quick', // 'quick', 'advanced', 'station_date_range'
    recordName: '', // single record name lookup
    stationCode: '', // selected or typed
    fromDate: '',
    toDate: '',
    pier: '',
    period: '',
    gain: '',
    orientation: '',
    buffer: 0
})

const results = ref([])
const loading = ref(false)
const errorMessage = ref('')
const showJsonViewer = ref(false) 
const queryDuration = ref(null)
const selectedRecord = ref(null)

const availableStations = ref([
  'BAR', 'BBC', 'CLC', 'FTC', 'HAI', 'LJC', 'MWC', 'PAS', 'RVR', 'SBC', 'TIN', 'WDY' 
])

const availablePiers = ref([
  'I', 'IA', 'IC', 'II', 'IIA', 'III', 'IIIA', 'IV', 
  'V', 'VA', 'VI', 'VIA', 'VIB', 'RAD', 'EXP', 'SM',
  '10', '14', '16', '18', '18A', '20', '20A', '26',
  '31', '33', '34A', '34B', '34C', '35A', '35B', '38A',
  '38B', '60'
])

const availableOrientations = ref([
  'N', 'S', 'E', 'W', 'Z', 'NE', 'NZ', 'X', 'T', 'EW'
])

const availablePeriods = ref([
  'S', 'L', 'X', 'V', 'STR'
])

const availableGains = ref([
  'L', 'H', 'X'
])

const handleMissingMount = (event) => {
  event.target.style.display = 'none'
}

const stationInput = ref('')
const showStationDropDown = ref(false)

const filteredStations = computed(() => {
  if (!stationInput.value) return availableStations.value
  return availableStations.value.filter(code =>
    code.toLowerCase().includes(stationInput.value.toLowerCase())
  )
})

const selectStation = (code) => {
  queryState.stationCode = code
  stationInput.value = code
  showStationDropDown.value = false

  fetchStationDateRange(code)
}

const selectOption = (field, value) => {
  queryState[field] = value
}

const clearFields = () => {
  queryState.recordName = ''
  queryState.stationCode = ''
  queryState.fromDate = ''
  queryState.toDate = ''
  queryState.pier = ''
  queryState.period = ''
  queryState.gain = ''
  queryState.orientation = ''
  stationInput.value = ''
}

const getRecordData = (item) => {
  return item.record || item.result?.record || {}
}

// needed b/c issue with dropdowns getting messed up when option selected
const handleBlur = () => {
  setTimeout(() => {
    showStationDropDown.value = false
  }, 200)
}

// link to cloudflare worker
const CLOUDWATCH_WORKER_URL = 'https://skate3-2.wsb-wesleybrown.workers.dev'

const sendQuery = async () => {
  loading.value = true
  errorMessage.value = ''
  queryDuration.value = null
  const startTime = performance.now()

  try {
    const payload = {
      ...queryState,
      recordName: queryState.recordName.trim(),
      buffer: Number(queryState.buffer) || 0
    }

    const response = await fetch(CLOUDWATCH_WORKER_URL, {
      method : 'POST',
      headers : {
        'Content-Type' : 'application/json'
      },
      body : JSON.stringify(payload)
    })
    
    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}))
      throw new Error(errorData.error || `Server returned status ${response.status}`)
    }

    const data = await response.json()

    if (data.results?.errors?.length > 0) {
      throw new Error(data.results.errors.map(e => e.message).join('; '))
    }

    if (data.success && data.results && data.results.data) {
      const fields = data.results.data.fields
      const values = data.results.data.values

      // Map Neo4j output payload
      results.value = values.map(row => {
        let obj = {}
        fields.forEach((field, index) => {
          obj[field] = row[index]
        })
        return obj
      })
    } else {
      results.value = []
    }
  } catch (err) {
    errorMessage.value = `Query failed: ${err.message}`
  } finally {
    loading.value = false
    const endTime = performance.now()
    queryDuration.value = Math.round(endTime - startTime)
  }
}

const formatDateForInput = (dateString) => {
  if (!dateString) return ''
  return dateString.split('T')[0]
}

const fetchStationDateRange = async (stationCode) => {
  if (!stationCode || !stationCode.trim()) {
    queryState.fromDate = ''
    queryState.toDate = ''
    return
  }

  try {
    const response = await fetch(CLOUDWATCH_WORKER_URL, {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({
        searchMode: 'station_date_range',
        stationCode: stationCode
      })
    })
    if (!response.ok) return

    const data = await response.json()

    if (data.success && data.results?.data?.values?.length > 0) {
      const row = data.results.data.values[0]
      const fields = data.results.data.fields

      const record = {}
      fields.forEach((field,index) => {
        record[field] = row[index]
      })

      queryState.fromDate = formatDateForInput(record.EarliestDate)
      queryState.toDate = formatDateForInput(record.LatestDate)
    }
  } catch (err) {
    console.error('Failed to fetch station date range:', err)
  }
}

// retrieve thumbnail from gdrive storage
const getThumbnailUrl = (item) => {
  const record = getRecordData(item)
  const boxNum = item.boxNum || item.result?.boxNum || record.boxNum || 'unknown'
  const recordName = record.recordName

  if (!recordName) return ''

  const serverUrl = import.meta.env.VITE_SMB_SERVER || 'http://127.0.0.1:5000'
  
  return `${serverUrl}/thumbnails/Box%20${boxNum}%20thumbnails/${recordName}_1280x720_q90.jpg`
}

// copy-to-clipboard & export operations
const copyToClipboard = async (text, successMessage) => {
  try {
    await navigator.clipboard.writeText(text)
    alert(successMessage)
  } catch (err) {
    alert('Failed to copy to clipboard:' + err)
  }
}

const copyJsonResults = () => {
  copyToClipboard(JSON.stringify(results.value, null, 2), 'JSON copied to clipboard!')
}

const copyRsyncScript = () => {
  const scriptLines = results.value.map(
    item => `rsync -avz $<server-address/folder/file>`
  )
  copyToClipboard(scriptLines.join('\n'), 'Rsync download script copied!')
}

// local file creation using Blob & URL.createObjectURL
const downloadLocalFile = (content, filename, contentType) => {
  const blob = new Blob([content], {type : contentType})
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(url)
}

const downloadJsonAsFile = () => {
  downloadLocalFile(
    JSON.stringify(results.value, null, 2),
    'auradb-query-results.json',
    'application/json'
  )
}

const formatDateTime = (isoString) => {
  if (!isoString) return ''
  const str = String(isoString)
  const hasTime = str.includes('T') || /\d{2}:\d{2}/.test(str)
  const date = new Date(str)
  const options = {
    year: 'numeric',
    month: 'long',
    day: 'numeric',
    timeZone: 'UTC',
    ...(hasTime && {
      hour: 'numeric',
      minute: '2-digit',
      hour12: true
    })
  }
  return new Intl.DateTimeFormat('en-US', options).format(date)
}

const inventoryData = ref([])
const inventoryLoading = ref(false)
const inventoryFilterStation = ref('')

const filteredInventory = computed(() => {
  if (!inventoryFilterStation.value) return inventoryData.value
  return inventoryData.value.filter(
    row => row.stationCode === inventoryFilterStation.value
  )
})

const loadInventoryData = async () => {
  if (inventoryData.value.length > 0) return

  const cached = sessionStorage.getItem('auradb_inventory')
  if (cached) {
    inventoryData.value = JSON.parse(cached)
    return
  }

  inventoryLoading.value = true
  errorMessage.value = ''

  try {
    const response = await fetch(CLOUDWATCH_WORKER_URL, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ searchMode: 'station_inventory' })
    })

    if (!response.ok) throw new Error(`Server returned status ${response.status}`)
    const data = await response.json()

    if (data.results?.errors?.length > 0) {
      throw new Error(data.results.errors.map(e => e.message).join('; '))
    }

    if (data.success && data.results?.data) {
      const fields = data.results.data.fields
      const values = data.results.data.values

      inventoryData.value = values.map(row => {
        const obj = {}
        fields.forEach((field, idx) => { obj[field] = row[idx] })
        return obj.result ? obj.result : obj
      })

      sessionStorage.setItem('auradb_inventory', JSON.stringify(inventoryData.value))
    }
  } catch (err) {
    errorMessage.value = `Failed to load inventory: ${err.message}`
  } finally {
    inventoryLoading.value = false
  }
}

const openInventoryTab = () => {
  queryState.searchMode = 'inventory'
  loadInventoryData()
}

onMounted(() => {
  loadInventoryData()
})

// Helper: filters inventoryData by stationCode and any other active filters (excluding the field being populated)
const getValidOptions = (targetField, fallbackList) => {
  const station = queryState.stationCode.trim().toUpperCase()

  // If no station is selected (or inventory hasn't loaded yet), show all options
  if (!station || inventoryData.value.length === 0) {
    return fallbackList.value
  }

  const matchingRows = inventoryData.value.filter(row => {
    if (row.stationCode !== station) return false
    if (targetField !== 'pier' && queryState.pier && row.pier !== queryState.pier) return false
    if (targetField !== 'period' && queryState.period && row.period !== queryState.period) return false
    if (targetField !== 'gain' && queryState.gain && row.gain !== queryState.gain) return false
    if (targetField !== 'orientation' && queryState.orientation && row.orientation !== queryState.orientation) return false
    return true
  })

  // Extract unique non-'N/A' values preserving display order
  const uniqueSet = new Set(
    matchingRows
      .map(r => r[targetField])
      .filter(val => val && val !== 'N/A')
  )

  // Keep preferred ordering, then any unexpected codes from the DB
  const ordered = fallbackList.value.filter(item => uniqueSet.has(item))
  const extras = [...uniqueSet].filter(item => !fallbackList.value.includes(item))
  return [...ordered, ...extras]
}

const validPiers = computed(() => getValidOptions('pier', availablePiers))
const validPeriods = computed(() => getValidOptions('period', availablePeriods))
const validGains = computed(() => getValidOptions('gain', availableGains))
const validOrientations = computed(() => getValidOptions('orientation', availableOrientations))

// Automatically clear any selected filter that is no longer valid for the newly chosen station/filters
watch(
  [() => queryState.stationCode, validPiers, validPeriods, validGains, validOrientations],
  () => {
    if (queryState.pier && !validPiers.value.includes(queryState.pier)) {
      queryState.pier = ''
    }
    if (queryState.period && !validPeriods.value.includes(queryState.period)) {
      queryState.period = ''
    }
    if (queryState.gain && !validGains.value.includes(queryState.gain)) {
      queryState.gain = ''
    }
    if (queryState.orientation && !validOrientations.value.includes(queryState.orientation)) {
      queryState.orientation = ''
    }
  }
)

// Clicking a row in the Data Overview populates Advanced Search and switches tabs
const applyInventoryCombination = (row) => {
  queryState.stationCode = row.stationCode
  stationInput.value = row.stationCode
  queryState.pier = row.pier === 'N/A' ? '' : row.pier
  queryState.period = row.period === 'N/A' ? '' : row.period
  queryState.gain = row.gain === 'N/A' ? '' : row.gain
  queryState.orientation = row.orientation === 'N/A' ? '' : row.orientation
  queryState.fromDate = row.earliestDate || ''
  queryState.toDate = row.latestDate || ''
  queryState.searchMode = 'advanced'
}

</script>

<template>
  <div class="query-widget">
    <div class="header-section">
      <h3>AuraDB Interactive Control Panel</h3>
      <span class="badge" v-if="results.length > 0">{{ results.length }} items found</span>
    </div>

    <!---Mode Switch Tabs-->
    <div class="mode-switcher">
      <button
        :class="['tab-btn', { active: queryState.searchMode === 'quick' }]"
        @click="queryState.searchMode = 'quick'"
      >
        Quick Search (by Record Name)
      </button>
      <button
        :class="['tab-btn', { active: queryState.searchMode === 'advanced' }]"
        @click="queryState.searchMode = 'advanced'"
      >
        Advanced Parameters
      </button>
      <button
        :class="['tab-btn', { active: queryState.searchMode === 'inventory' }]"
        @click="openInventoryTab"
      >
        Data Coverage
      </button>
    </div>

    <!---Input controls: Quick Search Mode-->
    <div v-if="queryState.searchMode === 'quick'" class="quick-controls">
      <div class="quick-input-row">
        <div class="form-group record-group">
          <label>Record Name (Stem)</label>
          <input
            v-model="queryState.recordName" 
            type="text" 
            placeholder="Enter record name..." 
            @keyup.enter="sendQuery"
          />
        </div>
        <div class="form-group buffer-group">
          <label>Buffer (Months)</label>
          <input
            v-model.number="queryState.buffer"
            type="number"
            placeholder="i.e., 3"
            min="0"
          />
        </div>
      </div>
      <div class="quick-submit-wrapper">
        <button class="btn primary full-width" @click="sendQuery" :disabled="loading">
          {{ loading ? 'Executing...' : 'Submit Query' }}
        </button>
      </div>
    </div>

    <!-- Input Controls: Data Coverage Overview -->
    <div v-else-if="queryState.searchMode === 'inventory'" class="advanced-controls">
      <div class="form-row">
        <div class="form-group">
          <label>Filter Coverage by Station</label>
          <select v-model="inventoryFilterStation" class="styled-select">
            <option value="">All Stations ({{ inventoryData.length }} valid combinations)</option>
            <option v-for="st in availableStations" :key="st" :value="st">{{ st }}</option>
          </select>
        </div>
      </div>

      <div v-if="inventoryLoading" class="empty-state">
        <p>Scanning database for valid station &amp; instrument combinations...</p>
      </div>

      <div v-else-if="filteredInventory.length > 0" class="inventory-table-wrapper">
        <table class="inventory-table">
          <thead>
            <tr>
              <th>Station</th>
              <th>Pier</th>
              <th>Band</th>
              <th>Gain</th>
              <th>Orientation</th>
              <th>Date Range</th>
              <th>Records</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(row, idx) in filteredInventory" :key="idx">
              <td><strong>{{ row.stationCode }}</strong></td>
              <td>{{ row.pier }}</td>
              <td>{{ row.period }}</td>
              <td>{{ row.gain }}</td>
              <td>{{ row.orientation }}</td>
              <td>{{ row.earliestDate }} &rarr; {{ row.latestDate }}</td>
              <td>{{ (row.recordCount ?? 0).toLocaleString() }}</td>
              <td>
                <button class="btn secondary btn-sm" @click="applyInventoryCombination(row)">
                  Load Query
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!---Input Controls: Advanced Query Mode-->
    <div v-else class="advanced-controls">
      <div class="form-row">
        <!---Searchable Stations-->
        <div class="form-group dropdown-container">
          <label>Station Code</label>
          <input
            type="text"
            v-model="stationInput"
            @focus="showStationDropDown = true"
            @blur="handleBlur"
            @input="showStationDropDown = true; queryState.stationCode = stationInput"
            @change="fetchStationDateRange(stationInput)"
            placeholder="Type or select station..."
          />
          <div v-if="showStationDropDown && filteredStations.length > 0" class="dropdown-list">
            <div
              v-for="station in filteredStations"
              :key="station"
              class="dropdown-item"
              @mousedown.prevent="selectStation(station)"
            >
              {{ station }}
            </div>
          </div>
        </div>

        <!-- Pier Dropdown-->
        <div class="form-group">
          <label>Pier</label>
          <select v-model="queryState.pier" class="styled-select">
            <option value="">All Piers</option>
            <option v-for="pier in validPiers" :key="pier" :value="pier">{{ pier }}</option>
          </select>
        </div>
        <div>
        </div>
      </div>

      <div class="form-row">
        <!-- Period -->
        <div class="form-group">
          <label>Band Code</label>
          <select v-model="queryState.period" class="styled-select">
            <option value="">All Bands</option>
            <option v-for="period in validPeriods" :key="period" :value="period">{{ period }}</option>
          </select>
        </div>

        <!-- Gain -->
        <div class="form-group">
          <label>Gain</label>
          <select v-model="queryState.gain" class="styled-select">
            <option value="">All Gains</option>
            <option v-for="gain in validGains" :key="gain" :value="gain">{{ gain }}</option>
          </select>
        </div>

        <!-- Orientation -->
        <div class="form-group">
          <label>Orientation</label>
          <select v-model="queryState.orientation" class="styled-select">
            <option value="">All Orientations</option>
            <option v-for="orientation in validOrientations" :key="orientation" :value="orientation">{{ orientation }}</option>
          </select>       
        </div>
      </div>

      <div class="form-row">
        <!--From Date-->
        <div class="form-group">
          <label>From Date</label>
          <input type="date" v-model="queryState.fromDate"/>
        </div>

        <!--Through Date-->
        <div class="form-group">
          <label>Through Date</label>
          <input type="date" v-model="queryState.toDate" />
        </div>
      </div>

      <div class="advanced-wrapper">
        <button class="btn primary full-width" @click="sendQuery" :disabled="loading">
          {{ loading ? 'Executing Advanced Query...' : 'Execute Structured Query' }}
        </button>
        <button class="btn secondary full-width" @click="clearFields" style="margin-top: 0.5rem;">
          Clear Fields
        </button>
      </div>
    </div>

    <p v-if="errorMessage" class="error">{{ errorMessage }}</p>

    <!---Action Bar-->
    <div v-if="results.length > 0" class="export-actions">
      <span class="action-label">Export:</span>
      <button class="btn secondary" @click="showJsonViewer = !showJsonViewer">
        {{ showJsonViewer ? 'Hide JSON Output' : 'View JSON Output' }}
      </button>
      <button class="btn secondary" @click="copyJsonResults">Copy JSON</button>
      <button class="btn secondary" @click="downloadJsonAsFile">Download JSON File</button>
      <button class="btn secondary" @click="copyRsyncScript">Copy Rsync Script</button>
    </div>

    <!---Optional JSON Viewer Box-->
    <div v-if="results.length > 0 && showJsonViewer" class="json-viewer-container">
      <textarea 
        readonly 
        class="json-textarea" 
        :value="JSON.stringify(results, null, 2)"
      ></textarea>
    </div>
  
    <!---Results Grid with Thumbnails-->
    <div v-if="results.length > 0" class="results-grid">
      <div v-for="(item,index) in results" :key="index" class="result-card clickable" 
        @click="selectedRecord = item">
        <div class="img-container">
          <img :src="getThumbnailUrl(item)" 
            @error="handleMissingMount"
            alt="Thumbnail preview" 
            loading="lazy" 
          />
        </div>
        <div class="metadata">
          <p><strong>Record:</strong> {{ getRecordData(item).recordName }}</p>
          <p><strong>Station:</strong> {{ getRecordData(item).stationCode }}</p>
          <p><strong>Date:</strong> {{ getRecordData(item).dateTime }}</p>
          <p><strong>Box:</strong> {{ item.boxNum || item.result?.boxNum || 'N/A' }}</p>
        </div>
      </div>
    </div>

    <!--Detailed Modal Overlay-->
    <div v-if="selectedRecord" class="modal-backdrop" @click.self="selectedRecord = null">
      <div class="modal-content">
        <div class="modal-header">
          <h3>Record Detailed View</h3>
          <button class="close-btn" @click="selectedRecord = null">&times;</button>
        </div>

        <div class="modal-body">
          <div class="modal-img-preview">
            <img :src="getThumbnailUrl(selectedRecord)"
              @error="handleMissingMount" 
              alt="Full preview" 
            />
          </div>

          <div class="modal-data-list">
            <div class="data-item" v-for="(value,key) in getRecordData(selectedRecord)" :key="key">
              <span class="data-key">{{ key }}:</span>
              <span class="data-val">{{ key == 'dateTime' ? formatDateTime(value) : (value ?? 'N/A') }}</span>
            </div>
            <div class="data-item" v-if="selectedRecord.boxId">
              <span class="data-key">boxId:</span>
              <span class="data-val">{{ selectedRecord.boxId }}</span>
            </div>
            <div class="data-item" v-if="selectedRecord.boxNum">
              <span class="data-key">boxNum:</span>
              <span class="data-val">{{ selectedRecord.boxNum }}</span>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!---Empty State-->
    <div v-if="results.length === 0 && !loading && !errorMessage && queryState.searchMode !== 'inventory'" class="empty-state">
      <p>No query executed yet / No results found</p>
    </div>

    <!---Query Response Metric-->
    <div v-if="queryDuration !== null" class="query-metric-footer">
      <span class="metric-text">Response time: <strong>{{ queryDuration }} ms</strong></span>
    </div>
  </div>
</template>

<style>
/* Global dark mode background */
body {
  background-color: #121416;
  color: #f0f6fc;
  margin: 0;
  padding: 0;
  min-height: 100vh;
}
</style>

<style scoped>
.query-widget {
  font-family: system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Oxygen, Ubuntu, Cantarell, 'Open Sans', 'Helvetica Neue', sans-serif;
  max-width: 1000px;
  margin: 2rem auto;
  border: 1px solid rgba(255, 255, 255, 0.1);
  padding: 2rem;
  border-radius: 12px;
  background: linear-gradient(145deg, #1e2022, #151719);
  color: #f0f6fc;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.4);
}

.header-section {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 1.5rem;
}

.header-section h3 {
  margin: 0;
  font-size: 1.25rem;
  font-weight: 600;
  letter-spacing: -0.01em;
}

.badge {
  background: #238636;
  color: white;
  font-size: 0.75rem;
  padding: 0.2rem 0.6rem;
  border-radius: 99px;
  font-weight: 500;
}

.mode-switcher {
  display: flex;
  gap: 0.5rem;
  margin-bottom: 1.25rem;
  border-bottom: 1px solid #30363d;
  padding-bottom: 0.75rem;
}

.tab-btn {
  background: #161b22;
  border: 1px solid #30363d;
  color: #8b949e;
  padding: 0.5rem 1rem;
  border-radius: 6px;
  font-size: 0.85rem;
  cursor: pointer;
  transition: all 0.2s ease;
}

.tab-btn.active {
  background: #21262d;
  color: #f0f6fc;
  border-color: #58a6ff;
  font-weight: 500;
}

.quick-controls {
  display: flex;
  flex-direction: column;
  gap: 1rem;
  margin-bottom: 1.25rem;
  background: #161b22;
  padding: 1.25rem;
  border-radius: 8px;
  border: 1px solid #30363d;
}

.quick-input-row {
  display: flex;
  gap: 1rem;
  width: 100%;
  box-sizing: border-box;
}

.record-group {
  flex: 1;
}

.buffer-group {
  flex: 0 0 130px;
}

.buffer-group input {
  width: 100%;
  padding: 0.6rem 0.75rem;
  background-color: #0d1117;
  border: 1px solid #30363d;
  color: #f0f6fc;
  border-radius: 6px;
  font-size: 0.9rem;
  box-sizing: border-box;
}

.buffer-group input:focus {
  outline: none;
  border-color: #58a6ff;
  box-shadow: 0 0 0 3px rgba(88, 166, 255, 0.3);
}

.advanced-controls {
  display: flex;
  flex-direction: column;
  gap: 1rem;
  margin-bottom: 1.25rem;
  background: #161b22;
  padding: 1.25rem;
  border-radius: 8px;
  border: 1px solid #30363d;
}

.form-row {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 1rem;
}

.form-group {
  display: flex;
  flex-direction: column;
  gap: 0.4rem;
  position: relative;
}

.form-group label {
  font-size: 0.8rem;
  color: #8b949e;
  font-weight: 500;
}

.form-group input, .styled-select {
  padding: 0.6rem 0.75rem;
  background-color: #0d1117;
  border: 1px solid #30363d;
  color: #f0f6fc;
  border-radius: 6px;
  font-size: 0.9rem;
  transition: all 0.2s ease;
  box-sizing: border-box;
}

.form-group input:focus, .styled-select:focus {
  outline: none;
  border-color: #58a6ff;
  box-shadow: 0 0 0 3px rgba(88, 166, 255, 0.3);
}

.dropdown-container {
  position: relative;
}

.dropdown-list {
  position: absolute;
  top: 100%;
  left: 0;
  right: 0;
  max-height: 150px;
  overflow-y: auto;
  background: #0d1117;
  border: 1px solid #30363d;
  border-top: none;
  border-radius: 0 0 6px 6px;
  z-index: 10;
  box-shadow: 0 4px 12px rgba(0,0,0,0.5);
}

.dropdown-item {
  padding: 0.5rem 0.75rem;
  font-size: 0.9rem;
  color: #c9d1d9;
  cursor: pointer;
}

.dropdown-item:hover {
  background: #21262d;
  color: #58a6ff;
}

.full-width {
  width: 100%;
}

.btn {
  padding: 0.75rem 1.25rem;
  border-radius: 6px;
  font-size: 0.9rem;
  font-weight: 500;
  cursor: pointer;
  border: 1px solid transparent;
  transition: background 0.2s ease, transform 0.1s ease;
}

.btn:active {
  transform: scale(0.98);
}

.btn.primary {
  background-color: #238636;
  color: white;
  border-color: rgba(27, 31, 35, 0.15);
}

.btn.primary:hover:not(:disabled) {
  background-color: #2ea043;
}

.btn.primary:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.btn.secondary {
  background-color: #21262d;
  color: #c9d1d9;
  border-color: #30363d;
}

.btn.secondary:hover {
  background-color: #30363d;
  color: #f0f6fc;
}

.export-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.5rem;
  margin-bottom: 1.5rem;
  padding-bottom: 1rem;
  border-bottom: 1px solid #30363d;
}

.action-label {
  font-size: 0.85rem;
  color: #8b949e;
  margin-right: 0.25rem;
}

.json-viewer-container {
  margin-bottom: 1.5rem;
}

.json-textarea {
  width: 100%;
  height: 200px;
  background-color: #0d1117;
  color: #58a6ff;
  border: 1px solid #30363d;
  border-radius: 6px;
  padding: 0.75rem;
  font-family: monospace;
  font-size: 0.85rem;
  resize: vertical;
  box-sizing: border-box;
}

.results-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 1rem;
}

.result-card {
  background: #161b22;
  border: 1px solid #30363d;
  border-radius: 8px;
  overflow: hidden;
  transition: transform 0.2s ease, border-color 0.2s ease;
}

.result-card:hover {
  transform: translateY(-2px);
  border-color: #8b949e;
}

.img-container {
  width: 100%;
  height: 130px;
  background: #0d1117;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
}

.result-card img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.metadata {
  padding: 0.75rem;
}

.metadata p {
  font-size: 0.85rem;
  margin: 0.2rem 0;
  color: #c9d1d9;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.error {
  color: #f85149;
  background: rgba(248, 81, 73, 0.1);
  padding: 0.75rem;
  border-radius: 6px;
  border: 1px solid rgba(248, 81, 73, 0.4);
  font-size: 0.9rem;
  margin-bottom: 1rem;
}

.empty-state {
  text-align: center;
  padding: 3rem 1rem;
  color: #8b949e;
  font-size: 0.95rem;
}

.query-metric-footer {
  margin-top: 2rem;
  padding-top: 1rem;
  border-top: 1px solid #30363d;
  text-align: right;
  font-size: 0.8rem;
  color: #8b949e;
}

.query-metric-footer strong {
  color: #58a6ff;
}

.result-card.clickable {
  cursor: pointer;
}

.modal-backdrop {
  position: fixed;
  top: 0;
  left: 0;
  width: 100vw;
  height: 100vh;
  background: rgba(0, 0, 0, 0.6);
  backdrop-filter: blur(6px);
  -webkit-backdrop-filter: blur(6px);
  display: flex;
  justify-content: center;
  align-items: center;
  z-index: 1000;
  animation: fadeIn 0.2s ease;
}

.modal-content {
  background: #1e2022;
  border: 1px solid #30363d;
  border-radius: 12px;
  width: 90%;
  max-width: 650px;
  max-height: 85vh;
  overflow-y: auto;
  box-shadow: 0 16px 40px rgba(0, 0, 0, 0.6);
  padding: 1.5rem;
  color: #f0f6fc;
}

.modal-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  border-bottom: 1px solid #30363d;
  padding-bottom: 0.75rem;
  margin-bottom: 1rem;
}

.modal-header h3 {
  margin: 0;
  font-size: 1.1rem;
}

.close-btn {
  background: transparent;
  border: none;
  color: #8b949e;
  font-size: 1.5rem;
  cursor: pointer;
  padding: 0 0.5rem;
}

.close-btn:hover {
  color: #f0f6fc;
}

.modal-body {
  display: flex;
  flex-direction: column;
  gap: 1.25rem;
}

.modal-img-preview {
  width: 100%;
  height: 200px;
  background: #0d1117;
  border-radius: 8px;
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
}

.modal-img-preview img {
  width: 100%;
  height: 100%;
  object-fit: contain;
}

.modal-data-list {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
  background: #161b22;
  padding: 1rem;
  border-radius: 8px;
  border: 1px solid #30363d;
}

.data-item {
  display: flex;
  justify-content: space-between;
  padding: 0.3rem 0;
  border-bottom: 1px solid rgba(48, 54, 61, 0.4);
  font-size: 0.9rem;
}

.data-item:last-child {
  border-bottom: none;
}

.data-key {
  color: #8b949e;
  font-weight: 500;
  text-transform: capitalize;
}

.data-val {
  color: #58a6ff;
  font-family: monospace;
  word-break: break-all;
  text-align: right;
  max-width: 65%;
}
.inventory-table-wrapper {
  max-height: 420px;
  overflow-y: auto;
  border: 1px solid #30363d;
  border-radius: 6px;
}

.inventory-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.85rem;
  text-align: left;
}

.inventory-table th {
  position: sticky;
  top: 0;
  background: #21262d;
  color: #8b949e;
  padding: 0.6rem 0.75rem;
  border-bottom: 1px solid #30363d;
}

.inventory-table td {
  padding: 0.5rem 0.75rem;
  border-bottom: 1px solid rgba(48, 54, 61, 0.5);
  color: #c9d1d9;
}

.inventory-table tr:hover td {
  background: rgba(88, 166, 255, 0.06);
}

.btn-sm {
  padding: 0.3rem 0.6rem;
  font-size: 0.78rem;
}

@keyframes fadeIn {
  from { opacity: 0; }
  to { opacity: 1; }
}
</style>