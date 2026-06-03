<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import 'ol/ol.css'
import Map from 'ol/Map'
import View from 'ol/View'
import TileLayer from 'ol/layer/Tile'
import VectorLayer from 'ol/layer/Vector'
import OSM from 'ol/source/OSM'
import VectorSource from 'ol/source/Vector'
import ClusterSource from 'ol/source/Cluster'
import { fromLonLat, toLonLat } from 'ol/proj'
import Feature from 'ol/Feature'
import Point from 'ol/geom/Point'
import LineString from 'ol/geom/LineString'
import { boundingExtent, containsCoordinate } from 'ol/extent'
import { Circle as CircleStyle, Fill, Icon, Stroke, Style, Text } from 'ol/style'
import ScaleLine from 'ol/control/ScaleLine'
import { unByKey } from 'ol/Observable'

const APP_VERSION = '0.3.27'
const API_BASE = '/api'
const MEDIA_BASE = ''
const SINGLE_ASSET_FOCUS_ZOOM = 17
const REMARK_DIALOG_STORAGE_KEY = 'photo-map-remark-dialog-position'
const ASSET_OPERATION_RECORDS_STORAGE_KEY = 'photo-map-asset-operation-records'
const ASSET_OPERATION_RECORD_LIMIT = 200
const PRINT_MAP_SCALE_STORAGE_KEY = 'photoMap.printMapScale'
const PRINT_MAP_SCALE_DEFAULT = 4
const REMARK_DIALOG_MARGIN = 8
const REMARK_DIALOG_MIN_TOP = 88
const REMARK_DIALOG_DEFAULT_WIDTH = 480

function apiUrl(path = '') {
  const normalizedPath = String(path || '')
  if (!normalizedPath || normalizedPath === '/') {
    return API_BASE
  }
  if (normalizedPath.startsWith('/api/')) {
    return normalizedPath
  }
  if (normalizedPath === '/api') {
    return API_BASE
  }
  return `${API_BASE}${normalizedPath.startsWith('/') ? normalizedPath : `/${normalizedPath}`}`
}

const currentRoute = ref(window.location.hash || '#/')

const currentRoutePath = computed(() => {
  const path = currentRoute.value.replace(/^#/, '')
  return path || '/'
})

const isDiagnosticsPage = computed(() => currentRoutePath.value === '/diagnostics')

const mapTarget = ref(null)
const maplibreTarget = ref(null)
let mapInstance = null
let mapMarkerSource = null
let mapClusterSource = null
let mapMarkerLayer = null
let mapBaseLayer = null
let manualGpsSource = null
let manualGpsLayer = null
let projectNumberingRoadSource = null
let projectNumberingRoadLayer = null
let mapClickReady = false
let maplibreInstance = null
let maplibreLoaderPromise = null
let maplibreSyncFrame = null
let maplibreSyncEventKeys = []
let maplibreEventHandlers = []
let maplibreLoadSerial = 0
let maplibreLoadTimeout = null
let maplibreLoadTimeoutRequestId = null
let currentBasemapRequestId = 0
let activeBasemapRequestId = 0
let vectorMapDestroying = false
let maplibreSyncDebugCount = 0


const projects = ref([])
const currentProject = ref(null)
const selectedProjectIds = ref(new Set())
const projectSelectionInitialized = ref(false)
const currentProjectInitialized = ref(false)
const highlightedProjectFlashId = ref(null)

const projectForm = ref({
  name: '',
  code: '',
  description: '',
})
const projectCreateDialogOpen = ref(false)
const projectCreating = ref(false)
const projectCreateMessage = ref('')
const projectSortMode = ref('created_desc')
const editingProjectId = ref(null)
const editingProjectForm = ref({
  name: '',
  code: '',
  description: '',
})
const projectEditSaving = ref(false)
const projectDeleteRunning = ref(false)
const projectTrash = ref([])
const projectTrashOpen = ref(false)
const projectTrashLoading = ref(false)
const projectTrashActionRunning = ref(false)
const projectLogOpen = ref(false)
const projectOperationLogs = ref([])

const projectMessage = ref('')
const uploadMessage = ref('')

const assets = ref([])
const selectedPhotoProjectId = ref(null)
const mapAssets = ref([])
const mapAssetsMessage = ref('尚未加载地图点位。')
const mapAssetsLoading = ref(false)
const assetFilter = ref('all')
const assetSortMode = ref('shot_asc')
const expandedAssetIds = ref(new Set())
const previewAsset = ref(null)
const mapPointGroupAssets = ref([])
const selectedAssetId = ref(null)
const remarkDialogOpen = ref(false)
const remarkAsset = ref(null)
const remarkDraft = ref('')
const remarkSaving = ref(false)
const remarkMessage = ref('')
const remarkDialogPosition = ref(null)
const remarkDialogDragging = ref(false)
const assetRemarkDialogRef = ref(null)
let remarkDialogDragState = null
const assetDeleteDialogOpen = ref(false)
const assetDeleteTarget = ref(null)
const assetDeleteRunning = ref(false)
const assetDeleteMessage = ref('')
const assetTrash = ref([])
const assetTrashOpen = ref(false)
const assetTrashLoading = ref(false)
const assetTrashActionRunning = ref(false)
const assetTrashMessage = ref('')
const assetPurgeDialogOpen = ref(false)
const assetPurgeTarget = ref(null)
const assetPurgeRunning = ref(false)
const assetPurgeMessage = ref('')
const assetMoveDialogOpen = ref(false)
const assetMoveTarget = ref(null)
const assetMoveTargetProjectId = ref(null)
const assetMoveRunning = ref(false)
const assetMoveMessage = ref('')
const assetOperationRecords = ref([])
const assetOperationLogOpen = ref(false)
const assetOperationClearDialogOpen = ref(false)
let previewWheelLastAt = 0
let markerLabelDragState = null
let markerLabelSuppressNextClick = false
let markerLabelViewportDblClickHandler = null
let markerLabelViewportPressHandlers = []

const manualGpsAsset = ref(null)
const manualGpsDraft = ref(null)
const manualGpsSaving = ref(false)
const manualGpsMessage = ref('尚未进入补点模式。')

const sidebarOpen = ref(false)
const SIDEBAR_DEFAULT_WIDTH = 340
const SIDEBAR_MIN_WIDTH = 330
const SIDEBAR_MAX_WIDTH = 720
const sidebarWidth = ref(SIDEBAR_DEFAULT_WIDTH)
const sidebarWidthBeforeMaximize = ref(SIDEBAR_DEFAULT_WIDTH)
const sidebarMaximized = ref(false)
const sidebarResizing = ref(false)
const activeSidebarTab = ref('project')
const sidebarTabs = [
  { key: 'project', name: '项目', tooltip: '项目管理：创建、筛选和高亮查看工程项目，控制地图、照片和点位的显示范围。' },
  { key: 'photos', name: '照片', tooltip: '照片管理：上传、查看和处理工程照片，读取拍摄时间、GPS 和缩略图信息。' },
  { key: 'noGps', name: '无GPS', tooltip: '无GPS照片：集中查看没有定位信息的照片，后续可手动补充或修正位置。' },
  { key: 'points', name: '点位', tooltip: '点位管理：查看、定位和维护地图上的照片点位，用于工程位置核对和展示。' },
  { key: 'tasks', name: '任务', tooltip: '任务管理：查看照片处理、缩略图生成、导入导出等后台任务执行状态。' },
  { key: 'export', name: '导出', tooltip: '导出打印：导出 CSV、GeoJSON、QGIS 样式和资料包，供制图、打印和归档使用。' },
]
const mapSearchKeyword = ref('')
const mapUiPanel = ref(null)
const mapUiMessage = ref('')
const BASEMAP_STORAGE_KEY = 'photo-map-base-layer'
const MAPLIBRE_SCRIPT_ID = 'photo-map-maplibre-script'
const MAPLIBRE_CSS_ID = 'photo-map-maplibre-css'
const MAPLIBRE_SCRIPT_URL = 'https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.js'
const MAPLIBRE_CSS_URL = 'https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.css'
const MAPLIBRE_LOAD_TIMEOUT_MS = 8000
const MAPLIBRE_ZOOM_OFFSET = -1
const MAPLIBRE_SYNC_DEBUG_LIMIT = 40
const SHORTBREAD_VECTOR_TILE_URL = 'https://vector.openstreetmap.org/shortbread_v1/{z}/{x}/{y}.mvt'
const SHORTBREAD_GLYPHS_URL = 'https://demotiles.maplibre.org/font/{fontstack}/{range}.pbf'
const SHORTBREAD_ATTRIBUTION = '© OpenStreetMap contributors'
const TERRITORY_VECTOR_TILE_URL = 'https://basemaps.arcgis.com/arcgis/rest/services/World_Basemap_v2/VectorTileServer/tile/{z}/{y}/{x}.pbf'
const SUPPORTED_MAPLIBRE_LAYER_TYPES = new Set(['background', 'fill', 'line', 'symbol', 'circle', 'heatmap', 'fill-extrusion', 'raster', 'hillshade'])

const vectorBasemapResources = {
  shortbread: {
    tiles: [SHORTBREAD_VECTOR_TILE_URL],
    glyphs: SHORTBREAD_GLYPHS_URL,
    sprite: '',
    attribution: SHORTBREAD_ATTRIBUTION,
    minzoom: 0,
    maxzoom: 14,
  },
  arcgisTerritory: {
    tiles: [TERRITORY_VECTOR_TILE_URL],
    glyphs: '',
    sprite: '',
    attribution: 'Esri, OpenStreetMap contributors',
    minzoom: 0,
    maxzoom: 14,
  },
}

const basemapConfig = {
  standard: {
    key: 'standard',
    name: '标准地图',
    type: 'raster',
    note: '当前默认 OpenStreetMap 底图，兼容兜底。',
  },
  'vector-colorful': {
    key: 'vector-colorful',
    type: 'vector',
    styleKind: 'shortbread',
    resourceKey: 'shortbread',
    name: '工程彩色图',
    note: '彩色矢量底图，道路、水系、建筑轮廓较清楚，适合现场查看。',
    styleUrl: '/map-styles/shortbread/colorful.json',
  },
  'vector-territory': {
    key: 'vector-territory',
    type: 'vector',
    styleKind: 'arcgis',
    resourceKey: 'arcgisTerritory',
    name: '工程浅色图',
    note: '浅色矢量底图，适合叠加点位、编号和后续打印输出。',
    styleUrl: '/map-styles/shortbread/light.json',
  },
}

const basemapOptions = Object.values(basemapConfig)

function isBasemapKey(value) {
  return Boolean(basemapConfig[value])
}

function isVectorBasemapKey(value) {
  return basemapConfig[value]?.type === 'vector'
}

const MARKER_LABEL_STORAGE_KEYS = {
  enabled: 'photoMap.markerLabel.enabled',
  mode: 'photoMap.markerLabel.mode',
  position: 'photoMap.markerLabel.position',
  size: 'photoMap.markerLabel.size',
  background: 'photoMap.markerLabel.background',
}

const MARKER_CLUSTER_STORAGE_KEYS = {
  enabled: 'photoMap.markerCluster.enabled',
  radiusMeters: 'photoMap.markerCluster.radiusMeters',
}

const MARKER_LABEL_LINE_STORAGE_KEYS = {
  enabled: 'photoMap.markerLabelLine.enabled',
  lengthPx: 'photoMap.markerLabelLine.lengthPx',
  widthPx: 'photoMap.markerLabelLine.widthPx',
  shape: 'photoMap.markerLabelLine.shape',
  strokeStyle: 'photoMap.markerLabelLine.strokeStyle',
}

const MARKER_LABEL_AVOIDANCE_STORAGE_KEYS = {
  enabled: 'photoMap.markerLabelAvoidance.enabled',
  mode: 'photoMap.markerLabelAvoidance.mode',
  strength: 'photoMap.markerLabelAvoidance.strength',
  spacingPx: 'photoMap.markerLabelAvoidance.spacingPx',
  maxOffsetPx: 'photoMap.markerLabelAvoidance.maxOffsetPx',
}

const MARKER_LABEL_MANUAL_ENABLED_STORAGE_KEY = 'photoMap.markerLabelManual.enabled'
const MARKER_LABEL_MANUAL_OFFSETS_STORAGE_KEY = 'photoMapLabelManualOffsets'

const POINT_MARKER_STYLE_STORAGE_KEY = 'photo-map-point-marker-style'
const PROJECT_NUMBERING_SETTINGS_STORAGE_KEY = 'photoMapProjectNumberingSettings'

// 点位标签用于主地图交互层，打印预览通过当前地图截图同步呈现。
const markerLabelModeOptions = [
  { value: 'none', label: '不显示' },
  { value: 'point', label: '点位编号' },
  { value: 'project_point', label: '项目名 + 点位编号' },
  { value: 'filename', label: '照片文件名' },
  { value: 'time', label: '拍摄时间' },
  { value: 'project_sequence', label: '项目名 + 拍摄序号' },
  { value: 'remark', label: '备注' },
]

const markerLabelPositionOptions = [
  { value: 'right', label: '右侧' },
  { value: 'left', label: '左侧' },
  { value: 'top', label: '上方' },
  { value: 'bottom', label: '下方' },
]

const markerLabelSizeOptions = [
  { value: 'small', label: '小' },
  { value: 'medium', label: '中' },
  { value: 'large', label: '大' },
]

const markerClusterRadiusOptions = [
  { value: 5, label: '5 米' },
  { value: 10, label: '10 米' },
  { value: 20, label: '20 米' },
  { value: 50, label: '50 米' },
  { value: 100, label: '100 米' },
  { value: 200, label: '200 米' },
  { value: 500, label: '500 米' },
  { value: 1000, label: '1000 米' },
  { value: 2000, label: '2000 米' },
  { value: 5000, label: '5000 米' },
]

const markerLabelLineLengthOptions = [
  { value: 8, label: '8 px' },
  { value: 12, label: '12 px' },
  { value: 16, label: '16 px' },
  { value: 24, label: '24 px' },
  { value: 32, label: '32 px' },
  { value: 48, label: '48 px' },
  { value: 64, label: '64 px' },
]

const markerLabelLineWidthOptions = [
  { value: 1, label: '1 px' },
  { value: 1.5, label: '1.5 px' },
  { value: 2, label: '2 px' },
  { value: 3, label: '3 px' },
  { value: 4, label: '4 px' },
]

const markerLabelLineShapeOptions = [
  { value: 'straight', label: '直线' },
  { value: 'polyline', label: '折线' },
  { value: 'curve', label: '弧线' },
]

const markerLabelLineStrokeOptions = [
  { value: 'solid', label: '实线' },
  { value: 'dashed', label: '虚线' },
  { value: 'dotted', label: '点线' },
]

const markerLabelAvoidanceModeOptions = [
  { value: 'auto', label: '自动' },
  { value: 'right', label: '向右排列' },
  { value: 'left', label: '向左排列' },
  { value: 'split', label: '左右分列' },
  { value: 'surround', label: '环绕散开' },
]

const markerLabelAvoidanceStrengthOptions = [
  { value: 'compact', label: '紧凑' },
  { value: 'standard', label: '标准' },
  { value: 'loose', label: '宽松' },
]

const markerLabelAvoidanceSpacingOptions = [
  { value: 8, label: '8 px' },
  { value: 12, label: '12 px' },
  { value: 16, label: '16 px' },
  { value: 24, label: '24 px' },
  { value: 32, label: '32 px' },
]

const markerLabelAvoidanceMaxOffsetOptions = [
  { value: 40, label: '40 px' },
  { value: 80, label: '80 px' },
  { value: 120, label: '120 px' },
  { value: 200, label: '200 px' },
]

const pointMarkerStyleOptions = [
  { value: 'pin', label: '指针' },
  { value: 'dot', label: '小圆点' },
]

const projectNumberingModeOptions = [
  { value: 'keep', label: '保持当前编号' },
  { value: 'direction', label: '方向自动编号' },
  { value: 'manual', label: '手工点击编号' },
  { value: 'road', label: '沿道路方向编号' },
]

const projectNumberingDirectionOptions = [
  { value: 'south-to-north', label: '从南到北' },
  { value: 'north-to-south', label: '从北到南' },
  { value: 'west-to-east', label: '从西到东' },
  { value: 'east-to-west', label: '从东到西' },
]

const projectNumberingDigitOptions = [2, 3, 4]

function storedOptionValue(key, options, fallback) {
  try {
    const value = window.localStorage.getItem(key)
    return options.some((option) => option.value === value) ? value : fallback
  } catch {
    return fallback
  }
}

function storedBooleanValue(key, fallback) {
  try {
    const value = window.localStorage.getItem(key)
    if (value === 'true') return true
    if (value === 'false') return false
    return fallback
  } catch {
    return fallback
  }
}

function storedNumberOptionValue(key, options, fallback) {
  try {
    const value = Number(window.localStorage.getItem(key))
    return options.some((option) => option.value === value) ? value : fallback
  } catch {
    return fallback
  }
}

function saveMarkerLabelOptions() {
  try {
    window.localStorage.setItem(MARKER_LABEL_STORAGE_KEYS.enabled, String(markerLabelOptions.value.enabled))
    window.localStorage.setItem(MARKER_LABEL_STORAGE_KEYS.mode, markerLabelOptions.value.mode)
    window.localStorage.setItem(MARKER_LABEL_STORAGE_KEYS.position, markerLabelOptions.value.position)
    window.localStorage.setItem(MARKER_LABEL_STORAGE_KEYS.size, markerLabelOptions.value.size)
    window.localStorage.setItem(MARKER_LABEL_STORAGE_KEYS.background, String(markerLabelOptions.value.background))
  } catch {
    // 标签显示是轻量偏好设置，localStorage 不可用时不影响地图主功能。
  }
}

function saveMarkerClusterOptions() {
  try {
    window.localStorage.setItem(MARKER_CLUSTER_STORAGE_KEYS.enabled, String(markerClusterOptions.value.enabled))
    window.localStorage.setItem(MARKER_CLUSTER_STORAGE_KEYS.radiusMeters, String(markerClusterOptions.value.radiusMeters))
  } catch {
    // 聚合设置是轻量偏好设置，localStorage 不可用时不影响地图主功能。
  }
}

function saveMarkerLabelLineOptions() {
  try {
    window.localStorage.setItem(MARKER_LABEL_LINE_STORAGE_KEYS.enabled, String(markerLabelLineOptions.value.enabled))
    window.localStorage.setItem(MARKER_LABEL_LINE_STORAGE_KEYS.lengthPx, String(markerLabelLineOptions.value.lengthPx))
    window.localStorage.setItem(MARKER_LABEL_LINE_STORAGE_KEYS.widthPx, String(markerLabelLineOptions.value.widthPx))
    window.localStorage.setItem(MARKER_LABEL_LINE_STORAGE_KEYS.shape, markerLabelLineOptions.value.shape)
    window.localStorage.setItem(MARKER_LABEL_LINE_STORAGE_KEYS.strokeStyle, markerLabelLineOptions.value.strokeStyle)
  } catch {
    // 连线设置是轻量偏好设置，localStorage 不可用时不影响地图主功能。
  }
}

function saveMarkerLabelAvoidanceOptions() {
  try {
    window.localStorage.setItem(MARKER_LABEL_AVOIDANCE_STORAGE_KEYS.enabled, String(markerLabelAvoidanceOptions.value.enabled))
    window.localStorage.setItem(MARKER_LABEL_AVOIDANCE_STORAGE_KEYS.mode, markerLabelAvoidanceOptions.value.mode)
    window.localStorage.setItem(MARKER_LABEL_AVOIDANCE_STORAGE_KEYS.strength, markerLabelAvoidanceOptions.value.strength)
    window.localStorage.setItem(MARKER_LABEL_AVOIDANCE_STORAGE_KEYS.spacingPx, String(markerLabelAvoidanceOptions.value.spacingPx))
    window.localStorage.setItem(MARKER_LABEL_AVOIDANCE_STORAGE_KEYS.maxOffsetPx, String(markerLabelAvoidanceOptions.value.maxOffsetPx))
  } catch {
    // 标签避让是轻量偏好设置，localStorage 不可用时不影响地图主功能。
  }
}

function loadMarkerLabelManualOffsets() {
  try {
    const raw = window.localStorage.getItem(MARKER_LABEL_MANUAL_OFFSETS_STORAGE_KEY)
    const parsed = raw ? JSON.parse(raw) : {}
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
      return {}
    }

    const normalized = {}
    Object.entries(parsed).forEach(([key, value]) => {
      const dx = Number(value?.dx)
      const dy = Number(value?.dy)
      if (!key || !Number.isFinite(dx) || !Number.isFinite(dy)) {
        return
      }

      normalized[key] = {
        dx,
        dy,
        updatedAt: typeof value?.updatedAt === 'string' ? value.updatedAt : new Date().toISOString(),
      }
    })
    return normalized
  } catch {
    return {}
  }
}

function saveMarkerLabelManualOptions() {
  try {
    window.localStorage.setItem(MARKER_LABEL_MANUAL_ENABLED_STORAGE_KEY, String(markerLabelManualOptions.value.enabled))
  } catch {
    // Manual label dragging is a local preference; ignore storage failures.
  }
}

function saveMarkerLabelManualOffsets() {
  try {
    window.localStorage.setItem(MARKER_LABEL_MANUAL_OFFSETS_STORAGE_KEY, JSON.stringify(markerLabelManualOffsets.value || {}))
  } catch {
    // Manual label offsets are browser-only view state; ignore storage failures.
  }
}

function savePointMarkerStyle() {
  try {
    window.localStorage.setItem(POINT_MARKER_STYLE_STORAGE_KEY, pointMarkerStyle.value)
  } catch {
    // 点位样式是轻量偏好设置，localStorage 不可用时不影响地图主功能。
  }
}

const markerLabelOptions = ref({
  enabled: storedBooleanValue(MARKER_LABEL_STORAGE_KEYS.enabled, false),
  mode: storedOptionValue(MARKER_LABEL_STORAGE_KEYS.mode, markerLabelModeOptions, 'project_point'),
  position: storedOptionValue(MARKER_LABEL_STORAGE_KEYS.position, markerLabelPositionOptions, 'right'),
  size: storedOptionValue(MARKER_LABEL_STORAGE_KEYS.size, markerLabelSizeOptions, 'medium'),
  background: storedBooleanValue(MARKER_LABEL_STORAGE_KEYS.background, true),
})

const markerClusterOptions = ref({
  enabled: storedBooleanValue(MARKER_CLUSTER_STORAGE_KEYS.enabled, true),
  radiusMeters: storedNumberOptionValue(MARKER_CLUSTER_STORAGE_KEYS.radiusMeters, markerClusterRadiusOptions, 20),
})

const markerLabelLineOptions = ref({
  enabled: storedBooleanValue(MARKER_LABEL_LINE_STORAGE_KEYS.enabled, true),
  lengthPx: storedNumberOptionValue(MARKER_LABEL_LINE_STORAGE_KEYS.lengthPx, markerLabelLineLengthOptions, 24),
  widthPx: storedNumberOptionValue(MARKER_LABEL_LINE_STORAGE_KEYS.widthPx, markerLabelLineWidthOptions, 1.5),
  shape: storedOptionValue(MARKER_LABEL_LINE_STORAGE_KEYS.shape, markerLabelLineShapeOptions, 'straight'),
  strokeStyle: storedOptionValue(MARKER_LABEL_LINE_STORAGE_KEYS.strokeStyle, markerLabelLineStrokeOptions, 'solid'),
})

const markerLabelAvoidanceOptions = ref({
  enabled: storedBooleanValue(MARKER_LABEL_AVOIDANCE_STORAGE_KEYS.enabled, true),
  mode: storedOptionValue(MARKER_LABEL_AVOIDANCE_STORAGE_KEYS.mode, markerLabelAvoidanceModeOptions, 'auto'),
  strength: storedOptionValue(MARKER_LABEL_AVOIDANCE_STORAGE_KEYS.strength, markerLabelAvoidanceStrengthOptions, 'standard'),
  spacingPx: storedNumberOptionValue(MARKER_LABEL_AVOIDANCE_STORAGE_KEYS.spacingPx, markerLabelAvoidanceSpacingOptions, 12),
  maxOffsetPx: storedNumberOptionValue(MARKER_LABEL_AVOIDANCE_STORAGE_KEYS.maxOffsetPx, markerLabelAvoidanceMaxOffsetOptions, 120),
})

const markerLabelManualOptions = ref({
  enabled: storedBooleanValue(MARKER_LABEL_MANUAL_ENABLED_STORAGE_KEY, true),
})

const markerLabelManualOffsets = ref(loadMarkerLabelManualOffsets())

const pointMarkerStyle = ref(storedOptionValue(POINT_MARKER_STYLE_STORAGE_KEY, pointMarkerStyleOptions, 'pin'))
const projectNumberingSettings = ref(loadProjectNumberingSettings())
const projectNumberingSelectedProjectId = ref(null)
const projectNumberingDraft = ref(defaultProjectNumberingSettings())
const projectNumberingMessage = ref('')
const projectNumberingManualActive = ref(false)
const projectNumberingManualProjectId = ref(null)
const projectNumberingManualOrder = ref([])
const projectNumberingManualConfirmPending = ref(false)
const projectNumberingRoadPickMode = ref(null)
const projectNumberingRoadEditingActive = ref(false)
const projectNumberingRoadEditingProjectId = ref(null)

const markerClusterStatusText = computed(() => {
  return markerClusterOptions.value.enabled ? `开启 / ${markerClusterOptions.value.radiusMeters}米` : '关闭'
})

const pointMarkerStyleText = computed(() => {
  return pointMarkerStyleOptions.find((option) => option.value === pointMarkerStyle.value)?.label || '指针'
})

const markerLabelLineStatusText = computed(() => {
  if (!markerLabelLineOptions.value.enabled) {
    return '关闭'
  }

  const shapeText = markerLabelLineShapeOptions.find((option) => option.value === markerLabelLineOptions.value.shape)?.label || '直线'
  const strokeText = markerLabelLineStrokeOptions.find((option) => option.value === markerLabelLineOptions.value.strokeStyle)?.label || '实线'
  return `开启 / ${markerLabelLineOptions.value.lengthPx}px / ${markerLabelLineOptions.value.widthPx}px / ${shapeText} / ${strokeText}`
})

const markerLabelAvoidanceStatusText = computed(() => {
  if (!markerLabelAvoidanceOptions.value.enabled) {
    return '关闭'
  }

  const modeText = markerLabelAvoidanceModeOptions.find((option) => option.value === markerLabelAvoidanceOptions.value.mode)?.label || '自动'
  const strengthText = markerLabelAvoidanceStrengthOptions.find((option) => option.value === markerLabelAvoidanceOptions.value.strength)?.label || '标准'
  return `开启 / ${modeText} / ${strengthText} / ${markerLabelAvoidanceOptions.value.spacingPx}px / 最大${markerLabelAvoidanceOptions.value.maxOffsetPx}px`
})

const markerLabelManualCount = computed(() => Object.keys(markerLabelManualOffsets.value || {}).length)

const markerLabelManualStatusText = computed(() => {
  return `当前手动调整：${markerLabelManualCount.value} 个标签。`
})

const printMapScaleOptions = [
  { value: 1, name: '1x 快速' },
  { value: 2, name: '2x 普通' },
  { value: 4, name: '4x 高清，推荐' },
  { value: 8, name: '8x 实验' },
]
const printMapScaleValues = printMapScaleOptions.map((option) => option.value)
const printMapRangeOptions = [
  { value: 'current_view', name: '当前视野' },
  { value: 'current_project', name: '当前项目全部点位' },
  { value: 'all_projects', name: '所有项目点位' },
]

function normalizePrintMapScale(value) {
  const numeric = Number(value)
  if (numeric === 1) return 1
  if (numeric === 2) return 2
  if (numeric === 3 || numeric === 4) return 4
  if (numeric === 6 || numeric === 8 || numeric === 10) return 8
  return PRINT_MAP_SCALE_DEFAULT
}

function loadStoredPrintMapScale() {
  try {
    return normalizePrintMapScale(window.localStorage.getItem(PRINT_MAP_SCALE_STORAGE_KEY))
  } catch {
    return PRINT_MAP_SCALE_DEFAULT
  }
}

function savePrintMapScale(value) {
  try {
    window.localStorage.setItem(PRINT_MAP_SCALE_STORAGE_KEY, String(normalizePrintMapScale(value)))
  } catch (error) {
    console.warn('Save print map scale failed.', error)
  }
}

function printMapScaleName(value) {
  const normalized = normalizePrintMapScale(value)
  return printMapScaleOptions.find((option) => option.value === normalized)?.name || `${normalized}x`
}

function normalizePrintMapRange(value) {
  const text = String(value || '').trim()
  if (['current_project', 'project', 'currentProject', 'selected_project'].includes(text)) {
    return 'current_project'
  }
  if (['all_projects', 'all', 'allProjects'].includes(text)) {
    return 'all_projects'
  }
  return 'current_view'
}

function printMapRangeName(value) {
  const normalized = normalizePrintMapRange(value)
  return printMapRangeOptions.find((option) => option.value === normalized)?.name || '当前视野'
}

function loadStoredBasemapKey() {
  try {
    const stored = window.localStorage.getItem(BASEMAP_STORAGE_KEY)
    return isBasemapKey(stored) ? stored : 'standard'
  } catch {
    return 'standard'
  }
}

const initialBasemapKey = loadStoredBasemapKey()
const activeBasemap = ref('standard')
const isVectorBasemapActive = computed(() => isVectorBasemapKey(activeBasemap.value))
const maplibreErrorMessage = ref('')
const vectorMapInitializing = ref(false)
const vectorMapLoaded = ref(false)
const vectorMapFailed = ref(false)
const vectorMapFallbackTriggered = ref(false)
const vectorBasemapReady = ref(false)
const currentVectorBasemapKey = ref(null)
const pendingBasemap = ref(null)
const lastSuccessfulBasemap = ref('standard')
const currentPageUrl = computed(() => window.location.href)

const fileInputRef = ref(null)
const selectedFiles = ref([])
const uploading = ref(false)

const tasks = ref([])
const taskSummary = ref(null)
const taskStatusFilter = ref('all')
const taskScope = ref('current')
const taskMessage = ref('')
const smartPollingRunning = ref(false)
const smartPollingMessage = ref('智能轮询空闲。')
const smartPollingLastRefresh = ref('')
let smartPollingTimer = null
let smartPollingBusy = false

const trackedTaskId = ref(null)
const trackedTask = ref(null)
const trackedTaskMessage = ref('')
const trackedTaskTimer = ref(null)
const trackedTaskPolling = ref(false)

const diagnosticsRunning = ref(false)
const diagnosticsMessage = ref('尚未检测。')
const diagnosticsLastRun = ref('')
const diagnosticsResults = ref([])

const exportRunning = ref(false)

const printMapOptions = ref({
  paperSize: 'A4',
  orientation: 'landscape',
  quality: 'standard',
  renderScale: loadStoredPrintMapScale(),
  range: 'current_view',
  showScale: true,
  showNorth: true,
  showPointNumber: true,
  showTitle: true,
})

const printPhotoLayoutOptions = [
  { value: '1x1', name: '1 × 1（每页 1 张）' },
  { value: '1x2', name: '1 × 2（每页 2 张）' },
  { value: '2x2', name: '2 × 2（每页 4 张）' },
  { value: '3x3', name: '3 × 3（每页 9 张）' },
  { value: '4x4', name: '4 × 4（每页 16 张）' },
  { value: '5x5', name: '5 × 5（每页 25 张）' },
  { value: '6x6', name: '6 × 6（每页 36 张）' },
  { value: '7x7', name: '7 × 7（每页 49 张）' },
  { value: '8x8', name: '8 × 8（每页 64 张）' },
  { value: '9x9', name: '9 × 9（每页 81 张）' },
]

const printPhotoOptions = ref({
  paperSize: 'A4',
  orientation: 'landscape',
  layout: '1x1',
  includeInfo: true,
  includePageNo: true,
  includeBorder: true,
  includeHeader: true,
})

const printMapPreviewLoading = ref(false)
const printCleanMode = ref(false)
const printMapProjectId = ref(null)
const printMapPreviewZoomOffset = ref(0)
const printMapPreview = ref({
  open: false,
  imageUrl: '',
  title: '',
  projectName: '',
  createdAt: '',
  optionsText: '',
  pointCount: 0,
  paperSize: 'A4',
  orientation: 'landscape',
  scaleText: '',
  scaleLabel: '',
  scaleBarWidth: 120,
  actualScale: PRINT_MAP_SCALE_DEFAULT,
  basemapWarning: '',
})

const printPhotoPreview = ref({
  open: false,
  title: '',
  createdAt: '',
  optionsText: '',
  paperSize: 'A4',
  orientation: 'landscape',
  layout: '1x1',
  includeInfo: true,
  includePageNo: true,
  includeBorder: true,
  includeHeader: true,
  totalCount: 0,
  pages: [],
})
const printPhotoProjectId = ref(null)
const printPhotoAssets = ref([])
const printPhotoAssetsLoading = ref(false)
const printPhotoLoadMessage = ref('')
const ASSET_PRINT_SELECTION_STORAGE_KEY = 'photoMapAssetPrintSelectionSettings'
function normalizeAssetPrintSelectionSettings(value) {
  if (!value || typeof value !== 'object' || Array.isArray(value)) {
    return {}
  }

  const normalized = {}
  Object.entries(value).forEach(([projectKey, projectValue]) => {
    if (!projectKey || !projectValue || typeof projectValue !== 'object' || Array.isArray(projectValue)) {
      return
    }

    const projectSelection = {}
    Object.entries(projectValue).forEach(([assetKey, selected]) => {
      if (!assetKey) {
        return
      }
      projectSelection[String(assetKey)] = selected !== false
    })
    normalized[String(projectKey)] = projectSelection
  })

  return normalized
}

function loadAssetPrintSelectionSettings() {
  try {
    return normalizeAssetPrintSelectionSettings(JSON.parse(window.localStorage.getItem(ASSET_PRINT_SELECTION_STORAGE_KEY) || '{}'))
  } catch {
    return {}
  }
}

const printPhotoSelectionByProject = ref(loadAssetPrintSelectionSettings())
const ASSET_PRINT_ROTATION_STORAGE_KEY = 'photoMapAssetPrintRotationSettings'
function normalizeAssetPrintRotationAngle(value) {
  const numericValue = Number(value)
  if (!Number.isFinite(numericValue)) {
    return 0
  }
  const snapped = Math.round(numericValue / 90) * 90
  return ((snapped % 360) + 360) % 360
}

function normalizeAssetPrintRotationSettings(value) {
  if (!value || typeof value !== 'object' || Array.isArray(value)) {
    return {}
  }

  const normalized = {}
  Object.entries(value).forEach(([assetKey, angle]) => {
    const normalizedAngle = normalizeAssetPrintRotationAngle(angle)
    if (assetKey && normalizedAngle !== 0) {
      normalized[String(assetKey)] = normalizedAngle
    }
  })
  return normalized
}

function loadAssetPrintRotationSettings() {
  try {
    return normalizeAssetPrintRotationSettings(JSON.parse(window.localStorage.getItem(ASSET_PRINT_ROTATION_STORAGE_KEY) || '{}'))
  } catch {
    return {}
  }
}

const printPhotoRotationByAsset = ref(loadAssetPrintRotationSettings())
const printPhotoImageMetricsByAsset = ref({})
const printPhotoViewMode = ref('all')
let printPhotoLoadRequestId = 0
let printMapPreviewRefreshTimer = null
let printMapPreviewRefreshPending = false

const printMapPreviewPaperClass = computed(() => {
  return [
    'print-preview-sheet',
    `paper-${printMapPreview.value.paperSize.toLowerCase()}`,
    `paper-${printMapPreview.value.orientation}`,
  ]
})

const printPhotoPreviewPaperClass = computed(() => {
  return [
    'print-photo-preview-sheet',
    `paper-${printPhotoOptions.value.paperSize.toLowerCase()}`,
    `paper-${printPhotoOptions.value.orientation || 'portrait'}`,
    `layout-${printPhotoOptions.value.layout}`,
  ]
})

const printMapOrientationText = computed(() => {
  return printMapOptions.value.orientation === 'landscape' ? '横向' : '纵向'
})

const printMapQualityText = computed(() => {
  if (printMapOptions.value.quality === 'small') return '小体积'
  if (printMapOptions.value.quality === 'high') return '高清'
  return '标准'
})

const printMapScaleText = computed(() => printMapScaleName(printMapOptions.value.renderScale))

const printMapRangeText = computed(() => {
  return printMapRangeName(printMapOptions.value.range)
})

const printMapElementText = computed(() => {
  const extra = []
  if (printMapOptions.value.showTitle) extra.push('标题')
  if (printMapOptions.value.showScale) extra.push('比例尺')
  if (printMapOptions.value.showNorth) extra.push('指北针')
  if (printMapOptions.value.showPointNumber) extra.push('点位编号')
  return extra.join('、') || '无附加元素'
})

const printMapOptionText = computed(() => {
  return `${printMapOptions.value.paperSize} / ${printMapOrientationText.value} / ${printMapQualityText.value} / ${printMapScaleText.value} / ${printMapRangeText.value} / 点位：${pointMarkerStyleText.value} / 聚合：${markerClusterStatusText.value} / 连线：${markerLabelLineStatusText.value} / 标签避让：${markerLabelAvoidanceStatusText.value} / 显示：${printMapElementText.value}`
})

const printMapCompactOptionText = computed(() => {
  return `${printMapOptions.value.paperSize} / ${printMapOrientationText.value} / ${printMapRangeText.value} / ${printMapScaleText.value}`
})

const printPhotoOptionText = computed(() => {
  const orientationText = printPhotoOptions.value.orientation === 'landscape' ? '横向' : '纵向'
  return `${printPhotoOptions.value.paperSize} / ${orientationText} / ${printPhotoOptions.value.layout}`
})

const currentProjectName = computed(() => {
  return currentProject.value?.name || '尚未选择项目'
})

const currentProjectId = computed(() => {
  return currentProject.value?.id || null
})

const printMapProject = computed(() => {
  const projectId = Number(printMapProjectId.value)
  if (projectId) {
    const matchedProject = projects.value.find((project) => Number(project.id) === projectId)
    if (matchedProject) {
      return matchedProject
    }
  }

  return currentProject.value || projects.value[0] || null
})

const printMapProjectName = computed(() => {
  return printMapProject.value?.name || currentProjectName.value
})

const printMapSelectedProjectId = computed(() => {
  return printMapProject.value?.id || null
})

const selectedProjectIdList = computed(() => {
  const existingIds = new Set(projects.value.map((project) => Number(project.id)))
  return Array.from(selectedProjectIds.value)
    .map((id) => Number(id))
    .filter((id) => existingIds.has(id))
})

const selectedProjectCount = computed(() => selectedProjectIdList.value.length)

const currentProjectHidden = computed(() => {
  return Boolean(currentProject.value?.id && !selectedProjectIds.value.has(Number(currentProject.value.id)))
})


const sortedProjects = computed(() => {
  const collator = new Intl.Collator('zh-CN', {
    numeric: true,
    sensitivity: 'base',
  })
  const createdTime = (project) => {
    const timestamp = new Date(project?.created_at || 0).getTime()
    return Number.isFinite(timestamp) ? timestamp : 0
  }

  return [...projects.value].sort((left, right) => {
    switch (projectSortMode.value) {
      case 'created_asc':
        return createdTime(left) - createdTime(right)
      case 'name_asc':
        return collator.compare(left?.name || '', right?.name || '')
      case 'name_desc':
        return collator.compare(right?.name || '', left?.name || '')
      case 'photo_desc':
        return projectPhotoCount(right) - projectPhotoCount(left)
      case 'photo_asc':
        return projectPhotoCount(left) - projectPhotoCount(right)
      case 'created_desc':
      default:
        return createdTime(right) - createdTime(left)
    }
  })
})

const photoProjectOptions = computed(() => {
  const collator = new Intl.Collator('zh-CN', {
    numeric: true,
    sensitivity: 'base',
  })

  return [...projects.value].sort((left, right) => {
    return collator.compare(left?.name || '', right?.name || '')
  })
})

function projectPhotoCount(project) {
  return Number(project?.photo_count || 0)
}

function projectTaskCount(project) {
  return Number(project?.task_count || 0)
}

function defaultProjectNumberingSettings() {
  return {
    mode: 'keep',
    direction: 'south-to-north',
    startNumber: 1,
    digits: 3,
    roadStartId: '',
    roadEndId: '',
    roadWaypoints: [],
  }
}

function normalizeProjectNumberingSettings(value = {}) {
  const defaults = defaultProjectNumberingSettings()
  const source = value && typeof value === 'object' && !Array.isArray(value) ? value : {}
  const mode = projectNumberingModeOptions.some((option) => option.value === source.mode) ? source.mode : defaults.mode
  const direction = projectNumberingDirectionOptions.some((option) => option.value === source.direction)
    ? source.direction
    : defaults.direction
  const startNumber = Math.max(1, Math.floor(Number(source.startNumber || defaults.startNumber)))
  const digits = projectNumberingDigitOptions.includes(Number(source.digits)) ? Number(source.digits) : defaults.digits

  return {
    mode,
    direction,
    startNumber,
    digits,
    numberMap: normalizeProjectNumberingMap(source.numberMap),
    manualOrder: normalizeProjectNumberingOrder(source.manualOrder),
    roadStartId: String(source.roadStartId || '').trim(),
    roadEndId: String(source.roadEndId || '').trim(),
    roadWaypoints: normalizeProjectNumberingWaypoints(source.roadWaypoints),
  }
}

function normalizeProjectNumberingMap(value = {}) {
  if (!value || typeof value !== 'object' || Array.isArray(value)) {
    return {}
  }

  return Object.fromEntries(Object.entries(value)
    .map(([key, number]) => [String(key || '').trim(), String(number || '').trim()])
    .filter(([key, number]) => key && number))
}

function normalizeProjectNumberingOrder(value = []) {
  if (!Array.isArray(value)) {
    return []
  }

  const seen = new Set()
  const result = []
  for (const item of value) {
    const key = String(item || '').trim()
    if (!key || seen.has(key)) {
      continue
    }

    seen.add(key)
    result.push(key)
  }

  return result
}

function normalizeProjectNumberingWaypoints(value = []) {
  if (!Array.isArray(value)) {
    return []
  }

  return value
    .map((item) => {
      const longitude = Number(item?.longitude ?? item?.lng)
      const latitude = Number(item?.latitude ?? item?.lat)
      if (
        !Number.isFinite(longitude)
        || !Number.isFinite(latitude)
        || longitude < -180
        || longitude > 180
        || latitude < -90
        || latitude > 90
      ) {
        return null
      }

      return { longitude, latitude }
    })
    .filter(Boolean)
}

function projectNumberingKey(projectId) {
  const numericId = Number(projectId)
  return Number.isFinite(numericId) && numericId > 0 ? String(numericId) : ''
}

function loadProjectNumberingSettings() {
  try {
    const rawValue = window.localStorage.getItem(PROJECT_NUMBERING_SETTINGS_STORAGE_KEY)
    if (!rawValue) {
      return {}
    }

    const parsed = JSON.parse(rawValue)
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
      return {}
    }

    return Object.fromEntries(Object.entries(parsed).map(([key, value]) => {
      const source = value && typeof value === 'object' && !Array.isArray(value) ? value : {}
      return [
        key,
        {
          ...normalizeProjectNumberingSettings(source),
          updatedAt: typeof source.updatedAt === 'string' ? source.updatedAt : undefined,
        },
      ]
    }))
  } catch {
    return {}
  }
}

function saveProjectNumberingSettings(settings = projectNumberingSettings.value) {
  try {
    window.localStorage.setItem(PROJECT_NUMBERING_SETTINGS_STORAGE_KEY, JSON.stringify(settings || {}))
  } catch {
    // Numbering drafts are local UI state only; storage failures should not affect map use.
  }
}

function projectNumberingSettingsForProject(projectId) {
  const key = projectNumberingKey(projectId)
  return normalizeProjectNumberingSettings(key ? projectNumberingSettings.value?.[key] : null)
}

function loadProjectNumberingDraft(projectId) {
  stopProjectNumberingManualSession({ refresh: false })
  stopProjectNumberingRoadEditing({ refresh: false })
  projectNumberingSettings.value = loadProjectNumberingSettings()
  projectNumberingSelectedProjectId.value = Number(projectId) || null
  projectNumberingDraft.value = {
    ...projectNumberingSettingsForProject(projectId),
  }
  projectNumberingMessage.value = ''
  updateProjectNumberingRoadOverlay()
}

function preferredProjectNumberingProjectId() {
  const currentId = Number(currentProject.value?.id)
  if (currentId && projects.value.some((project) => Number(project.id) === currentId)) {
    return currentId
  }

  return projects.value[0]?.id ?? null
}

function ensureProjectNumberingProject(preferCurrent = false) {
  if (projects.value.length === 0) {
    projectNumberingSelectedProjectId.value = null
    projectNumberingDraft.value = defaultProjectNumberingSettings()
    return
  }

  const preferredId = preferredProjectNumberingProjectId()
  if (preferCurrent && preferredId) {
    const selectedId = Number(projectNumberingSelectedProjectId.value)
    if (selectedId !== Number(preferredId)) {
      loadProjectNumberingDraft(preferredId)
    }
    return
  }

  const selectedId = Number(projectNumberingSelectedProjectId.value)
  const selectedStillExists = selectedId && projects.value.some((project) => Number(project.id) === selectedId)
  if (selectedStillExists) {
    return
  }

  loadProjectNumberingDraft(preferredId)
}

function changeProjectNumberingProject(projectId) {
  loadProjectNumberingDraft(projectId)
}

function projectNumberingAssetKey(asset) {
  return markerLabelAssetKey(asset)
}

function projectNumberingCurrentProjectAssets(projectId = projectNumberingSelectedProjectId.value) {
  const numericProjectId = Number(projectId)
  if (!numericProjectId) {
    return []
  }

  return mapAssets.value.filter((asset) => {
    return Number(assetProjectId(asset)) === numericProjectId && isValidMapAsset(asset)
  })
}

function projectNumberingOriginalNumberMap(projectId = projectNumberingSelectedProjectId.value) {
  const numericProjectId = Number(projectId)
  const result = new globalThis.Map()
  if (!numericProjectId) {
    return result
  }

  for (const item of buildMapAssetMarkerItems(mapAssets.value || [])) {
    const asset = item?.asset
    if (!asset || Number(assetProjectId(asset)) !== numericProjectId) {
      continue
    }

    const key = projectNumberingAssetKey(asset)
    if (key) {
      const numberStatus = projectNumberingNumberStatusForAsset(asset)
      result.set(key, numberStatus.number || (numberStatus.suppressOriginal ? '' : paddedMarkerNumber(item.projectSequenceIndex || item.mapLabelIndex || result.size + 1)))
    }
  }

  return result
}

function compareProjectNumberingAssets(left, right, direction = 'south-to-north') {
  const leftLat = parseCoordinate(left?.latitude)
  const rightLat = parseCoordinate(right?.latitude)
  const leftLng = parseCoordinate(left?.longitude)
  const rightLng = parseCoordinate(right?.longitude)
  const epsilon = 0.0000001
  const compareNumber = (a, b) => {
    if (Math.abs(a - b) <= epsilon) {
      return 0
    }
    return a - b
  }
  let primary = 0
  let secondary = 0

  switch (direction) {
    case 'north-to-south':
      primary = compareNumber(rightLat, leftLat)
      secondary = compareNumber(leftLng, rightLng)
      break
    case 'west-to-east':
      primary = compareNumber(leftLng, rightLng)
      secondary = compareNumber(leftLat, rightLat)
      break
    case 'east-to-west':
      primary = compareNumber(rightLng, leftLng)
      secondary = compareNumber(leftLat, rightLat)
      break
    case 'south-to-north':
    default:
      primary = compareNumber(leftLat, rightLat)
      secondary = compareNumber(leftLng, rightLng)
      break
  }

  if (primary !== 0) {
    return primary
  }
  if (secondary !== 0) {
    return secondary
  }

  const filenameCompare = assetFilename(left).localeCompare(assetFilename(right), 'zh-CN', {
    numeric: true,
    sensitivity: 'base',
  })
  if (filenameCompare !== 0) {
    return filenameCompare
  }

  return projectNumberingAssetKey(left).localeCompare(projectNumberingAssetKey(right), 'zh-CN', {
    numeric: true,
    sensitivity: 'base',
  })
}

function buildProjectNumberingRows(projectId = projectNumberingSelectedProjectId.value, draft = projectNumberingDraft.value) {
  const normalizedDraft = normalizeProjectNumberingSettings(draft)
  const assets = projectNumberingCurrentProjectAssets(projectId)
    .sort((left, right) => compareProjectNumberingAssets(left, right, normalizedDraft.direction))
  const originalNumberMap = projectNumberingOriginalNumberMap(projectId)
  const startNumber = Math.max(1, Math.floor(Number(normalizedDraft.startNumber || 1)))
  const digits = projectNumberingDigitOptions.includes(Number(normalizedDraft.digits))
    ? Number(normalizedDraft.digits)
    : 3

  const rows = assets.map((asset, index) => {
    const assetKey = projectNumberingAssetKey(asset)
    return {
      assetKey,
      originalNumber: originalNumberMap.get(assetKey) || '',
      filename: assetFilename(asset),
      newNumber: String(startNumber + index).padStart(digits, '0'),
      status: '将参与编号',
    }
  }).filter((row) => row.assetKey)

  return {
    rows,
    numberMap: Object.fromEntries(rows.map((row) => [row.assetKey, row.newNumber])),
  }
}

function projectNumberingRoadAssetById(assetId, projectId = projectNumberingSelectedProjectId.value) {
  const key = String(assetId || '').trim()
  if (!key) {
    return null
  }

  return projectNumberingCurrentProjectAssets(projectId)
    .find((asset) => projectNumberingAssetKey(asset) === key) || null
}

function projectNumberingRoadAssetText(assetId, fallback = '未选择') {
  const asset = projectNumberingRoadAssetById(assetId)
  return asset ? `${assetFilename(asset)}（#${asset?.id || projectNumberingAssetKey(asset)}）` : fallback
}

function projectNumberingRoadWaypointText(waypoint, index) {
  const normalized = normalizeProjectNumberingWaypoints([waypoint])[0]
  if (!normalized) {
    return `拐点 ${index + 1}`
  }

  return `拐点 ${index + 1}：${normalized.latitude.toFixed(6)}, ${normalized.longitude.toFixed(6)}`
}

function roadNumberingAssetLonLat(asset) {
  if (!asset || !isValidMapAsset(asset)) {
    return null
  }

  const latitude = parseCoordinate(asset.latitude)
  const longitude = parseCoordinate(asset.longitude)
  if (!Number.isFinite(latitude) || !Number.isFinite(longitude)) {
    return null
  }

  return { latitude, longitude }
}

function buildProjectNumberingRoadPathPoints(projectId, draft) {
  const normalizedDraft = normalizeProjectNumberingSettings(draft)
  const startAsset = projectNumberingRoadAssetById(normalizedDraft.roadStartId, projectId)
  const endAsset = projectNumberingRoadAssetById(normalizedDraft.roadEndId, projectId)
  const startPoint = roadNumberingAssetLonLat(startAsset)
  const endPoint = roadNumberingAssetLonLat(endAsset)
  const waypoints = normalizeProjectNumberingWaypoints(normalizedDraft.roadWaypoints)

  return {
    startAsset,
    endAsset,
    startPoint,
    endPoint,
    waypoints,
    points: [
      ...(startPoint ? [startPoint] : []),
      ...waypoints,
      ...(endPoint ? [endPoint] : []),
    ],
  }
}

function projectPointOnRoadPath(point, pathPoints) {
  if (!point || !Array.isArray(pathPoints) || pathPoints.length < 2) {
    return null
  }

  let best = null
  let cumulative = 0
  for (let index = 0; index < pathPoints.length - 1; index += 1) {
    const start = pathPoints[index]
    const end = pathPoints[index + 1]
    const dx = end.longitude - start.longitude
    const dy = end.latitude - start.latitude
    const segmentLengthSquared = dx * dx + dy * dy
    const segmentLength = Math.sqrt(segmentLengthSquared)
    if (!Number.isFinite(segmentLengthSquared) || segmentLengthSquared <= 0 || !Number.isFinite(segmentLength)) {
      continue
    }

    const rawT = ((point.longitude - start.longitude) * dx + (point.latitude - start.latitude) * dy) / segmentLengthSquared
    const t = Math.max(0, Math.min(1, rawT))
    const projectedLongitude = start.longitude + dx * t
    const projectedLatitude = start.latitude + dy * t
    const offsetLongitude = point.longitude - projectedLongitude
    const offsetLatitude = point.latitude - projectedLatitude
    const distanceSquared = offsetLongitude * offsetLongitude + offsetLatitude * offsetLatitude
    const along = cumulative + segmentLength * t

    if (!best || distanceSquared < best.distanceSquared - 1e-18 || (
      Math.abs(distanceSquared - best.distanceSquared) <= 1e-18 && along < best.along
    )) {
      best = {
        along,
        distanceSquared,
        segmentIndex: index,
      }
    }

    cumulative += segmentLength
  }

  return best
}

function buildRoadProjectNumberingRows(projectId = projectNumberingSelectedProjectId.value, draft = projectNumberingDraft.value) {
  const normalizedDraft = normalizeProjectNumberingSettings(draft)
  const assets = projectNumberingCurrentProjectAssets(projectId)
  const originalNumberMap = projectNumberingOriginalNumberMap(projectId)
  const {
    startAsset,
    endAsset,
    startPoint,
    endPoint,
    points: pathPoints,
  } = buildProjectNumberingRoadPathPoints(projectId, normalizedDraft)

  if (assets.length < 2) {
    return {
      rows: [],
      numberMap: {},
      error: '当前项目点位不足，无法沿道路方向编号。',
    }
  }

  if (!startAsset || !endAsset || !startPoint || !endPoint) {
    return {
      rows: [],
      numberMap: {},
      error: '请先选择起点和终点。',
    }
  }

  const startKey = projectNumberingAssetKey(startAsset)
  const endKey = projectNumberingAssetKey(endAsset)
  if (startKey === endKey) {
    return {
      rows: [],
      numberMap: {},
      error: '起点和终点不能相同。',
    }
  }

  const validSegmentCount = pathPoints.slice(1).reduce((count, point, index) => {
    const previous = pathPoints[index]
    const dx = point.longitude - previous.longitude
    const dy = point.latitude - previous.latitude
    return count + (dx * dx + dy * dy > 0 ? 1 : 0)
  }, 0)

  if (validSegmentCount === 0) {
    return {
      rows: [],
      numberMap: {},
      error: '起点和终点坐标过近，无法计算道路方向。',
    }
  }

  const startNumber = Math.max(1, Math.floor(Number(normalizedDraft.startNumber || 1)))
  const digits = projectNumberingDigitOptions.includes(Number(normalizedDraft.digits))
    ? Number(normalizedDraft.digits)
    : 3

  const sortedAssets = [...assets].sort((left, right) => {
    const leftMeasure = projectPointOnRoadPath(roadNumberingAssetLonLat(left), pathPoints)
    const rightMeasure = projectPointOnRoadPath(roadNumberingAssetLonLat(right), pathPoints)
    const leftAlong = leftMeasure?.along ?? Number.MAX_SAFE_INTEGER
    const rightAlong = rightMeasure?.along ?? Number.MAX_SAFE_INTEGER
    const delta = leftAlong - rightAlong
    if (Math.abs(delta) > 0.000000000001) {
      return delta
    }

    const distanceDelta = (leftMeasure?.distanceSquared ?? Number.MAX_SAFE_INTEGER)
      - (rightMeasure?.distanceSquared ?? Number.MAX_SAFE_INTEGER)
    if (Math.abs(distanceDelta) > 0.000000000001) {
      return distanceDelta
    }

    const filenameCompare = assetFilename(left).localeCompare(assetFilename(right), 'zh-CN', {
      numeric: true,
      sensitivity: 'base',
    })
    if (filenameCompare !== 0) {
      return filenameCompare
    }

    return projectNumberingAssetKey(left).localeCompare(projectNumberingAssetKey(right), 'zh-CN', {
      numeric: true,
      sensitivity: 'base',
    })
  })

  const rows = sortedAssets.map((asset, index) => {
    const assetKey = projectNumberingAssetKey(asset)
    const status = assetKey === startKey
      ? '起点'
      : assetKey === endKey
        ? '终点'
        : '将参与编号'
    return {
      assetKey,
      originalNumber: originalNumberMap.get(assetKey) || '',
      filename: assetFilename(asset),
      newNumber: String(startNumber + index).padStart(digits, '0'),
      status,
    }
  }).filter((row) => row.assetKey)

  return {
    rows,
    numberMap: Object.fromEntries(rows.map((row) => [row.assetKey, row.newNumber])),
    startKey,
    endKey,
  }
}

function projectNumberingManualProjectKey() {
  return projectNumberingKey(projectNumberingManualProjectId.value)
}

function isProjectNumberingManualActiveForProject(projectId = projectNumberingSelectedProjectId.value) {
  const activeKey = projectNumberingManualProjectKey()
  const projectKey = projectNumberingKey(projectId)
  return projectNumberingManualActive.value && activeKey && activeKey === projectKey
}

function projectNumberingManualSequenceNumber(index, draft = projectNumberingDraft.value) {
  const normalizedDraft = normalizeProjectNumberingSettings(draft)
  const startNumber = Math.max(1, Math.floor(Number(normalizedDraft.startNumber || 1)))
  const digits = projectNumberingDigitOptions.includes(Number(normalizedDraft.digits))
    ? Number(normalizedDraft.digits)
    : 3

  return String(startNumber + index).padStart(digits, '0')
}

function projectNumberingManualOrderForCurrentDraft() {
  if (isProjectNumberingManualActiveForProject(projectNumberingSelectedProjectId.value)) {
    return normalizeProjectNumberingOrder(projectNumberingManualOrder.value)
  }

  return normalizeProjectNumberingOrder(projectNumberingDraft.value.manualOrder)
}

function projectNumberingManualOrderSet() {
  return new Set(normalizeProjectNumberingOrder(projectNumberingManualOrder.value))
}

function projectNumberingManualNumberForAsset(asset) {
  if (!asset || !isProjectNumberingManualActiveForProject(assetProjectId(asset))) {
    return ''
  }

  const key = projectNumberingAssetKey(asset)
  const index = projectNumberingManualOrder.value.indexOf(key)
  return index >= 0 ? projectNumberingManualSequenceNumber(index) : ''
}

function buildManualProjectNumberingRows(
  projectId = projectNumberingSelectedProjectId.value,
  draft = projectNumberingDraft.value,
  order = projectNumberingManualOrderForCurrentDraft(),
) {
  const projectAssets = projectNumberingCurrentProjectAssets(projectId)
  const assetByKey = new globalThis.Map(projectAssets.map((asset) => [projectNumberingAssetKey(asset), asset]))
  const originalNumberMap = projectNumberingOriginalNumberMap(projectId)
  const safeOrder = normalizeProjectNumberingOrder(order).filter((key) => assetByKey.has(key))
  const rows = safeOrder.map((assetKey, index) => {
    const asset = assetByKey.get(assetKey)
    return {
      assetKey,
      originalNumber: originalNumberMap.get(assetKey) || '',
      filename: assetFilename(asset),
      newNumber: projectNumberingManualSequenceNumber(index, draft),
      status: '已手工排序',
    }
  })

  return {
    rows,
    total: projectAssets.length,
    unnumberedCount: Math.max(0, projectAssets.length - rows.length),
    manualOrder: safeOrder,
    numberMap: Object.fromEntries(rows.map((row) => [row.assetKey, row.newNumber])),
  }
}

function stopProjectNumberingManualSession(options = {}) {
  const refresh = options.refresh !== false
  projectNumberingManualActive.value = false
  projectNumberingManualProjectId.value = null
  projectNumberingManualOrder.value = []
  projectNumberingManualConfirmPending.value = false
  if (refresh) {
    refreshProjectNumberingMapLabels()
  }
}

function startProjectNumberingManualSession() {
  const key = projectNumberingKey(projectNumberingSelectedProjectId.value)
  if (!key) {
    projectNumberingMessage.value = '请先选择一个项目。'
    return
  }

  if (projectNumberingDraft.value.mode !== 'manual') {
    projectNumberingDraft.value = {
      ...projectNumberingDraft.value,
      mode: 'manual',
    }
  }

  stopProjectNumberingRoadPick()
  const result = buildManualProjectNumberingRows(projectNumberingSelectedProjectId.value, projectNumberingDraft.value)
  projectNumberingManualProjectId.value = Number(projectNumberingSelectedProjectId.value)
  projectNumberingManualOrder.value = result.manualOrder
  projectNumberingManualActive.value = true
  projectNumberingManualConfirmPending.value = false
  projectNumberingMessage.value = '已进入手工编号模式，请按顺序点击当前项目地图点位。'
  refreshProjectNumberingMapLabels()
}

function undoLastProjectNumberingManualPoint() {
  if (!projectNumberingManualActive.value || projectNumberingManualOrder.value.length === 0) {
    projectNumberingMessage.value = '暂无可撤销编号。'
    return
  }

  projectNumberingManualOrder.value = projectNumberingManualOrder.value.slice(0, -1)
  projectNumberingManualConfirmPending.value = false
  projectNumberingMessage.value = `已撤销上一个编号，当前已编号 ${projectNumberingManualOrder.value.length} 个点位。`
  refreshProjectNumberingMapLabels()
}

function clearProjectNumberingManualSessionOrder() {
  if (!projectNumberingManualActive.value) {
    projectNumberingMessage.value = '请先开始手工编号。'
    return
  }

  projectNumberingManualOrder.value = []
  projectNumberingManualConfirmPending.value = false
  projectNumberingMessage.value = '已清空当前项目本次临时手工编号。'
  refreshProjectNumberingMapLabels()
}

function exitProjectNumberingManualSession() {
  stopProjectNumberingManualSession()
  projectNumberingMessage.value = '已退出手工编号模式，未应用的临时点击顺序已丢弃。'
}

function returnToProjectNumberingManualSession() {
  projectNumberingManualConfirmPending.value = false
  projectNumberingMessage.value = '请继续点击未编号点位，完成后再应用编号。'
}

function confirmPartialManualProjectNumbering() {
  saveProjectNumberingDraft({ allowPartialManual: true })
}

function projectNumberingManualCandidateAssetsFromClickAssets(assets = []) {
  const projectId = Number(projectNumberingManualProjectId.value || projectNumberingSelectedProjectId.value)
  if (!projectId) {
    return []
  }

  const orderIndex = new globalThis.Map(
    projectNumberingCurrentProjectAssets(projectId).map((asset, index) => [projectNumberingAssetKey(asset), index]),
  )

  return (assets || [])
    .filter((asset) => Number(assetProjectId(asset)) === projectId && isValidMapAsset(asset))
    .sort((left, right) => {
      const leftIndex = orderIndex.get(projectNumberingAssetKey(left)) ?? Number.MAX_SAFE_INTEGER
      const rightIndex = orderIndex.get(projectNumberingAssetKey(right)) ?? Number.MAX_SAFE_INTEGER
      if (leftIndex !== rightIndex) {
        return leftIndex - rightIndex
      }

      return assetFilename(left).localeCompare(assetFilename(right), 'zh-CN', {
        numeric: true,
        sensitivity: 'base',
      })
    })
}

function handleProjectNumberingManualMapClick(event) {
  if (!projectNumberingManualActive.value || !mapInstance) {
    return false
  }

  let hitAssets = []
  mapInstance.forEachFeatureAtPixel(event.pixel, (feature) => {
    const assets = clusteredFeatureAssets(feature)
    if (assets.length > 0) {
      hitAssets = assets
      return true
    }
    return false
  })

  const candidates = projectNumberingManualCandidateAssetsFromClickAssets(hitAssets)
  if (candidates.length === 0) {
    projectNumberingMessage.value = '请点击当前项目的 GPS 点位进行编号。'
    return true
  }

  const existingKeys = projectNumberingManualOrderSet()
  const targetAsset = candidates.find((asset) => !existingKeys.has(projectNumberingAssetKey(asset)))
  if (!targetAsset) {
    projectNumberingMessage.value = '该点位已经编号，如需修改请先撤销上一个或全部清空。'
    return true
  }

  const targetKey = projectNumberingAssetKey(targetAsset)
  projectNumberingManualOrder.value = [...projectNumberingManualOrder.value, targetKey]
  projectNumberingManualConfirmPending.value = false
  const newNumber = projectNumberingManualSequenceNumber(projectNumberingManualOrder.value.length - 1)
  projectNumberingMessage.value = `${assetFilename(targetAsset)} 已编号为 ${newNumber}。`
  refreshProjectNumberingMapLabels()
  return true
}

function projectNumberingRoadEditingProjectKey() {
  return projectNumberingKey(projectNumberingRoadEditingProjectId.value)
}

function isProjectNumberingRoadEditingActiveForProject(projectId = projectNumberingSelectedProjectId.value) {
  const activeKey = projectNumberingRoadEditingProjectKey()
  const projectKey = projectNumberingKey(projectId)
  return projectNumberingRoadEditingActive.value && activeKey && activeKey === projectKey
}

function stopProjectNumberingRoadPick() {
  projectNumberingRoadPickMode.value = null
}

function startProjectNumberingRoadEditing() {
  const projectId = Number(projectNumberingSelectedProjectId.value)
  if (!projectId) {
    return false
  }

  projectNumberingRoadEditingActive.value = true
  projectNumberingRoadEditingProjectId.value = projectId
  return true
}

function stopProjectNumberingRoadEditing(options = {}) {
  const refresh = options.refresh !== false
  projectNumberingRoadPickMode.value = null
  projectNumberingRoadEditingActive.value = false
  projectNumberingRoadEditingProjectId.value = null
  updateProjectNumberingRoadOverlay()
  if (refresh) {
    refreshProjectNumberingMapLabels()
  }
}

function startProjectNumberingRoadPick(mode) {
  const key = projectNumberingKey(projectNumberingSelectedProjectId.value)
  if (!key) {
    projectNumberingMessage.value = '请先选择一个项目。'
    return
  }

  if (projectNumberingDraft.value.mode !== 'road') {
    projectNumberingDraft.value = {
      ...projectNumberingDraft.value,
      mode: 'road',
    }
  }

  stopProjectNumberingManualSession({ refresh: false })
  startProjectNumberingRoadEditing()
  projectNumberingRoadPickMode.value = mode === 'end' ? 'end' : mode === 'waypoint' ? 'waypoint' : 'start'
  if (projectNumberingRoadPickMode.value === 'waypoint') {
    projectNumberingMessage.value = '请在地图上点击任意位置添加道路拐点。'
    refreshProjectNumberingMapLabels()
    return
  }
  projectNumberingMessage.value = projectNumberingRoadPickMode.value === 'start'
    ? '请在地图上点击当前项目点位作为起点。'
    : '请在地图上点击当前项目另一个点位作为终点。'
  refreshProjectNumberingMapLabels()
}

function clearProjectNumberingRoadSelection() {
  startProjectNumberingRoadEditing()
  projectNumberingDraft.value = {
    ...projectNumberingDraft.value,
    roadStartId: '',
    roadEndId: '',
    roadWaypoints: [],
  }
  stopProjectNumberingRoadPick()
  projectNumberingMessage.value = '已清除当前项目起终点。'
  updateProjectNumberingRoadOverlay()
  refreshProjectNumberingMapLabels()
}

function undoProjectNumberingRoadWaypoint() {
  const waypoints = normalizeProjectNumberingWaypoints(projectNumberingDraft.value.roadWaypoints)
  if (waypoints.length === 0) {
    projectNumberingMessage.value = '暂无可撤销拐点。'
    return
  }

  startProjectNumberingRoadEditing()
  projectNumberingDraft.value = {
    ...projectNumberingDraft.value,
    roadWaypoints: waypoints.slice(0, -1),
  }
  stopProjectNumberingRoadPick()
  projectNumberingMessage.value = '已撤销最后一个道路拐点。'
  updateProjectNumberingRoadOverlay()
  refreshProjectNumberingMapLabels()
}

function projectNumberingRoadCandidateAssetsFromClickAssets(assets = []) {
  const projectId = Number(projectNumberingSelectedProjectId.value)
  if (!projectId) {
    return []
  }

  const orderIndex = new globalThis.Map(
    projectNumberingCurrentProjectAssets(projectId).map((asset, index) => [projectNumberingAssetKey(asset), index]),
  )

  return (assets || [])
    .filter((asset) => Number(assetProjectId(asset)) === projectId && isValidMapAsset(asset))
    .sort((left, right) => {
      const leftIndex = orderIndex.get(projectNumberingAssetKey(left)) ?? Number.MAX_SAFE_INTEGER
      const rightIndex = orderIndex.get(projectNumberingAssetKey(right)) ?? Number.MAX_SAFE_INTEGER
      if (leftIndex !== rightIndex) {
        return leftIndex - rightIndex
      }

      return assetFilename(left).localeCompare(assetFilename(right), 'zh-CN', {
        numeric: true,
        sensitivity: 'base',
      })
    })
}

function handleProjectNumberingRoadMapClick(event) {
  if (!projectNumberingRoadPickMode.value || !mapInstance) {
    return false
  }

  if (projectNumberingRoadPickMode.value === 'waypoint') {
    const lonLat = toLonLat(event.coordinate)
    const longitude = Number(lonLat?.[0])
    const latitude = Number(lonLat?.[1])
    if (!Number.isFinite(longitude) || !Number.isFinite(latitude)) {
      projectNumberingMessage.value = '无法读取拐点坐标，请重新点击地图。'
      return true
    }

    startProjectNumberingRoadEditing()
    const waypoints = normalizeProjectNumberingWaypoints(projectNumberingDraft.value.roadWaypoints)
    projectNumberingDraft.value = {
      ...projectNumberingDraft.value,
      roadWaypoints: [...waypoints, { longitude, latitude }],
    }
    stopProjectNumberingRoadPick()
    projectNumberingMessage.value = `已添加拐点 ${waypoints.length + 1}。`
    updateProjectNumberingRoadOverlay()
    refreshProjectNumberingMapLabels()
    return true
  }

  let hitAssets = []
  mapInstance.forEachFeatureAtPixel(event.pixel, (feature) => {
    const assets = clusteredFeatureAssets(feature)
    if (assets.length > 0) {
      hitAssets = assets
      return true
    }
    return false
  })

  const candidates = projectNumberingRoadCandidateAssetsFromClickAssets(hitAssets)
  if (candidates.length === 0) {
    projectNumberingMessage.value = '请点击当前项目的 GPS 点位选择起点或终点。'
    return true
  }

  const targetAsset = candidates[0]
  const targetKey = projectNumberingAssetKey(targetAsset)
  if (!targetKey) {
    projectNumberingMessage.value = '该点位缺少稳定标识，不能作为起终点。'
    return true
  }

  if (projectNumberingRoadPickMode.value === 'start') {
    if (targetKey === projectNumberingDraft.value.roadEndId) {
      projectNumberingMessage.value = '起点和终点不能相同。'
      return true
    }
    projectNumberingDraft.value = {
      ...projectNumberingDraft.value,
      roadStartId: targetKey,
    }
    projectNumberingMessage.value = `已选择起点：${assetFilename(targetAsset)}。`
  } else {
    if (targetKey === projectNumberingDraft.value.roadStartId) {
      projectNumberingMessage.value = '起点和终点不能相同。'
      return true
    }
    projectNumberingDraft.value = {
      ...projectNumberingDraft.value,
      roadEndId: targetKey,
    }
    projectNumberingMessage.value = `已选择终点：${assetFilename(targetAsset)}。`
  }

  stopProjectNumberingRoadPick()
  updateProjectNumberingRoadOverlay()
  refreshProjectNumberingMapLabels()
  return true
}

function refreshProjectNumberingMapLabels() {
  markerCountStyleCache.clear()
  updateMapMarkers(false)
  refreshMarkerLabelAvoidanceLayout()
}

function projectNumberingNumberStatusForAsset(asset) {
  const projectKey = projectNumberingKey(assetProjectId(asset))
  const assetKey = projectNumberingAssetKey(asset)
  if (!projectKey || !assetKey) {
    return {
      number: '',
      suppressOriginal: false,
      manualState: '',
    }
  }

  if (isProjectNumberingManualActiveForProject(assetProjectId(asset))) {
    const manualNumber = projectNumberingManualNumberForAsset(asset)
    return {
      number: manualNumber,
      suppressOriginal: true,
      manualState: manualNumber ? 'manual-numbered' : 'manual-unnumbered',
    }
  }

  if (isProjectNumberingRoadEditingActiveForProject(assetProjectId(asset))) {
    return {
      number: '',
      suppressOriginal: true,
      manualState: '',
    }
  }

  const settings = projectNumberingSettings.value?.[projectKey]
  const number = String(settings?.numberMap?.[assetKey] || '').trim()
  if (settings?.mode === 'manual') {
    return {
      number,
      suppressOriginal: true,
      manualState: number ? '' : 'manual-unnumbered',
    }
  }

  if (settings?.mode === 'road') {
    return {
      number,
      suppressOriginal: true,
      manualState: '',
    }
  }

  return {
    number,
    suppressOriginal: false,
    manualState: '',
  }
}

function projectNumberingNumberForAsset(asset) {
  return projectNumberingNumberStatusForAsset(asset).number
}

function projectNumberingManualStateForAssets(assets = []) {
  const states = assets
    .map((asset) => projectNumberingNumberStatusForAsset(asset).manualState)
    .filter(Boolean)
  if (states.length === 0) {
    return ''
  }

  return states.some((state) => state === 'manual-numbered') ? 'manual-numbered' : 'manual-unnumbered'
}

function saveProjectNumberingDraft(options = {}) {
  const key = projectNumberingKey(projectNumberingSelectedProjectId.value)
  if (!key) {
    projectNumberingMessage.value = '暂无可保存的项目。'
    return
  }

  const normalizedDraft = normalizeProjectNumberingSettings(projectNumberingDraft.value)
  let numberMap = {}
  let manualOrder = []
  let numberingResult = null
  if (normalizedDraft.mode === 'direction') {
    numberingResult = buildProjectNumberingRows(projectNumberingSelectedProjectId.value, normalizedDraft)
    numberMap = numberingResult.numberMap
    if (numberingResult.rows.length === 0) {
      projectNumberingMessage.value = '当前项目没有可编号的 GPS 点位。'
      return
    }
  } else if (normalizedDraft.mode === 'manual') {
    numberingResult = buildManualProjectNumberingRows(projectNumberingSelectedProjectId.value, normalizedDraft)
    numberMap = numberingResult.numberMap
    manualOrder = numberingResult.manualOrder
    if (numberingResult.total === 0) {
      projectNumberingMessage.value = '当前项目没有可编号的 GPS 点位。'
      return
    }
    if (numberingResult.unnumberedCount > 0 && options.allowPartialManual !== true) {
      projectNumberingManualConfirmPending.value = true
      projectNumberingMessage.value = `当前还有 ${numberingResult.unnumberedCount} 个点位未编号。继续应用后，未编号点位将保持无编号状态。`
      return
    }
  } else if (normalizedDraft.mode === 'road') {
    numberingResult = buildRoadProjectNumberingRows(projectNumberingSelectedProjectId.value, normalizedDraft)
    numberMap = numberingResult.numberMap
    if (numberingResult.error || numberingResult.rows.length === 0) {
      projectNumberingMessage.value = numberingResult.error || '当前项目没有可编号的 GPS 点位。'
      return
    }
  }

  const nextSettings = {
    ...loadProjectNumberingSettings(),
    [key]: {
      ...normalizedDraft,
      numberMap,
      manualOrder,
      roadStartId: normalizedDraft.roadStartId,
      roadEndId: normalizedDraft.roadEndId,
      roadWaypoints: normalizedDraft.roadWaypoints,
      updatedAt: new Date().toISOString(),
    },
  }
  projectNumberingSettings.value = nextSettings
  saveProjectNumberingSettings(nextSettings)
  projectNumberingDraft.value = {
    ...projectNumberingSettingsForProject(projectNumberingSelectedProjectId.value),
  }
  projectNumberingMessage.value = normalizedDraft.mode === 'direction'
    ? '已应用当前项目方向编号。'
    : normalizedDraft.mode === 'manual'
      ? '已应用当前项目手工点击编号。'
      : normalizedDraft.mode === 'road'
        ? '已应用当前项目道路方向编号。'
        : '当前项目点位编号设置草稿已保存到本机浏览器。'
  if (normalizedDraft.mode === 'manual') {
    stopProjectNumberingManualSession({ refresh: false })
  }
  if (normalizedDraft.mode === 'road') {
    stopProjectNumberingRoadEditing({ refresh: false })
  }
  refreshProjectNumberingMapLabels()
  updateProjectNumberingRoadOverlay()
}

function resetCurrentProjectNumberingDraft() {
  const key = projectNumberingKey(projectNumberingSelectedProjectId.value)
  if (!key) {
    projectNumberingMessage.value = '暂无可恢复的项目。'
    return
  }

  const nextSettings = { ...loadProjectNumberingSettings() }
  delete nextSettings[key]
  projectNumberingSettings.value = nextSettings
  saveProjectNumberingSettings(nextSettings)
  projectNumberingDraft.value = {
    ...defaultProjectNumberingSettings(),
  }
  stopProjectNumberingManualSession({ refresh: false })
  stopProjectNumberingRoadEditing({ refresh: false })
  projectNumberingMessage.value = '已恢复当前项目原始编号设置草稿。'
  refreshProjectNumberingMapLabels()
  updateProjectNumberingRoadOverlay()
}

function showProjectNumberingPlaceholder(message) {
  projectNumberingMessage.value = message
}

const projectNumberingProjectOptions = computed(() => photoProjectOptions.value)

const projectNumberingProject = computed(() => {
  const selectedId = Number(projectNumberingSelectedProjectId.value)
  return projectNumberingProjectOptions.value.find((project) => Number(project.id) === selectedId) || null
})

const projectNumberingPhotoCountText = computed(() => {
  return projectNumberingProject.value ? `${projectPhotoCount(projectNumberingProject.value)} 张` : '暂无项目'
})

const projectNumberingGpsCountText = computed(() => {
  const projectId = Number(projectNumberingSelectedProjectId.value)
  if (!projectId) {
    return '--'
  }

  const projectMapAssets = mapAssets.value.filter((asset) => Number(assetProjectId(asset)) === projectId)
  if (projectMapAssets.length === 0) {
    return '--'
  }

  return `${projectMapAssets.filter((asset) => isValidMapAsset(asset)).length} 张`
})

const projectNumberingCurrentModeText = computed(() => {
  return projectNumberingModeOptions.find((option) => option.value === projectNumberingDraft.value.mode)?.label || '保持当前编号'
})

const projectNumberingExampleNumbers = computed(() => {
  const startNumber = Math.max(1, Math.floor(Number(projectNumberingDraft.value.startNumber || 1)))
  const digits = projectNumberingDigitOptions.includes(Number(projectNumberingDraft.value.digits))
    ? Number(projectNumberingDraft.value.digits)
    : 3

  return [0, 1, 2].map((step) => String(startNumber + step).padStart(digits, '0')).join('、')
})

const projectNumberingManualProgressText = computed(() => {
  const total = projectNumberingCurrentProjectAssets(projectNumberingSelectedProjectId.value).length
  const count = isProjectNumberingManualActiveForProject(projectNumberingSelectedProjectId.value)
    ? projectNumberingManualOrder.value.length
    : normalizeProjectNumberingOrder(projectNumberingDraft.value.manualOrder).length

  return `已编号：${Math.min(count, total)} / ${total}`
})

const projectNumberingRoadStartText = computed(() => {
  return projectNumberingRoadAssetText(projectNumberingDraft.value.roadStartId, '未选择起点')
})

const projectNumberingRoadEndText = computed(() => {
  return projectNumberingRoadAssetText(projectNumberingDraft.value.roadEndId, '未选择终点')
})

const projectNumberingRoadWaypointCountText = computed(() => {
  const count = normalizeProjectNumberingWaypoints(projectNumberingDraft.value.roadWaypoints).length
  return count > 0 ? `${count} 个拐点` : '未添加拐点'
})

const projectNumberingRoadPathText = computed(() => {
  const draft = normalizeProjectNumberingSettings(projectNumberingDraft.value)
  const parts = []
  if (draft.roadStartId) {
    parts.push(`起点：${projectNumberingRoadAssetText(draft.roadStartId, '未选择')}`)
  }
  draft.roadWaypoints.forEach((waypoint, index) => {
    parts.push(projectNumberingRoadWaypointText(waypoint, index))
  })
  if (draft.roadEndId) {
    parts.push(`终点：${projectNumberingRoadAssetText(draft.roadEndId, '未选择')}`)
  }

  return parts.length > 0 ? parts.join(' → ') : '尚未设置道路路径'
})

const projectNumberingRoadStatusText = computed(() => {
  const total = projectNumberingCurrentProjectAssets(projectNumberingSelectedProjectId.value).length
  if (!projectNumberingProject.value) {
    return '暂无可设置项目。'
  }
  if (total < 2) {
    return '当前项目点位不足，无法沿道路方向编号。'
  }
  if (!projectNumberingDraft.value.roadStartId && !projectNumberingDraft.value.roadEndId) {
    return `可参与排序点位：${total} 个。请先选择起点和终点。`
  }
  if (!projectNumberingDraft.value.roadStartId) {
    return `可参与排序点位：${total} 个。请继续选择起点。`
  }
  if (!projectNumberingDraft.value.roadEndId) {
    return `可参与排序点位：${total} 个。请继续选择终点。`
  }
  if (projectNumberingDraft.value.roadStartId === projectNumberingDraft.value.roadEndId) {
    return '起点和终点不能相同。'
  }
  return `可参与排序点位：${total} 个。已选择起点和终点，可预览或应用编号。`
})

function photoProjectOptionLabel(project) {
  const name = project?.name || `项目 ${project?.id || '-'}`
  const code = project?.code || project?.project_code || ''
  return code ? `${name}（${code}）` : name
}

const selectedPhotoProjectLabel = computed(() => {
  const selectedId = Number(selectedPhotoProjectId.value)
  const selectedProject = photoProjectOptions.value.find((project) => Number(project.id) === selectedId)
  return selectedProject ? photoProjectOptionLabel(selectedProject) : '暂无项目，请先创建项目'
})

const assetMoveTargetProjectOptions = computed(() => photoProjectOptions.value)

const assetMoveCurrentProjectName = computed(() => assetProjectName(assetMoveTarget.value))

function syncSelectedPhotoProject() {
  const projectIds = new Set(photoProjectOptions.value.map((project) => Number(project.id)))
  const selectedId = Number(selectedPhotoProjectId.value)

  if (selectedId && projectIds.has(selectedId)) {
    selectedPhotoProjectId.value = selectedId
    return selectedId
  }

  const fallbackId = photoProjectOptions.value[0]?.id ?? null
  selectedPhotoProjectId.value = fallbackId
  return fallbackId
}

function syncHighlightProjectFromPhotoSelection(projectId = selectedPhotoProjectId.value) {
  const targetId = Number(projectId)
  if (!targetId) {
    return
  }

  const project = projects.value.find((item) => Number(item.id) === targetId)
  if (project) {
    currentProject.value = project
    refreshMarkerStyles()
  }
}

function clearPhotoProjectSelection(message = '请先选择项目后查看照片。') {
  selectedPhotoProjectId.value = null
  assets.value = []
  selectAsset(null)
  uploadMessage.value = message
}

function addProjectOperationLog(type, message) {
  const text = String(message || '').trim()

  if (!text) {
    return
  }

  projectMessage.value = text
  projectOperationLogs.value = [
    {
      id: `${Date.now()}-${Math.random().toString(36).slice(2)}`,
      time: new Date().toISOString(),
      type,
      message: text,
    },
    ...projectOperationLogs.value,
  ].slice(0, 80)
}

function openProjectLogDialog() {
  projectCreateDialogOpen.value = false
  projectLogOpen.value = true
}

function closeProjectLogDialog() {
  projectLogOpen.value = false
}

function clearProjectOperationLogs() {
  projectOperationLogs.value = []
}

function projectNameById(projectId, fallback = '未知项目') {
  const numericId = Number(projectId)
  return projects.value.find((project) => Number(project.id) === numericId)?.name || fallback
}

function normalizeAssetOperationRecord(record) {
  if (!record || typeof record !== 'object') {
    return null
  }

  const id = String(record.id || `${Date.now()}-${Math.random().toString(36).slice(2)}`)
  const time = record.time || new Date().toISOString()
  const type = String(record.type || '').trim()
  const filename = String(record.filename || '').trim()
  const projectName = String(record.projectName || '').trim()
  const description = String(record.description || '').trim()

  if (!type || !description) {
    return null
  }

  return {
    id,
    time,
    type,
    filename,
    projectName,
    description,
    extra: record.extra ? String(record.extra) : '',
  }
}

function loadAssetOperationRecords() {
  try {
    const raw = window.localStorage.getItem(ASSET_OPERATION_RECORDS_STORAGE_KEY)
    const parsed = raw ? JSON.parse(raw) : []
    assetOperationRecords.value = Array.isArray(parsed)
      ? parsed
        .map((record) => normalizeAssetOperationRecord(record))
        .filter(Boolean)
        .slice(0, ASSET_OPERATION_RECORD_LIMIT)
      : []
  } catch {
    assetOperationRecords.value = []
  }
}

function saveAssetOperationRecords() {
  try {
    window.localStorage.setItem(
      ASSET_OPERATION_RECORDS_STORAGE_KEY,
      JSON.stringify(assetOperationRecords.value.slice(0, ASSET_OPERATION_RECORD_LIMIT)),
    )
  } catch {
    // localStorage may be unavailable or full; do not block photo operations.
  }
}

function addAssetOperationRecord(payload) {
  const record = normalizeAssetOperationRecord({
    ...payload,
    id: `${Date.now()}-${Math.random().toString(36).slice(2)}`,
    time: new Date().toISOString(),
  })

  if (!record) {
    return
  }

  assetOperationRecords.value = [
    record,
    ...assetOperationRecords.value,
  ].slice(0, ASSET_OPERATION_RECORD_LIMIT)
  saveAssetOperationRecords()
}

function openAssetOperationLogDialog() {
  assetOperationLogOpen.value = true
}

function closeAssetOperationLogDialog() {
  assetOperationLogOpen.value = false
  assetOperationClearDialogOpen.value = false
}

function openAssetOperationClearDialog() {
  assetOperationClearDialogOpen.value = true
}

function closeAssetOperationClearDialog() {
  assetOperationClearDialogOpen.value = false
}

function clearAssetOperationRecords() {
  assetOperationRecords.value = []
  saveAssetOperationRecords()
  closeAssetOperationClearDialog()
}

const assetStats = computed(() => {
  const total = assets.value.length
  const gps = assets.value.filter((item) => itemHasGps(item)).length
  const noGps = total - gps
  const processed = assets.value.filter((item) => assetProcessed(item)).length
  const pending = total - processed

  return {
    total,
    gps,
    noGps,
    processed,
    pending,
  }
})

const currentPhotoPrintSelectionSummary = computed(() => {
  return projectPrintSelectionSummary(selectedPhotoProjectId.value, assets.value)
})

function toggleCurrentAssetPrintSelected(asset) {
  toggleAssetPrintSelected(asset, selectedPhotoProjectId.value || assetProjectId(asset))
}

function selectAllCurrentProjectPrintAssets() {
  selectAllProjectPrintAssets(selectedPhotoProjectId.value, assets.value)
}



const mapPointStats = computed(() => {
  const selectedMapAssets = mapDisplayAssets(mapAssets.value)
  const valid = selectedMapAssets.filter((item) => isValidMapAsset(item)).length

  return {
    total: selectedMapAssets.length,
    valid,
    invalid: selectedMapAssets.length - valid,
  }
})

const sidebarStyle = computed(() => ({
  width: sidebarMaximized.value ? '100vw' : `${sidebarWidth.value}px`,
  maxWidth: sidebarMaximized.value ? '100vw' : 'none',
}))

const rightPanelStyle = computed(() => ({
  left: '0px',
}))

const assetRemarkDialogStyle = computed(() => {
  const position = remarkDialogPosition.value || getDefaultRemarkDialogPosition()
  const top = Math.round(position.top)

  return {
    left: `${Math.round(position.left)}px`,
    top: `${top}px`,
    transform: 'none',
    maxHeight: `calc(100vh - ${top + 16}px)`,
  }
})

function getRemarkDialogSize() {
  const rect = assetRemarkDialogRef.value?.getBoundingClientRect()
  const viewportWidth = window.innerWidth || 1024

  return {
    width: rect?.width || Math.min(REMARK_DIALOG_DEFAULT_WIDTH, Math.max(1, viewportWidth - 32)),
    height: rect?.height || 360,
  }
}

function clampRemarkDialogPosition(position, size = getRemarkDialogSize()) {
  const viewportWidth = window.innerWidth || 1024
  const viewportHeight = window.innerHeight || 760
  const width = Math.min(size.width || REMARK_DIALOG_DEFAULT_WIDTH, Math.max(1, viewportWidth - REMARK_DIALOG_MARGIN * 2))
  const availableHeight = Math.max(120, viewportHeight - REMARK_DIALOG_MIN_TOP - REMARK_DIALOG_MARGIN)
  const height = Math.min(size.height || 360, availableHeight)
  const maxLeft = Math.max(REMARK_DIALOG_MARGIN, viewportWidth - width - REMARK_DIALOG_MARGIN)
  const maxTop = Math.max(REMARK_DIALOG_MIN_TOP, viewportHeight - height - REMARK_DIALOG_MARGIN)

  return {
    left: Math.min(Math.max(position.left, REMARK_DIALOG_MARGIN), maxLeft),
    top: Math.min(Math.max(position.top, REMARK_DIALOG_MIN_TOP), maxTop),
  }
}

function getDefaultRemarkDialogPosition(size = getRemarkDialogSize()) {
  const viewportWidth = window.innerWidth || 1024
  const viewportHeight = window.innerHeight || 760
  const dialogWidth = Math.min(size.width || REMARK_DIALOG_DEFAULT_WIDTH, Math.max(1, viewportWidth - 32))
  const gap = 16
  const dockedLeft = sidebarWidth.value + gap
  const canDockBesideSidebar = sidebarOpen.value
    && !sidebarMaximized.value
    && viewportWidth >= dockedLeft + dialogWidth + gap
  const left = canDockBesideSidebar ? dockedLeft : Math.max(REMARK_DIALOG_MARGIN, (viewportWidth - dialogWidth) / 2)
  const top = viewportHeight < 680 ? 96 : 260

  return clampRemarkDialogPosition({ left, top }, size)
}

function isRemarkDialogPositionInViewport(position, size = getRemarkDialogSize()) {
  if (!position) {
    return false
  }

  const viewportWidth = window.innerWidth || 1024
  const viewportHeight = window.innerHeight || 760
  const width = Math.min(size.width || REMARK_DIALOG_DEFAULT_WIDTH, Math.max(1, viewportWidth - REMARK_DIALOG_MARGIN * 2))
  const availableHeight = Math.max(120, viewportHeight - REMARK_DIALOG_MIN_TOP - REMARK_DIALOG_MARGIN)
  const height = Math.min(size.height || 360, availableHeight)

  return position.left >= REMARK_DIALOG_MARGIN
    && position.top >= REMARK_DIALOG_MIN_TOP
    && position.left + width <= viewportWidth - REMARK_DIALOG_MARGIN
    && position.top + height <= viewportHeight - REMARK_DIALOG_MARGIN
}

function readStoredRemarkDialogPosition() {
  try {
    const rawValue = window.localStorage.getItem(REMARK_DIALOG_STORAGE_KEY)
    if (!rawValue) {
      return null
    }

    const parsed = JSON.parse(rawValue)
    if (typeof parsed?.left !== 'number' || typeof parsed?.top !== 'number') {
      return null
    }

    return {
      left: parsed.left,
      top: parsed.top,
    }
  } catch {
    return null
  }
}

function saveRemarkDialogPosition(position = remarkDialogPosition.value) {
  if (!position) {
    return
  }

  try {
    const clamped = clampRemarkDialogPosition(position)
    window.localStorage.setItem(REMARK_DIALOG_STORAGE_KEY, JSON.stringify({
      left: Math.round(clamped.left),
      top: Math.round(clamped.top),
    }))
    remarkDialogPosition.value = clamped
  } catch {
    // localStorage may be unavailable in private or restricted browser contexts.
  }
}

function prepareRemarkDialogPosition() {
  const size = getRemarkDialogSize()
  const storedPosition = readStoredRemarkDialogPosition()
  remarkDialogPosition.value = isRemarkDialogPositionInViewport(storedPosition, size)
    ? clampRemarkDialogPosition(storedPosition, size)
    : getDefaultRemarkDialogPosition(size)
}

function handleRemarkDialogDragMove(event) {
  if (!remarkDialogDragging.value || !remarkDialogDragState) {
    return
  }

  const nextPosition = {
    left: remarkDialogDragState.startLeft + event.clientX - remarkDialogDragState.startX,
    top: remarkDialogDragState.startTop + event.clientY - remarkDialogDragState.startY,
  }
  remarkDialogPosition.value = clampRemarkDialogPosition(nextPosition, {
    width: remarkDialogDragState.width,
    height: remarkDialogDragState.height,
  })
}

function stopRemarkDialogDrag() {
  if (!remarkDialogDragging.value) {
    return
  }

  remarkDialogDragging.value = false
  remarkDialogDragState = null
  window.removeEventListener('pointermove', handleRemarkDialogDragMove)
  window.removeEventListener('pointerup', stopRemarkDialogDrag)
  window.removeEventListener('pointercancel', stopRemarkDialogDrag)
  saveRemarkDialogPosition()
}

function startRemarkDialogDrag(event) {
  if (event.button !== undefined && event.button !== 0) {
    return
  }

  const rect = assetRemarkDialogRef.value?.getBoundingClientRect()
  if (!rect) {
    return
  }

  event.preventDefault()
  event.stopPropagation()
  remarkDialogDragging.value = true
  remarkDialogDragState = {
    startX: event.clientX,
    startY: event.clientY,
    startLeft: rect.left,
    startTop: rect.top,
    width: rect.width,
    height: rect.height,
  }
  remarkDialogPosition.value = clampRemarkDialogPosition({
    left: rect.left,
    top: rect.top,
  }, {
    width: rect.width,
    height: rect.height,
  })
  window.addEventListener('pointermove', handleRemarkDialogDragMove)
  window.addEventListener('pointerup', stopRemarkDialogDrag)
  window.addEventListener('pointercancel', stopRemarkDialogDrag)
}

const mapGroupStats = computed(() => {
  const groups = buildMapAssetGroups(mapDisplayAssets(mapAssets.value))

  return {
    groups: groups.length,
    overlapGroups: groups.filter((group) => group.assets.length > 1).length,
  }
})

function groupAssetsByProject(assetList = []) {
  const groups = new globalThis.Map()
  const currentIds = currentMapProjectIds()
  const collator = new Intl.Collator('zh-CN', {
    numeric: true,
    sensitivity: 'base',
  })

  for (const asset of assetList || []) {
    const projectId = assetProjectId(asset)
    const key = projectId || `unknown-${asset?.project_name || asset?.display_project_name || 'project'}`
    const projectName = assetProjectName(asset)

    if (!groups.has(key)) {
      groups.set(key, {
        key,
        projectId,
        projectName,
        isCurrent: Boolean(projectId && currentIds.has(projectId)),
        assets: [],
      })
    }

    groups.get(key).assets.push(asset)
  }

  return Array.from(groups.values())
    .map((group) => ({
      ...group,
      assets: sortAssets(group.assets),
    }))
    .sort((left, right) => {
      if (left.isCurrent !== right.isCurrent) {
        return left.isCurrent ? -1 : 1
      }

      return collator.compare(left.projectName || '', right.projectName || '')
    })
}

const mapPointGroupProjectGroups = computed(() => groupAssetsByProject(mapPointGroupAssets.value))

const hasCurrentMapPointGroupProject = computed(() => {
  return mapPointGroupProjectGroups.value.some((group) => group.isCurrent)
})

const mapPointGroupSummaryText = computed(() => {
  const total = mapPointGroupAssets.value.length
  const groups = mapPointGroupProjectGroups.value

  if (groups.length === 1) {
    return `当前位置共有 ${total} 张照片，全部属于：${groups[0].projectName}。`
  }

  return `当前位置共有 ${total} 张照片，涉及 ${groups.length} 个项目。`
})

function mapPointGroupStatText(group) {
  const countText = `${group.assets.length} 张`

  if (!hasCurrentMapPointGroupProject.value) {
    return `${group.projectName} ${countText}`
  }

  return `${group.isCurrent ? '当前项目' : '其他项目'}：${group.projectName} ${countText}`
}

const visibleClusterStats = ref({
  clusters: 0,
  clusterGroups: 0,
})

function updateVisibleClusterStats() {
  if (!mapMarkerSource) {
    visibleClusterStats.value = {
      clusters: 0,
      clusterGroups: 0,
    }
    return
  }

  const clusterFeatures = mapMarkerSource.getFeatures()
  visibleClusterStats.value = {
    clusters: clusterFeatures.length,
    clusterGroups: clusterFeatures.filter((feature) => {
      return clusteredFeatureAssets(feature).length > 1
    }).length,
  }
}

const noGpsAssets = computed(() => {
  return assets.value.filter((item) => !itemHasGps(item))
})

const gpsAssets = computed(() => {
  return assets.value.filter((item) => itemHasGps(item))
})

const filteredAssets = computed(() => {
  let source = assets.value

  if (assetFilter.value === 'gps') {
    source = gpsAssets.value
  } else if (assetFilter.value === 'no_gps') {
    source = noGpsAssets.value
  } else if (assetFilter.value === 'processed') {
    source = assets.value.filter((item) => assetProcessed(item))
  } else if (assetFilter.value === 'pending') {
    source = assets.value.filter((item) => !assetProcessed(item))
  }

  return sortAssets(source)
})

const previewAssetIndex = computed(() => {
  if (!previewAsset.value?.id) {
    return -1
  }

  return filteredAssets.value.findIndex((asset) => String(asset.id) === String(previewAsset.value.id))
})

const canPreviewPrevious = computed(() => previewAssetIndex.value > 0)
const canPreviewNext = computed(() => {
  return previewAssetIndex.value >= 0 && previewAssetIndex.value < filteredAssets.value.length - 1
})

function firstValidTimestamp(item, fields) {
  for (const field of fields) {
    const value = item?.[field]
    if (!value) {
      continue
    }

    const timestamp = new Date(value).getTime()
    if (Number.isFinite(timestamp)) {
      return timestamp
    }
  }

  return null
}

function compareNullableNumber(leftValue, rightValue, direction = 'asc') {
  const leftMissing = leftValue === null || leftValue === undefined
  const rightMissing = rightValue === null || rightValue === undefined

  if (leftMissing && rightMissing) {
    return 0
  }

  if (leftMissing) {
    return 1
  }

  if (rightMissing) {
    return -1
  }

  return direction === 'desc' ? rightValue - leftValue : leftValue - rightValue
}

function assetShotTimestamp(item) {
  return firstValidTimestamp(item, ['shot_at', 'taken_at', 'takenAt', 'captured_at', 'exif_time', 'photo_time', 'created_at', 'createdAt'])
}

function assetUploadTimestamp(item) {
  return firstValidTimestamp(item, ['created_at', 'createdAt'])
}

function sortAssets(items) {
  const collator = new Intl.Collator('zh-CN', {
    numeric: true,
    sensitivity: 'base',
  })

  return [...items].sort((left, right) => {
    switch (assetSortMode.value) {
      case 'shot_desc':
        return compareNullableNumber(assetShotTimestamp(left), assetShotTimestamp(right), 'desc')
      case 'upload_desc':
        return compareNullableNumber(assetUploadTimestamp(left), assetUploadTimestamp(right), 'desc')
      case 'upload_asc':
        return compareNullableNumber(assetUploadTimestamp(left), assetUploadTimestamp(right), 'asc')
      case 'filename_asc':
        return collator.compare(assetFilename(left), assetFilename(right))
      case 'filename_desc':
        return collator.compare(assetFilename(right), assetFilename(left))
      case 'gps_first':
        return Number(itemHasGps(right)) - Number(itemHasGps(left))
      case 'no_gps_first':
        return Number(itemHasGps(left)) - Number(itemHasGps(right))
      case 'shot_asc':
      default:
        return compareNullableNumber(assetShotTimestamp(left), assetShotTimestamp(right), 'asc')
    }
  })
}

const taskStats = computed(() => {
  const source = taskSummary.value?.by_status || {}

  return {
    total: taskSummary.value?.total ?? tasks.value.length,
    pending: source.pending ?? tasks.value.filter((task) => task.status === 'pending').length,
    processing: source.processing ?? tasks.value.filter((task) => task.status === 'processing').length,
    done: source.done ?? tasks.value.filter((task) => task.status === 'done').length,
    failed: source.failed ?? tasks.value.filter((task) => task.status === 'failed').length,
  }
})

const activeTaskCount = computed(() => {
  return Number(taskStats.value.pending || 0) + Number(taskStats.value.processing || 0)
})

const failedTasks = computed(() => {
  return tasks.value.filter((task) => task.status === 'failed' || Boolean(task.error_message))
})


function pointerMarkerSvgForColor(fillColor = '#2563eb') {
  return encodeURIComponent(`
<svg xmlns="http://www.w3.org/2000/svg" width="34" height="44" viewBox="0 0 34 44">
  <path d="M17 42C17 42 4 26.8 4 15.8C4 7.4 9.8 2 17 2C24.2 2 30 7.4 30 15.8C30 26.8 17 42 17 42Z" fill="${fillColor}" stroke="#ffffff" stroke-width="3"/>
  <circle cx="17" cy="15.8" r="5.4" fill="#ffffff"/>
</svg>
`)
}

const markerStyle = new Style({
  image: new Icon({
    src: `data:image/svg+xml;charset=UTF-8,${pointerMarkerSvgForColor('#2563eb')}`,
    anchor: [0.5, 1],
    anchorXUnits: 'fraction',
    anchorYUnits: 'fraction',
    scale: 0.95,
  }),
})

const selectedMarkerStyle = new Style({
  image: new Icon({
    src: `data:image/svg+xml;charset=UTF-8,${pointerMarkerSvgForColor('#2563eb')}`,
    anchor: [0.5, 1],
    anchorXUnits: 'fraction',
    anchorYUnits: 'fraction',
    scale: 1.08,
  }),
})

const manualGpsDraftStyle = new Style({
  image: new Icon({
    src: `data:image/svg+xml;charset=UTF-8,${pointerMarkerSvgForColor('#f97316')}`,
    anchor: [0.5, 1],
    anchorXUnits: 'fraction',
    anchorYUnits: 'fraction',
    scale: 1.18,
  }),
  text: new Text({
    text: '补点',
    font: '800 12px sans-serif',
    fill: new Fill({ color: '#c2410c' }),
    stroke: new Stroke({ color: '#ffffff', width: 3 }),
    offsetY: -48,
  }),
})

const manualGpsDraftDotStyle = new Style({
  image: new CircleStyle({
    radius: 7,
    fill: new Fill({ color: '#f97316' }),
    stroke: new Stroke({ color: '#ffffff', width: 3 }),
  }),
  text: new Text({
    text: '补点',
    font: '800 12px sans-serif',
    fill: new Fill({ color: '#c2410c' }),
    stroke: new Stroke({ color: '#ffffff', width: 3 }),
    offsetY: -22,
  }),
})

function manualGpsDraftStyleForCurrentMarkerShape() {
  return pointMarkerStyle.value === 'dot' ? manualGpsDraftDotStyle : manualGpsDraftStyle
}

const markerCountStyleCache = new globalThis.Map()

function markerCountLabel(count) {
  if (count > 99) {
    return '99+'
  }

  return String(count)
}

function paddedMarkerNumber(value) {
  const numeric = Number(value)
  if (!Number.isFinite(numeric)) {
    return String(value || '')
  }

  return String(Math.max(0, Math.trunc(numeric))).padStart(3, '0')
}

function markerLabelAssetKey(asset) {
  const id = asset?.id ?? asset?.asset_id
  if (id !== undefined && id !== null && id !== '') {
    return String(id)
  }

  const filename = assetFilename(asset)
  const coordinate = mapCoordinateKey(asset)
  return [filename, coordinate, asset?.created_at || asset?.createdAt || ''].filter(Boolean).join('@')
}

function markerLabelKeyForAssets(assetList = []) {
  const keys = (assetList || [])
    .map((asset) => markerLabelAssetKey(asset))
    .filter(Boolean)
    .sort((left, right) => left.localeCompare(right, 'zh-CN', {
      numeric: true,
      sensitivity: 'base',
    }))

  if (keys.length === 0) {
    return ''
  }

  return keys.length === 1 ? `asset:${keys[0]}` : `cluster:${keys.join('|')}`
}

function markerLabelManualOffsetForKey(labelKey) {
  if (!labelKey) {
    return null
  }

  const value = markerLabelManualOffsets.value?.[labelKey]
  const dx = Number(value?.dx)
  const dy = Number(value?.dy)
  if (!Number.isFinite(dx) || !Number.isFinite(dy)) {
    return null
  }

  return {
    dx,
    dy,
  }
}

function markerLabelAlignForOffset(offset) {
  const dx = Number(offset?.offsetX ?? offset?.dx ?? 0)
  if (dx < -6) {
    return 'right'
  }
  if (dx > 6) {
    return 'left'
  }
  return 'center'
}

function markerLabelPositionForOffset(offset) {
  const dx = Number(offset?.offsetX ?? offset?.dx ?? 0)
  const dy = Number(offset?.offsetY ?? offset?.dy ?? 0)
  if (Math.abs(dx) >= Math.abs(dy)) {
    return dx < 0 ? 'left' : 'right'
  }
  return dy < 0 ? 'top' : 'bottom'
}

function markerLabelIsEnabled() {
  return markerLabelOptions.value.enabled && markerLabelOptions.value.mode !== 'none'
}

function markerLabelTextSize() {
  switch (markerLabelOptions.value.size) {
    case 'small':
      return 11
    case 'large':
      return 14
    case 'medium':
    default:
      return 12
  }
}

function markerLabelLineLengthPx() {
  const value = Number(markerLabelLineOptions.value.lengthPx)
  return markerLabelLineLengthOptions.some((option) => option.value === value) ? value : 24
}

function markerLabelLineWidthPx() {
  const value = Number(markerLabelLineOptions.value.widthPx)
  return markerLabelLineWidthOptions.some((option) => option.value === value) ? value : 1.5
}

function markerLabelFeaturePosition(feature = null) {
  const value = feature?.get?.('marker_label_avoidance_position')
  return markerLabelPositionOptions.some((option) => option.value === value)
    ? value
    : markerLabelOptions.value.position
}

function markerLabelConnectorStartOffset(feature = null) {
  const markerShape = pointMarkerStyle.value === 'dot' ? 'dot' : 'pin'
  const position = markerLabelFeaturePosition(feature)

  if (markerShape === 'dot') {
    return { x: 0, y: 0 }
  }

  switch (position) {
    case 'top':
      return { x: 0, y: -38 }
    case 'bottom':
      return { x: 0, y: -8 }
    case 'left':
    case 'right':
    default:
      return { x: 0, y: -28 }
  }
}

function baseMarkerLabelOffset(position = markerLabelOptions.value.position) {
  const lineLength = markerLabelLineLengthPx()

  if (pointMarkerStyle.value === 'dot') {
    switch (position) {
      case 'left':
        return { offsetX: -(lineLength + 12), offsetY: 0, textAlign: 'right' }
      case 'top':
        return { offsetX: 0, offsetY: -(lineLength + 12), textAlign: 'center' }
      case 'bottom':
        return { offsetX: 0, offsetY: lineLength + 12, textAlign: 'center' }
      case 'right':
      default:
        return { offsetX: lineLength + 12, offsetY: 0, textAlign: 'left' }
    }
  }

  switch (position) {
    case 'left':
      return { offsetX: -(lineLength + 18), offsetY: -34, textAlign: 'right' }
    case 'top':
      return { offsetX: 0, offsetY: -(lineLength + 40), textAlign: 'center' }
    case 'bottom':
      return { offsetX: 0, offsetY: lineLength + 12, textAlign: 'center' }
    case 'right':
    default:
      return { offsetX: lineLength + 18, offsetY: -34, textAlign: 'left' }
  }
}

function markerLabelOffset(feature = null) {
  const avoidedOffset = feature?.get?.('marker_label_avoidance_offset')
  if (
    avoidedOffset &&
    Number.isFinite(Number(avoidedOffset.offsetX)) &&
    Number.isFinite(Number(avoidedOffset.offsetY))
  ) {
    return {
      offsetX: Number(avoidedOffset.offsetX),
      offsetY: Number(avoidedOffset.offsetY),
      textAlign: avoidedOffset.textAlign || 'center',
    }
  }

  return baseMarkerLabelOffset(markerLabelOptions.value.position)
}

function truncateMarkerLabel(text) {
  const value = String(text || '').trim()
  if (value.length <= 28) {
    return value
  }

  return `${value.slice(0, 27)}…`
}

function markerDateLabel(asset) {
  const value = asset?.shot_at || asset?.taken_at || asset?.takenAt || asset?.captured_at || asset?.exif_time || asset?.photo_time || asset?.created_at || asset?.createdAt
  return value ? formatDate(value) : ''
}

function markerRemarkLabel(asset) {
  const value = assetRemarkText(asset)
  return value === '-' ? '' : value
}

function markerProjectName(asset) {
  const name = assetProjectName(asset)
  return name && name !== '-' ? name : '未分项目'
}

function markerPointNumberForFeature(feature, fallback = 1) {
  const mapLabel = feature?.get('map_label')
  return paddedMarkerNumber(mapLabel || fallback)
}

function markerLabelItemsFromFeature(feature) {
  const items = feature?.get('marker_label_items')
  if (!Array.isArray(items) || items.length === 0) {
    return null
  }

  return items
    .map((item, index) => {
      const asset = item?.asset
      if (!asset) {
        return null
      }

      return {
        asset,
        sourceFeature: feature,
        pointNumber: item.pointNumber !== undefined ? item.pointNumber : markerPointNumberForFeature(feature, index + 1),
        projectSequenceNumber: item.projectSequenceNumber !== undefined ? item.projectSequenceNumber : paddedMarkerNumber(feature?.get('project_sequence_label') || index + 1),
        projectName: item.projectName || markerProjectName(asset),
        shotTimestamp: item.shotTimestamp ?? assetShotTimestamp(asset),
        uploadTimestamp: item.uploadTimestamp ?? assetUploadTimestamp(asset),
      }
    })
    .filter(Boolean)
}

function markerLabelForSingleAsset(asset, sourceFeature, fallbackIndex = 1) {
  if (!asset) {
    return ''
  }

  const labelItem = markerLabelItemsFromFeature(sourceFeature)?.[0]
  const pointNumber = labelItem && labelItem.pointNumber !== undefined
    ? labelItem.pointNumber
    : markerPointNumberForFeature(sourceFeature, fallbackIndex)
  const projectSequenceNumber = labelItem && labelItem.projectSequenceNumber !== undefined
    ? labelItem.projectSequenceNumber
    : paddedMarkerNumber(sourceFeature?.get('project_sequence_label') || fallbackIndex)
  const projectName = labelItem?.projectName || markerProjectName(asset)

  switch (markerLabelOptions.value.mode) {
    case 'point':
      return pointNumber
    case 'filename':
      return assetFilename(asset)
    case 'time':
      return markerDateLabel(asset)
    case 'project_sequence':
      return projectSequenceNumber ? `${projectName}${projectSequenceNumber}` : ''
    case 'remark':
      return markerRemarkLabel(asset)
    case 'project_point':
    default:
      return pointNumber ? `${projectName}${pointNumber}` : ''
  }
}

function markerSourceFeaturesForLabel(feature, clusteredFeatures) {
  if (Array.isArray(clusteredFeatures) && clusteredFeatures.length > 0) {
    return clusteredFeatures
  }

  return feature ? [feature] : []
}

function markerLabelItemsForCluster(feature, clusteredFeatures) {
  return markerSourceFeaturesForLabel(feature, clusteredFeatures)
    .flatMap((sourceFeature, index) => {
      const storedItems = markerLabelItemsFromFeature(sourceFeature)
      if (storedItems) {
        return storedItems
      }

      const assets = featureAssets(sourceFeature)
      return assets.map((asset) => {
        const numberStatus = projectNumberingNumberStatusForAsset(asset)
        return {
          asset,
          sourceFeature,
          pointNumber: numberStatus.number || (numberStatus.suppressOriginal ? '' : markerPointNumberForFeature(sourceFeature, index + 1)),
          projectSequenceNumber: numberStatus.number || (numberStatus.suppressOriginal ? '' : paddedMarkerNumber(sourceFeature?.get('project_sequence_label') || index + 1)),
          projectName: markerProjectName(asset),
          shotTimestamp: assetShotTimestamp(asset),
          uploadTimestamp: assetUploadTimestamp(asset),
        }
      })
    })
    .sort((left, right) => {
      const leftTime = left.shotTimestamp ?? left.uploadTimestamp
      const rightTime = right.shotTimestamp ?? right.uploadTimestamp
      if (leftTime !== null && rightTime !== null && leftTime !== rightTime) {
        return leftTime - rightTime
      }

      const filenameCompare = assetFilename(left.asset).localeCompare(assetFilename(right.asset), 'zh-CN', {
        numeric: true,
        sensitivity: 'base',
      })
      if (filenameCompare !== 0) {
        return filenameCompare
      }

      return Number(left.asset?.id || 0) - Number(right.asset?.id || 0)
    })
}

function uniqueMarkerLabelValues(values) {
  const seen = new Set()
  const result = []

  for (const value of values) {
    const text = String(value || '').trim()
    if (!text || seen.has(text)) {
      continue
    }

    seen.add(text)
    result.push(text)
  }

  return result
}

function sortMarkerNumbers(values) {
  return uniqueMarkerLabelValues(values).sort((left, right) => left.localeCompare(right, 'zh-CN', {
    numeric: true,
    sensitivity: 'base',
  }))
}

function formatMarkerLabelList(values, { perLine = 0 } = {}) {
  const visibleValues = uniqueMarkerLabelValues(values)
  if (visibleValues.length === 0) {
    return ''
  }

  if (!perLine || visibleValues.length <= perLine) {
    return visibleValues.join('、')
  }

  const lines = []
  for (let index = 0; index < visibleValues.length; index += perLine) {
    lines.push(visibleValues.slice(index, index + perLine).join('、'))
  }

  return lines.join('\n')
}

function markerClusterGroupedNumberLabel(items, numberKey) {
  const groups = new globalThis.Map()

  for (const item of items) {
    const projectName = String(item.projectName || '').trim()
    const key = projectName || '__no_project__'
    if (!groups.has(key)) {
      groups.set(key, {
        projectName,
        numbers: [],
      })
    }

    groups.get(key).numbers.push(item[numberKey])
  }

  return Array.from(groups.values())
    .map((group) => {
      const numbers = sortMarkerNumbers(group.numbers)
      if (numbers.length === 0) {
        return ''
      }

      return group.projectName ? `${group.projectName}${numbers.join('、')}` : numbers.join('、')
    })
    .filter(Boolean)
    .join('\n')
}

function markerClusterTimeLabel(items) {
  return formatMarkerLabelList(items.map((item) => markerDateLabel(item.asset)), { perLine: 2 })
}

function markerLabelForCluster(feature, clusteredFeatures) {
  const items = markerLabelItemsForCluster(feature, clusteredFeatures)
  if (items.length === 0) {
    return ''
  }

  switch (markerLabelOptions.value.mode) {
    case 'point':
      return sortMarkerNumbers(items.map((item) => item.pointNumber)).join('、')
    case 'filename':
      return formatMarkerLabelList(items.map((item) => assetFilename(item.asset)), { perLine: 2 })
    case 'time':
      return markerClusterTimeLabel(items)
    case 'project_sequence':
      return markerClusterGroupedNumberLabel(items, 'projectSequenceNumber')
    case 'remark': {
      const remarks = items
        .map((item) => markerRemarkLabel(item.asset))
        .filter(Boolean)
      return remarks.length > 0 ? formatMarkerLabelList(remarks, { perLine: 1 }) : '无备注'
    }
    case 'project_point':
    default:
      return markerClusterGroupedNumberLabel(items, 'pointNumber')
  }
}

function markerExternalLabel(feature, clusteredFeatures, count) {
  if (!markerLabelIsEnabled()) {
    return ''
  }

  const assets = clusteredFeatureAssets(feature)
  if (count > 1) {
    return markerLabelForCluster(feature, clusteredFeatures)
  }

  const sourceFeature = Array.isArray(clusteredFeatures) && clusteredFeatures.length > 0
    ? clusteredFeatures[0]
    : feature
  const asset = assets[0] || featureAssets(sourceFeature)[0]
  return markerLabelForSingleAsset(asset, sourceFeature, count)
}

function markerLabelStyle(text, selected = false, current = false, feature = null) {
  const labelText = String(text || '').trim()
  const size = markerLabelTextSize()
  const offset = markerLabelOffset(feature)
  const offsetKey = `${Math.round(offset.offsetX * 10) / 10}:${Math.round(offset.offsetY * 10) / 10}:${offset.textAlign || 'center'}`
  const withBackground = markerLabelOptions.value.background
  const dragging = Boolean(feature?.get?.('marker_label_dragging'))
  const key = [
    'label',
    selected ? 'selected' : 'normal',
    current ? 'current' : 'other',
    dragging ? 'dragging' : 'rest',
    markerLabelOptions.value.position,
    markerLabelOptions.value.size,
    pointMarkerStyle.value,
    markerLabelLineLengthPx(),
    offsetKey,
    withBackground ? 'bg' : 'plain',
    labelText,
  ].join(':')

  if (!markerCountStyleCache.has(key)) {
    markerCountStyleCache.set(key, new Style({
      text: new Text({
        text: labelText,
        font: `700 ${size}px "Microsoft YaHei", "PingFang SC", sans-serif`,
        fill: new Fill({ color: selected ? '#9a3412' : current ? '#991b1b' : '#0f172a' }),
        stroke: withBackground
          ? undefined
          : new Stroke({ color: '#ffffff', width: 4 }),
        backgroundFill: withBackground
          ? new Fill({ color: dragging ? 'rgba(255, 251, 235, 0.98)' : selected ? 'rgba(255, 247, 237, 0.94)' : current ? 'rgba(254, 242, 242, 0.94)' : 'rgba(255, 255, 255, 0.92)' })
          : undefined,
        backgroundStroke: withBackground
          ? new Stroke({ color: dragging ? '#fbbf24' : selected ? '#fed7aa' : current ? '#fecaca' : '#dbe3ef', width: dragging ? 1.5 : 1 })
          : undefined,
        padding: withBackground ? [3, 7, 3, 7] : [0, 0, 0, 0],
        offsetX: offset.offsetX,
        offsetY: offset.offsetY,
        textAlign: offset.textAlign,
        textBaseline: 'middle',
        lineHeight: 1.22,
        overflow: true,
      }),
    }))
  }

  return markerCountStyleCache.get(key)
}

function markerLabelConnectorLineDash() {
  const width = markerLabelLineWidthPx()
  switch (markerLabelLineOptions.value.strokeStyle) {
    case 'dashed':
      return [Math.max(5, width * 4), Math.max(4, width * 3)]
    case 'dotted':
      return [Math.max(1, width * 0.8), Math.max(4, width * 3)]
    case 'solid':
    default:
      return undefined
  }
}

function markerLabelConnectorStrokeColor(selected = false, current = false) {
  if (selected) {
    return 'rgba(194, 65, 12, 0.78)'
  }
  if (current) {
    return 'rgba(153, 27, 27, 0.72)'
  }
  return 'rgba(51, 65, 85, 0.72)'
}

function markerScreenOffsetToCoordinate(anchor, offset, resolution) {
  return [
    anchor[0] + offset.x * resolution,
    anchor[1] - offset.y * resolution,
  ]
}

function markerLabelConnectorScreenPath(start, end, position = markerLabelOptions.value.position) {
  const shape = markerLabelLineOptions.value.shape
  if (shape === 'polyline') {
    if (position === 'left' || position === 'right') {
      return [start, { x: end.x, y: start.y }, end]
    }
    return [start, { x: start.x, y: end.y }, end]
  }

  if (shape === 'curve') {
    const mid = { x: (start.x + end.x) / 2, y: (start.y + end.y) / 2 }
    const dx = end.x - start.x
    const dy = end.y - start.y
    const distance = Math.hypot(dx, dy) || 1
    const curveOffset = Math.min(16, Math.max(6, distance * 0.18))
    const direction = position === 'left' || position === 'bottom' ? -1 : 1
    const control = {
      x: mid.x + (-dy / distance) * curveOffset * direction,
      y: mid.y + (dx / distance) * curveOffset * direction,
    }
    const points = []
    for (let index = 0; index <= 10; index += 1) {
      const t = index / 10
      const reverse = 1 - t
      points.push({
        x: reverse * reverse * start.x + 2 * reverse * t * control.x + t * t * end.x,
        y: reverse * reverse * start.y + 2 * reverse * t * control.y + t * t * end.y,
      })
    }
    return points
  }

  return [start, end]
}

function markerLabelConnectorStyle(feature, resolution = 1, selected = false, current = false, labelText = '') {
  if (!markerLabelLineOptions.value.enabled || !markerLabelIsEnabled() || !String(labelText || '').trim()) {
    return null
  }

  const geometry = feature?.getGeometry?.()
  const anchor = geometry?.getCoordinates?.()
  if (!Array.isArray(anchor) || anchor.length < 2 || !Number.isFinite(anchor[0]) || !Number.isFinite(anchor[1])) {
    return null
  }

  const safeResolution = Number.isFinite(Number(resolution)) && Number(resolution) > 0
    ? Number(resolution)
    : mapInstance?.getView?.()?.getResolution?.() || 1
  const labelOffset = markerLabelOffset(feature)
  const position = markerLabelFeaturePosition(feature)
  const start = markerLabelConnectorStartOffset(feature)
  const end = { x: labelOffset.offsetX, y: labelOffset.offsetY }
  const coordinates = markerLabelConnectorScreenPath(start, end, position)
    .map((offset) => markerScreenOffsetToCoordinate(anchor, offset, safeResolution))

  if (coordinates.length < 2) {
    return null
  }

  return new Style({
    geometry: new LineString(coordinates),
    stroke: new Stroke({
      color: markerLabelConnectorStrokeColor(selected, current),
      width: markerLabelLineWidthPx(),
      lineDash: markerLabelConnectorLineDash(),
    }),
  })
}

function markerStyleForCount(count, selected = false, kind = 'cluster', current = false, externalLabel = '', feature = null, resolution = 1, manualState = '') {
  const label = kind === 'single' ? '' : markerCountLabel(count)
  const markerShape = manualState ? 'dot' : pointMarkerStyle.value === 'dot' ? 'dot' : 'pin'
  const key = `${kind}:${selected ? 'selected' : 'normal'}:${current ? 'current' : 'other'}:${label}:${markerShape}:${manualState || 'auto'}`

  if (!markerCountStyleCache.has(key)) {
    const manualNumbered = manualState === 'manual-numbered'
    const manualUnnumbered = manualState === 'manual-unnumbered'
    const fillColor = manualNumbered
      ? '#16a34a'
      : manualUnnumbered
        ? '#94a3b8'
        : selected
          ? '#f97316'
          : current
            ? '#ef4444'
            : '#2563eb'
    const labelColor = manualNumbered
      ? '#15803d'
      : manualUnnumbered
        ? '#64748b'
        : selected
          ? '#c2410c'
          : current
            ? '#b91c1c'
            : '#1d4ed8'
    const clusterRadius = label.length > 2 ? 15 : 13
    const dotRadius = kind === 'cluster'
      ? (selected ? clusterRadius + 2 : clusterRadius)
      : (selected ? 7 : 5)

    if (markerShape === 'dot') {
      markerCountStyleCache.set(key, new Style({
        image: new CircleStyle({
          radius: dotRadius,
          fill: new Fill({ color: fillColor }),
          stroke: new Stroke({ color: '#ffffff', width: selected ? 3 : 2 }),
        }),
        text: new Text({
          text: label,
          font: label.length > 2 ? '800 9px sans-serif' : '800 11px sans-serif',
          fill: new Fill({ color: '#ffffff' }),
          stroke: new Stroke({ color: selected ? '#9a3412' : current ? '#991b1b' : '#1d4ed8', width: 2 }),
          offsetY: 0,
        }),
      }))
    } else {
      const scale = selected ? 1.14 : kind === 'single' ? 0.98 : 1

      markerCountStyleCache.set(key, new Style({
        image: new Icon({
          src: `data:image/svg+xml;charset=UTF-8,${pointerMarkerSvgForColor(fillColor)}`,
          anchor: [0.5, 1],
          anchorXUnits: 'fraction',
          anchorYUnits: 'fraction',
          scale,
        }),
        text: new Text({
          text: label,
          font: label.length > 2 ? '800 10px sans-serif' : '800 12px sans-serif',
          fill: new Fill({
            color: labelColor,
          }),
          stroke: new Stroke({
            color: '#ffffff',
            width: selected ? 3 : 2,
          }),
          offsetY: -27,
        }),
      }))
    }
  }

  const pinStyle = markerCountStyleCache.get(key)
  if (!externalLabel) {
    return pinStyle
  }

  const styles = []
  const connectorStyle = markerLabelConnectorStyle(feature, resolution, selected, current, externalLabel)
  if (connectorStyle) {
    styles.push(connectorStyle)
  }
  styles.push(pinStyle, markerLabelStyle(externalLabel, selected, current, feature))
  return styles
}

function singleMarkerLabelFromCluster(clusteredFeatures, feature) {
  const sourceFeature = Array.isArray(clusteredFeatures) && clusteredFeatures.length > 0
    ? clusteredFeatures[0]
    : feature

  const mapLabel = sourceFeature?.get('map_label')
  if (mapLabel !== undefined && mapLabel !== null && mapLabel !== '') {
    return mapLabel
  }

  const assets = featureAssets(sourceFeature)
  const asset = assets[0]
  return asset?.display_index || asset?.id || 1
}

function clusteredFeatureHasSelected(clusteredFeatures, feature) {
  if (!selectedAssetId.value) {
    return false
  }

  const assets = Array.isArray(clusteredFeatures) && clusteredFeatures.length > 0
    ? clusteredFeatures.flatMap((item) => featureAssets(item))
    : clusteredFeatureAssets(feature)

  return assets.some((asset) => String(asset?.id) === String(selectedAssetId.value))
}

function assetProjectId(asset) {
  return Number(asset?.display_project_id ?? asset?.project_id ?? 0)
}

function currentMapProjectIds() {
  return new Set([
    Number(currentProjectId.value),
    Number(selectedPhotoProjectId.value),
  ].filter((id) => Number.isFinite(id) && id > 0))
}

function assetBelongsToCurrentProject(asset) {
  const projectId = assetProjectId(asset)
  return Boolean(projectId) && currentMapProjectIds().has(projectId)
}

function clusteredFeatureHasCurrentProject(clusteredFeatures, feature) {
  const features = Array.isArray(clusteredFeatures) && clusteredFeatures.length > 0
    ? clusteredFeatures
    : [feature]

  return features.some((item) => featureAssets(item).some((asset) => assetBelongsToCurrentProject(asset)))
}

function markerStyleFunction(feature, resolution) {
  const clusteredFeatures = feature.get('features')
  const assets = clusteredFeatureAssets(feature)
  const count = assets.length || (Array.isArray(clusteredFeatures) ? clusteredFeatures.length : Number(feature.get('point_count') || 1))
  const selected = clusteredFeatureHasSelected(clusteredFeatures, feature)
  const current = clusteredFeatureHasCurrentProject(clusteredFeatures, feature)
  const externalLabel = markerExternalLabel(feature, clusteredFeatures, count)
  const manualState = feature.get('project_numbering_manual_state') || ''

  if (count > 1) {
    return markerStyleForCount(count, selected, 'cluster', current, externalLabel, feature, resolution, manualState)
  }

  const singleLabel = singleMarkerLabelFromCluster(clusteredFeatures, feature)
  return markerStyleForCount(singleLabel, selected, 'single', current, externalLabel, feature, resolution, manualState)
}

function markerLabelAvoidanceSpacingPx() {
  const value = Number(markerLabelAvoidanceOptions.value.spacingPx)
  return markerLabelAvoidanceSpacingOptions.some((option) => option.value === value) ? value : 12
}

function markerLabelAvoidanceMaxOffsetPx() {
  const value = Number(markerLabelAvoidanceOptions.value.maxOffsetPx)
  return markerLabelAvoidanceMaxOffsetOptions.some((option) => option.value === value) ? value : 120
}

function markerLabelAvoidanceStrengthFactor() {
  switch (markerLabelAvoidanceOptions.value.strength) {
    case 'compact':
      return 0.78
    case 'loose':
      return 1.5
    case 'standard':
    default:
      return 1
  }
}

function markerLabelMeasureText(text) {
  const size = markerLabelTextSize()
  const lines = String(text || '').split('\n').filter((line) => line.trim())
  const normalizedLines = lines.length > 0 ? lines : ['']
  const maxChars = normalizedLines.reduce((max, line) => Math.max(max, Array.from(line).length), 0)
  return {
    width: Math.max(24, maxChars * size * 0.64 + (markerLabelOptions.value.background ? 16 : 6)),
    height: Math.max(size + 4, normalizedLines.length * size * 1.28 + (markerLabelOptions.value.background ? 8 : 2)),
  }
}

function markerLabelBoxForOffset(item, offset) {
  const align = offset.textAlign || 'center'
  let x = item.anchorPixel[0] + offset.offsetX
  const y = item.anchorPixel[1] + offset.offsetY - item.height / 2

  if (align === 'right') {
    x -= item.width
  } else if (align === 'center') {
    x -= item.width / 2
  }

  return {
    x,
    y,
    width: item.width,
    height: item.height,
  }
}

function clampMarkerLabelOffsetToMap(item, offset) {
  const mapWidth = Number(item?.mapSize?.[0])
  const mapHeight = Number(item?.mapSize?.[1])
  if (!Number.isFinite(mapWidth) || !Number.isFinite(mapHeight) || mapWidth <= 0 || mapHeight <= 0) {
    return offset
  }

  const margin = 6
  const clamped = { ...offset }
  let box = markerLabelBoxForOffset(item, clamped)

  if (box.x < margin) {
    clamped.offsetX += margin - box.x
  } else if (box.x + box.width > mapWidth - margin) {
    clamped.offsetX -= box.x + box.width - (mapWidth - margin)
  }

  box = markerLabelBoxForOffset(item, clamped)
  if (box.y < margin) {
    clamped.offsetY += margin - box.y
  } else if (box.y + box.height > mapHeight - margin) {
    clamped.offsetY -= box.y + box.height - (mapHeight - margin)
  }

  return clamped
}

function markerLabelBoxesOverlap(first, second, spacing = 0) {
  return !(
    first.x + first.width + spacing <= second.x ||
    second.x + second.width + spacing <= first.x ||
    first.y + first.height + spacing <= second.y ||
    second.y + second.height + spacing <= first.y
  )
}

function markerLabelSideForAuto(item, index, mapWidth, total) {
  if (total > 10) {
    return index % 2 === 0 ? 'right' : 'left'
  }

  const rightOffset = baseMarkerLabelOffset('right')
  const rightBox = markerLabelBoxForOffset(item, rightOffset)
  if (rightBox.x + rightBox.width > mapWidth - 10) {
    return 'left'
  }

  return 'right'
}

function markerLabelSideOffset(side) {
  return baseMarkerLabelOffset(side)
}

function applyMarkerLabelAvoidanceOffset(item, offset, position) {
  const clampedOffset = clampMarkerLabelOffsetToMap(item, offset)
  item.feature.set('marker_label_avoidance_offset', clampedOffset, true)
  item.feature.set('marker_label_avoidance_position', position, true)
  item.box = markerLabelBoxForOffset(item, clampedOffset)
}

function stackMarkerLabelItems(items, side, spacing, maxOffset) {
  const baseOffset = markerLabelSideOffset(side)
  const sortedItems = [...items].sort((left, right) => {
    const leftBox = markerLabelBoxForOffset(left, baseOffset)
    const rightBox = markerLabelBoxForOffset(right, baseOffset)
    return leftBox.y - rightBox.y || left.anchorPixel[0] - right.anchorPixel[0]
  })
  let previousBottom = -Infinity

  for (const item of sortedItems) {
    const baseBox = markerLabelBoxForOffset(item, baseOffset)
    const targetY = Math.max(baseBox.y, previousBottom + spacing)
    const deltaY = Math.max(-maxOffset, Math.min(maxOffset, targetY - baseBox.y))
    const offset = {
      ...baseOffset,
      offsetY: baseOffset.offsetY + deltaY,
    }
    applyMarkerLabelAvoidanceOffset(item, offset, side)
    previousBottom = item.box.y + item.box.height
  }
}

function markerLabelSurroundCandidates(maxOffset) {
  const lineLength = markerLabelLineLengthPx()
  const diagonal = Math.min(Math.max(lineLength + 22, 28), Math.max(maxOffset, 40))
  return [
    { position: 'right', offset: baseMarkerLabelOffset('right') },
    { position: 'left', offset: baseMarkerLabelOffset('left') },
    { position: 'top', offset: baseMarkerLabelOffset('top') },
    { position: 'bottom', offset: baseMarkerLabelOffset('bottom') },
    { position: 'right', offset: { offsetX: diagonal, offsetY: -diagonal, textAlign: 'left' } },
    { position: 'right', offset: { offsetX: diagonal, offsetY: diagonal, textAlign: 'left' } },
    { position: 'left', offset: { offsetX: -diagonal, offsetY: -diagonal, textAlign: 'right' } },
    { position: 'left', offset: { offsetX: -diagonal, offsetY: diagonal, textAlign: 'right' } },
  ]
}

function applySurroundMarkerLabelAvoidance(items, spacing, maxOffset) {
  const placedBoxes = []
  const candidates = markerLabelSurroundCandidates(maxOffset)
  const sortedItems = [...items].sort((left, right) => left.anchorPixel[1] - right.anchorPixel[1] || left.anchorPixel[0] - right.anchorPixel[0])

  sortedItems.forEach((item, index) => {
    let selectedCandidate = null

    for (const candidate of candidates) {
      const box = markerLabelBoxForOffset(item, candidate.offset)
      if (!placedBoxes.some((placedBox) => markerLabelBoxesOverlap(box, placedBox, spacing))) {
        selectedCandidate = candidate
        break
      }
    }

    if (!selectedCandidate) {
      const fallback = baseMarkerLabelOffset(index % 2 === 0 ? 'right' : 'left')
      const direction = index % 4 < 2 ? 1 : -1
      selectedCandidate = {
        position: fallback.offsetX < 0 ? 'left' : 'right',
        offset: {
          ...fallback,
          offsetY: fallback.offsetY + direction * Math.min(maxOffset, spacing * (index + 1)),
        },
      }
    }

    applyMarkerLabelAvoidanceOffset(item, selectedCandidate.offset, selectedCandidate.position)
    placedBoxes.push(item.box)
  })
}

function applyMarkerLabelAvoidance(items, mapSize = [0, 0]) {
  if (!markerLabelAvoidanceOptions.value.enabled || items.length <= 1) {
    return
  }

  const strengthFactor = markerLabelAvoidanceStrengthFactor()
  const spacing = Math.max(4, markerLabelAvoidanceSpacingPx() * strengthFactor)
  const maxOffset = Math.max(24, markerLabelAvoidanceMaxOffsetPx() * (markerLabelAvoidanceOptions.value.strength === 'compact' ? 0.85 : 1))
  const mode = markerLabelAvoidanceOptions.value.mode
  const mapWidth = Number(mapSize?.[0]) || 0

  if (mode === 'surround') {
    applySurroundMarkerLabelAvoidance(items, spacing, maxOffset)
    return
  }

  const sortedItems = [...items].sort((left, right) => left.anchorPixel[1] - right.anchorPixel[1] || left.anchorPixel[0] - right.anchorPixel[0])
  const sideGroups = {
    left: [],
    right: [],
  }

  sortedItems.forEach((item, index) => {
    let side = mode
    if (mode === 'auto') {
      side = markerLabelSideForAuto(item, index, mapWidth, sortedItems.length)
    } else if (mode === 'split') {
      side = index % 2 === 0 ? 'right' : 'left'
    }

    sideGroups[side === 'left' ? 'left' : 'right'].push(item)
  })

  stackMarkerLabelItems(sideGroups.right, 'right', spacing, maxOffset)
  stackMarkerLabelItems(sideGroups.left, 'left', spacing, maxOffset)
}

function applyMarkerLabelManualOffsets(items = []) {
  for (const item of items) {
    const labelKey = item.feature?.get?.('marker_label_key')
    const manualOffset = markerLabelManualOffsetForKey(labelKey)
    if (!manualOffset) {
      continue
    }

    const offset = {
      offsetX: manualOffset.dx,
      offsetY: manualOffset.dy,
      textAlign: markerLabelAlignForOffset(manualOffset),
    }
    applyMarkerLabelAvoidanceOffset(item, offset, markerLabelPositionForOffset(manualOffset))
    item.feature.set('marker_label_manual_offset', true, true)
  }
}

function refreshMarkerLabelAvoidanceLayout() {
  if (!mapInstance || !mapMarkerSource) {
    refreshMarkerStyles()
    return
  }

  const features = mapMarkerSource.getFeatures()
  features.forEach((feature) => {
    feature.unset('marker_label_avoidance_offset', true)
    feature.unset('marker_label_avoidance_position', true)
    feature.unset('marker_label_manual_offset', true)
  })

  if (!markerLabelIsEnabled()) {
    refreshMarkerStyles()
    return
  }

  const mapSize = mapInstance.getSize?.() || [0, 0]
  const items = []

  for (const feature of features) {
    const geometry = feature.getGeometry?.()
    const coordinate = geometry?.getCoordinates?.()
    if (!Array.isArray(coordinate) || coordinate.length < 2) {
      continue
    }

    const clusteredFeatures = feature.get('features')
    const assets = clusteredFeatureAssets(feature)
    const count = assets.length || (Array.isArray(clusteredFeatures) ? clusteredFeatures.length : Number(feature.get('point_count') || 1))
    const labelText = markerExternalLabel(feature, clusteredFeatures, count)
    if (!labelText) {
      continue
    }

    const anchorPixel = mapInstance.getPixelFromCoordinate(coordinate)
    if (!Array.isArray(anchorPixel) || anchorPixel.length < 2) {
      continue
    }

    const size = markerLabelMeasureText(labelText)
    items.push({
      feature,
      labelText,
      anchorPixel,
      mapSize,
      width: size.width,
      height: size.height,
      box: null,
    })
  }

  if (markerLabelAvoidanceOptions.value.enabled) {
    applyMarkerLabelAvoidance(items, mapSize)
  }
  applyMarkerLabelManualOffsets(items)
  refreshMarkerStyles()
}

function markerLabelHitBoxForFeature(feature) {
  if (!mapInstance || !markerLabelIsEnabled() || !feature) {
    return null
  }

  const geometry = feature.getGeometry?.()
  const coordinate = geometry?.getCoordinates?.()
  if (!Array.isArray(coordinate) || coordinate.length < 2) {
    return null
  }

  const clusteredFeatures = feature.get('features')
  const assets = clusteredFeatureAssets(feature)
  const count = assets.length || (Array.isArray(clusteredFeatures) ? clusteredFeatures.length : Number(feature.get('point_count') || 1))
  const labelText = markerExternalLabel(feature, clusteredFeatures, count)
  if (!String(labelText || '').trim()) {
    return null
  }

  const anchorPixel = mapInstance.getPixelFromCoordinate(coordinate)
  if (!Array.isArray(anchorPixel) || anchorPixel.length < 2) {
    return null
  }

  const size = markerLabelMeasureText(labelText)
  const item = {
    feature,
    labelText,
    anchorPixel,
    mapSize: mapInstance.getSize?.() || [0, 0],
    width: size.width,
    height: size.height,
  }
  const offset = markerLabelOffset(feature)

  return {
    feature,
    labelKey: feature.get('marker_label_key'),
    labelText,
    anchorPixel,
    offset,
    box: markerLabelBoxForOffset(item, offset),
  }
}

function markerLabelHitAtPixel(pixel) {
  if (!mapMarkerSource || !Array.isArray(pixel) || pixel.length < 2) {
    return null
  }

  const features = mapMarkerSource.getFeatures()
  for (let index = features.length - 1; index >= 0; index -= 1) {
    const hit = markerLabelHitBoxForFeature(features[index])
    if (!hit?.labelKey || !hit.box) {
      continue
    }

    const padding = 7
    if (
      pixel[0] >= hit.box.x - padding &&
      pixel[0] <= hit.box.x + hit.box.width + padding &&
      pixel[1] >= hit.box.y - padding &&
      pixel[1] <= hit.box.y + hit.box.height + padding
    ) {
      return hit
    }
  }

  return null
}

function eventPixelFromBrowserEvent(event) {
  if (!mapInstance || !event) {
    return null
  }

  try {
    if (typeof mapInstance.getEventPixel === 'function') {
      const pixel = mapInstance.getEventPixel(event)
      if (Array.isArray(pixel)) {
        return pixel
      }
    }
  } catch {
    // Fall through to viewport math.
  }

  const viewport = mapInstance.getViewport?.()
  const rect = viewport?.getBoundingClientRect?.()
  if (!rect) {
    return null
  }

  const pointer = event.touches?.[0] || event.changedTouches?.[0] || event
  if (!Number.isFinite(pointer.clientX) || !Number.isFinite(pointer.clientY)) {
    return null
  }

  return [pointer.clientX - rect.left, pointer.clientY - rect.top]
}

function applyManualLabelDragOffset(feature, offset) {
  if (!feature || !offset) {
    return
  }

  const normalizedOffset = {
    offsetX: Number(offset.offsetX) || 0,
    offsetY: Number(offset.offsetY) || 0,
    textAlign: markerLabelAlignForOffset(offset),
  }
  feature.set('marker_label_avoidance_offset', normalizedOffset, true)
  feature.set('marker_label_avoidance_position', markerLabelPositionForOffset(normalizedOffset), true)
  feature.set('marker_label_manual_offset', true, true)
  feature.changed()
}

function stopMarkerLabelPointerEvent(event) {
  if (!event) {
    return
  }

  if (event.cancelable !== false) {
    event.preventDefault?.()
  }
  event.stopPropagation?.()
  event.stopImmediatePropagation?.()
}

function suspendMapDragPanForLabelDrag() {
  const suspended = {
    openLayersInteractions: [],
    maplibreDragPanWasEnabled: false,
  }
  try {
    mapInstance?.getInteractions?.()?.forEach((interaction) => {
      const name = interaction?.constructor?.name || ''
      if (name === 'DragPan' && interaction.getActive?.()) {
        suspended.openLayersInteractions.push(interaction)
        interaction.setActive(false)
      }
    })
  } catch {
    // If interaction inspection fails, pointer event prevention still protects the drag.
  }

  try {
    const dragPan = maplibreInstance?.dragPan
    suspended.maplibreDragPanWasEnabled = Boolean(dragPan?.isEnabled?.())
    if (suspended.maplibreDragPanWasEnabled) {
      dragPan.disable?.()
    }
  } catch {
    // MapLibre is only a basemap layer; pointer isolation is enough if dragPan is unavailable.
  }

  return suspended
}

function restoreMapDragPanForLabelDrag(state = {}) {
  const interactions = Array.isArray(state) ? state : state.openLayersInteractions || []
  interactions.forEach((interaction) => {
    try {
      interaction?.setActive?.(true)
    } catch {
      // Ignore stale OpenLayers interactions.
    }
  })

  if (!Array.isArray(state) && state.maplibreDragPanWasEnabled) {
    try {
      maplibreInstance?.dragPan?.enable?.()
    } catch {
      // Ignore stale MapLibre instances.
    }
  }
}

function setMarkerLabelManualOffset(labelKey, offset) {
  if (!labelKey || !offset) {
    return
  }

  const nextOffsets = {
    ...(markerLabelManualOffsets.value || {}),
    [labelKey]: {
      dx: Math.round((Number(offset.offsetX) || 0) * 10) / 10,
      dy: Math.round((Number(offset.offsetY) || 0) * 10) / 10,
      updatedAt: new Date().toISOString(),
    },
  }
  markerLabelManualOffsets.value = nextOffsets
  saveMarkerLabelManualOffsets()
}

function clearMarkerLabelManualOffset(labelKey, { refresh = true } = {}) {
  if (!labelKey || !markerLabelManualOffsets.value?.[labelKey]) {
    return
  }

  const nextOffsets = { ...(markerLabelManualOffsets.value || {}) }
  delete nextOffsets[labelKey]
  markerLabelManualOffsets.value = nextOffsets
  saveMarkerLabelManualOffsets()
  if (refresh) {
    markerCountStyleCache.clear()
    refreshMarkerLabelAvoidanceLayout()
  }
}

function currentVisibleMarkerLabelKeys() {
  if (!mapMarkerSource) {
    return []
  }

  return mapMarkerSource.getFeatures()
    .map((feature) => feature.get('marker_label_key'))
    .filter(Boolean)
}

function clearVisibleMarkerLabelManualOffsets() {
  const visibleKeys = new Set(currentVisibleMarkerLabelKeys())
  if (visibleKeys.size === 0) {
    return
  }

  const nextOffsets = { ...(markerLabelManualOffsets.value || {}) }
  visibleKeys.forEach((key) => {
    delete nextOffsets[key]
  })
  markerLabelManualOffsets.value = nextOffsets
  saveMarkerLabelManualOffsets()
  markerCountStyleCache.clear()
  refreshMarkerLabelAvoidanceLayout()
}

function clearAllMarkerLabelManualOffsets() {
  markerLabelManualOffsets.value = {}
  try {
    window.localStorage.removeItem(MARKER_LABEL_MANUAL_OFFSETS_STORAGE_KEY)
  } catch {
    // Ignore localStorage failures.
  }
  markerCountStyleCache.clear()
  refreshMarkerLabelAvoidanceLayout()
}

function stopMarkerLabelDrag({ save = false } = {}) {
  if (!markerLabelDragState) {
    return
  }

  const state = markerLabelDragState
  window.removeEventListener('pointermove', handleMarkerLabelDragMove)
  window.removeEventListener('pointerup', handleMarkerLabelDragEnd)
  window.removeEventListener('pointercancel', handleMarkerLabelDragCancel)
  window.removeEventListener('mousemove', handleMarkerLabelDragMove)
  window.removeEventListener('mouseup', handleMarkerLabelDragEnd)
  window.removeEventListener('touchmove', handleMarkerLabelDragMove)
  window.removeEventListener('touchend', handleMarkerLabelDragEnd)
  window.removeEventListener('touchcancel', handleMarkerLabelDragCancel)
  window.removeEventListener('blur', handleMarkerLabelDragCancel)

  state.feature?.set?.('marker_label_dragging', false, true)
  if (state.feature) {
    state.feature.changed()
  }
  restoreMapDragPanForLabelDrag(state.dragPanState || state.dragInteractions)

  markerLabelDragState = null

  if (save && state.hasMoved && state.labelKey && state.currentOffset) {
    setMarkerLabelManualOffset(state.labelKey, state.currentOffset)
    markerLabelSuppressNextClick = true
  }

  markerCountStyleCache.clear()
  refreshMarkerLabelAvoidanceLayout()
}

function handleMarkerLabelDragMove(event) {
  if (!markerLabelDragState || !mapInstance) {
    return
  }

  if (
    Number.isFinite(event.pointerId)
    && Number.isFinite(markerLabelDragState.pointerId)
    && event.pointerId !== markerLabelDragState.pointerId
  ) {
    return
  }

  stopMarkerLabelPointerEvent(event)
  const pixel = eventPixelFromBrowserEvent(event)
  if (!pixel) {
    return
  }

  const deltaX = pixel[0] - markerLabelDragState.startPixel[0]
  const deltaY = pixel[1] - markerLabelDragState.startPixel[1]
  const nextOffset = {
    offsetX: markerLabelDragState.startOffset.offsetX + deltaX,
    offsetY: markerLabelDragState.startOffset.offsetY + deltaY,
    textAlign: markerLabelAlignForOffset({
      offsetX: markerLabelDragState.startOffset.offsetX + deltaX,
      offsetY: markerLabelDragState.startOffset.offsetY + deltaY,
    }),
  }
  markerLabelDragState.currentOffset = nextOffset
  markerLabelDragState.hasMoved = markerLabelDragState.hasMoved || Math.hypot(deltaX, deltaY) > 2
  applyManualLabelDragOffset(markerLabelDragState.feature, nextOffset)
}

function handleMarkerLabelDragEnd(event) {
  stopMarkerLabelPointerEvent(event)
  stopMarkerLabelDrag({ save: true })
}

function handleMarkerLabelDragCancel(event) {
  stopMarkerLabelPointerEvent(event)
  stopMarkerLabelDrag({ save: false })
}

function startMarkerLabelDragFromBrowserEvent(originalEvent, pixel, hit) {
  if (!markerLabelManualOptions.value.enabled || !hit?.labelKey || !hit.feature || !Array.isArray(pixel)) {
    return false
  }

  stopMarkerLabelPointerEvent(originalEvent)

  markerLabelDragState = {
    labelKey: hit.labelKey,
    feature: hit.feature,
    startPixel: [...pixel],
    startOffset: { ...hit.offset },
    currentOffset: { ...hit.offset },
    hasMoved: false,
    pointerId: Number.isFinite(originalEvent?.pointerId) ? originalEvent.pointerId : null,
    dragPanState: suspendMapDragPanForLabelDrag(),
  }
  markerLabelSuppressNextClick = true
  hit.feature.set('marker_label_dragging', true, true)
  hit.feature.changed()
  markerCountStyleCache.clear()

  window.addEventListener('pointermove', handleMarkerLabelDragMove, { passive: false })
  window.addEventListener('pointerup', handleMarkerLabelDragEnd, { passive: false })
  window.addEventListener('pointercancel', handleMarkerLabelDragCancel, { passive: false })
  window.addEventListener('mousemove', handleMarkerLabelDragMove, { passive: false })
  window.addEventListener('mouseup', handleMarkerLabelDragEnd, { passive: false })
  window.addEventListener('touchmove', handleMarkerLabelDragMove, { passive: false })
  window.addEventListener('touchend', handleMarkerLabelDragEnd, { passive: false })
  window.addEventListener('touchcancel', handleMarkerLabelDragCancel, { passive: false })
  window.addEventListener('blur', handleMarkerLabelDragCancel)
  return true
}

function startMarkerLabelDrag(mapEvent, hit) {
  return startMarkerLabelDragFromBrowserEvent(mapEvent.originalEvent, mapEvent.pixel, hit)
}

function resetMarkerLabelManualOffsetFromEvent(mapEvent) {
  if (!markerLabelManualOptions.value.enabled) {
    return false
  }

  const hit = markerLabelHitAtPixel(mapEvent.pixel)
  if (!hit?.labelKey || !markerLabelManualOffsets.value?.[hit.labelKey]) {
    return false
  }

  mapEvent.originalEvent?.preventDefault?.()
  mapEvent.originalEvent?.stopPropagation?.()
  clearMarkerLabelManualOffset(hit.labelKey)
  markerLabelSuppressNextClick = true
  return true
}

function resetMarkerLabelManualOffsetFromBrowserEvent(event) {
  if (!markerLabelManualOptions.value.enabled || !mapInstance) {
    return false
  }

  const pixel = eventPixelFromBrowserEvent(event)
  const hit = markerLabelHitAtPixel(pixel)
  if (!hit?.labelKey || !markerLabelManualOffsets.value?.[hit.labelKey]) {
    return false
  }

  event.preventDefault?.()
  event.stopPropagation?.()
  clearMarkerLabelManualOffset(hit.labelKey)
  markerLabelSuppressNextClick = true
  return true
}

function handleMarkerLabelViewportPress(event) {
  if (!markerLabelManualOptions.value.enabled || manualGpsAsset.value || !mapInstance) {
    return
  }

  if (markerLabelDragState) {
    stopMarkerLabelPointerEvent(event)
    return
  }

  if (typeof window !== 'undefined' && window.PointerEvent && event.type !== 'pointerdown') {
    return
  }

  const pixel = eventPixelFromBrowserEvent(event)
  const hit = markerLabelHitAtPixel(pixel)
  if (!hit) {
    return
  }

  startMarkerLabelDragFromBrowserEvent(event, pixel, hit)
}

function removeMarkerLabelViewportPressHandlers() {
  if (markerLabelViewportPressHandlers.length === 0) {
    return
  }

  const viewport = mapInstance?.getViewport?.()
  if (viewport) {
    markerLabelViewportPressHandlers.forEach(([type, handler]) => {
      viewport.removeEventListener(type, handler, true)
    })
  }
  markerLabelViewportPressHandlers = []
}

function printMapMarkerRenderStats() {
  const features = mapMarkerSource?.getFeatures?.() || []
  let labelCount = 0

  for (const feature of features) {
    const clusteredFeatures = feature.get('features')
    const assets = clusteredFeatureAssets(feature)
    const count = assets.length || (Array.isArray(clusteredFeatures) ? clusteredFeatures.length : Number(feature.get('point_count') || 1))
    const labelText = markerExternalLabel(feature, clusteredFeatures, count)
    if (String(labelText || '').trim()) {
      labelCount += 1
    }
  }

  return {
    markerCount: features.length,
    labelCount,
    leaderLineCount: markerLabelIsEnabled() && markerLabelLineOptions.value.enabled ? labelCount : 0,
  }
}

function printMapStateSnapshot(extra = {}) {
  const stats = printMapMarkerRenderStats()
  return {
    basemap: activeBasemap.value,
    renderScale: normalizePrintMapScale(printMapOptions.value.renderScale),
    pointStyle: pointMarkerStyle.value,
    labelEnabled: markerLabelIsEnabled(),
    labelMode: markerLabelOptions.value.mode,
    labelPosition: markerLabelOptions.value.position,
    labelSize: markerLabelOptions.value.size,
    leaderLineEnabled: markerLabelLineOptions.value.enabled && markerLabelIsEnabled(),
    leaderLineLength: markerLabelLineOptions.value.lengthPx,
    leaderLineWidth: markerLabelLineOptions.value.widthPx,
    leaderLineShape: markerLabelLineOptions.value.shape,
    leaderLineStyle: markerLabelLineOptions.value.strokeStyle,
    clusterEnabled: markerClusterOptions.value.enabled,
    clusterDistance: markerClusterOptions.value.radiusMeters,
    labelAvoidanceEnabled: markerLabelAvoidanceOptions.value.enabled && markerLabelIsEnabled(),
    labelAvoidanceMode: markerLabelAvoidanceOptions.value.mode,
    labelAvoidanceStrength: markerLabelAvoidanceOptions.value.strength,
    labelAvoidanceSpacing: markerLabelAvoidanceOptions.value.spacingPx,
    labelAvoidanceMaxOffset: markerLabelAvoidanceOptions.value.maxOffsetPx,
    markerCount: stats.markerCount,
    labelCount: stats.labelCount,
    leaderLineCount: stats.leaderLineCount,
    ...extra,
  }
}

function parseCoordinate(value) {
  if (value === null || value === undefined || value === '') {
    return null
  }

  const numberValue = Number(value)
  return Number.isFinite(numberValue) ? numberValue : null
}

function isValidMapAsset(item) {
  const latitude = parseCoordinate(item?.latitude)
  const longitude = parseCoordinate(item?.longitude)

  return (
    latitude !== null &&
    longitude !== null &&
    latitude >= -90 &&
    latitude <= 90 &&
    longitude >= -180 &&
    longitude <= 180
  )
}

function markerClusterRadiusMeters() {
  const radius = Number(markerClusterOptions.value.radiusMeters)
  return markerClusterRadiusOptions.some((option) => option.value === radius) ? radius : 20
}

function mapAssetCoordinateInfo(asset) {
  const latitude = parseCoordinate(asset?.latitude)
  const longitude = parseCoordinate(asset?.longitude)

  if (
    latitude === null ||
    longitude === null ||
    latitude < -90 ||
    latitude > 90 ||
    longitude < -180 ||
    longitude > 180
  ) {
    return null
  }

  return {
    latitude,
    longitude,
    coordinate: fromLonLat([longitude, latitude]),
  }
}

function distanceMetersBetweenCoordinates(left, right) {
  const earthRadius = 6371008.8
  const lat1 = (left.latitude * Math.PI) / 180
  const lat2 = (right.latitude * Math.PI) / 180
  const deltaLat = ((right.latitude - left.latitude) * Math.PI) / 180
  const deltaLon = ((right.longitude - left.longitude) * Math.PI) / 180
  const a = Math.sin(deltaLat / 2) ** 2 + Math.cos(lat1) * Math.cos(lat2) * Math.sin(deltaLon / 2) ** 2
  return earthRadius * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a))
}

function markerDisplayGroupCenter(items) {
  const count = items.length || 1
  const latitude = items.reduce((sum, item) => sum + item.latitude, 0) / count
  const longitude = items.reduce((sum, item) => sum + item.longitude, 0) / count
  return {
    latitude,
    longitude,
    coordinate: fromLonLat([longitude, latitude]),
  }
}

function buildMarkerLabelItem(asset, sourceFeature, mapLabelIndex, projectSequenceIndex) {
  const numberStatus = projectNumberingNumberStatusForAsset(asset)
  const appliedNumber = numberStatus.number
  return {
    asset,
    sourceFeature,
    pointNumber: appliedNumber || (numberStatus.suppressOriginal ? '' : paddedMarkerNumber(mapLabelIndex)),
    projectSequenceNumber: appliedNumber || (numberStatus.suppressOriginal ? '' : paddedMarkerNumber(projectSequenceIndex)),
    manualNumberingState: numberStatus.manualState,
    projectName: markerProjectName(asset),
    shotTimestamp: assetShotTimestamp(asset),
    uploadTimestamp: assetUploadTimestamp(asset),
  }
}

function buildMapAssetMarkerItems(assetList = []) {
  const markerItems = []
  let mapLabelIndex = 1
  const projectSequenceCounters = new globalThis.Map()

  for (const asset of assetList) {
    const coordinateInfo = mapAssetCoordinateInfo(asset)
    if (!coordinateInfo) {
      continue
    }

    const projectSequenceKey = assetProjectId(asset) || markerProjectName(asset)
    const projectSequenceIndex = (projectSequenceCounters.get(projectSequenceKey) || 0) + 1
    projectSequenceCounters.set(projectSequenceKey, projectSequenceIndex)

    markerItems.push({
      asset,
      latitude: coordinateInfo.latitude,
      longitude: coordinateInfo.longitude,
      coordinate: coordinateInfo.coordinate,
      mapLabelIndex,
      projectSequenceIndex,
    })
    mapLabelIndex += 1
  }

  return markerItems
}

function buildDisplayMarkerGroups(assetList = []) {
  const markerItems = buildMapAssetMarkerItems(assetList)
    .filter((item) => isAssetPrintSelected(item.asset, assetProjectId(item.asset)))

  if (!markerClusterOptions.value.enabled) {
    return markerItems.map((item) => ({
      items: [item],
      center: {
        latitude: item.latitude,
        longitude: item.longitude,
        coordinate: item.coordinate,
      },
    }))
  }

  const radiusMeters = markerClusterRadiusMeters()
  const groups = []

  for (const item of markerItems) {
    let targetGroup = null

    for (const group of groups) {
      if (distanceMetersBetweenCoordinates(item, group.center) <= radiusMeters) {
        targetGroup = group
        break
      }
    }

    if (!targetGroup) {
      targetGroup = {
        items: [],
        center: {
          latitude: item.latitude,
          longitude: item.longitude,
          coordinate: item.coordinate,
        },
      }
      groups.push(targetGroup)
    }

    targetGroup.items.push(item)
    targetGroup.center = markerDisplayGroupCenter(targetGroup.items)
  }

  return groups
}

function mapDisplayAssets(assetList = []) {
  return (assetList || []).filter((asset) => isAssetPrintSelected(asset, assetProjectId(asset)))
}

function assetCoordinateText(item) {
  if (!isValidMapAsset(item)) {
    return '-'
  }

  const latitude = parseCoordinate(item.latitude)
  const longitude = parseCoordinate(item.longitude)

  return `${latitude.toFixed(6)}, ${longitude.toFixed(6)}`
}

function assetProjectName(item) {
  const projectId = assetProjectId(item)
  return (
    item?.display_project_name ||
    item?.project_name ||
    projects.value.find((project) => Number(project.id) === projectId)?.name ||
    '未知'
  )
}

function assetTrashProjectName(item) {
  const projectId = assetProjectId(item)
  return (
    item?.display_project_name ||
    item?.project_name ||
    projects.value.find((project) => Number(project.id) === projectId)?.name ||
    '原项目不可用'
  )
}

function assetDisplayDate(item) {
  const value = item?.shot_at || item?.created_at
  return value ? formatDate(value) : '无'
}

function gpsBriefText(item) {
  return itemHasGps(item) ? '有' : '无'
}

function assetRemarkText(item) {
  const value = String(item?.remark || '').trim()
  return value || '-'
}

function mapCoordinateKey(item) {
  const latitude = parseCoordinate(item?.latitude)
  const longitude = parseCoordinate(item?.longitude)

  if (latitude === null || longitude === null) {
    return ''
  }

  return `${latitude.toFixed(6)},${longitude.toFixed(6)}`
}

function buildMapAssetGroups(items) {
  const groupMap = new globalThis.Map()

  for (const asset of items || []) {
    if (!isValidMapAsset(asset)) {
      continue
    }

    const latitude = parseCoordinate(asset.latitude)
    const longitude = parseCoordinate(asset.longitude)
    const key = mapCoordinateKey(asset)

    if (!groupMap.has(key)) {
      groupMap.set(key, {
        key,
        latitude,
        longitude,
        coordinate: fromLonLat([longitude, latitude]),
        assets: [],
      })
    }

    groupMap.get(key).assets.push(asset)
  }

  return Array.from(groupMap.values())
}

function featureAssets(feature) {
  if (!feature) {
    return []
  }

  const assetsFromFeature = feature.get('assets')
  if (Array.isArray(assetsFromFeature) && assetsFromFeature.length > 0) {
    return assetsFromFeature
  }

  const singleAsset = feature.get('asset')
  return singleAsset ? [singleAsset] : []
}

function clusteredFeatureAssets(clusterFeature) {
  const clusteredFeatures = clusterFeature?.get('features')

  if (!Array.isArray(clusteredFeatures)) {
    return featureAssets(clusterFeature)
  }

  return clusteredFeatures.flatMap((feature) => featureAssets(feature))
}

function ensureMapMarkerLayer() {
  if (!mapMarkerSource) {
    mapMarkerSource = new VectorSource()
  }

  if (!mapClusterSource) {
    mapClusterSource = new ClusterSource({
      source: mapMarkerSource,
      distance: 52,
      minDistance: 18,
    })
  }

  if (!mapMarkerLayer) {
    mapMarkerLayer = new VectorLayer({
      source: mapMarkerSource,
      style: markerStyleFunction,
    })
  } else if (mapMarkerLayer.getSource() !== mapMarkerSource) {
    mapMarkerLayer.setSource(mapMarkerSource)
  }

  if (mapInstance && !mapInstance.getLayers().getArray().includes(mapMarkerLayer)) {
    mapInstance.addLayer(mapMarkerLayer)
  }

  updateVisibleClusterStats()
}

function ensureManualGpsLayer() {
  if (!manualGpsSource) {
    manualGpsSource = new VectorSource()
  }

  if (!manualGpsLayer) {
    manualGpsLayer = new VectorLayer({
      source: manualGpsSource,
      style: () => manualGpsDraftStyleForCurrentMarkerShape(),
    })
  }

  if (mapInstance && !mapInstance.getLayers().getArray().includes(manualGpsLayer)) {
    mapInstance.addLayer(manualGpsLayer)
  }
}

function clearManualGpsDraftMarker() {
  if (manualGpsSource) {
    manualGpsSource.clear()
  }
}

function updateManualGpsDraftMarker(coordinate) {
  ensureManualGpsLayer()

  if (!manualGpsSource) {
    return
  }

  manualGpsSource.clear()
  const feature = new Feature({
    geometry: new Point(coordinate),
  })
  feature.set('manual_draft', true)
  manualGpsSource.addFeature(feature)
}

function projectNumberingRoadFeatureStyle(feature) {
  const type = feature.get('road_numbering_type')
  if (type === 'line') {
    return new Style({
      stroke: new Stroke({
        color: 'rgba(22, 163, 74, 0.82)',
        width: 2,
        lineDash: [8, 6],
      }),
    })
  }

  const isStart = type === 'start'
  const isWaypoint = type === 'waypoint'
  const label = feature.get('road_numbering_label')
  return new Style({
    image: new CircleStyle({
      radius: isWaypoint ? 10 : 12,
      fill: new Fill({ color: isStart ? '#16a34a' : isWaypoint ? '#f59e0b' : '#dc2626' }),
      stroke: new Stroke({ color: '#ffffff', width: 3 }),
    }),
    text: new Text({
      text: label || (isStart ? '起' : '终'),
      font: isWaypoint ? '800 11px sans-serif' : '800 13px sans-serif',
      fill: new Fill({ color: '#ffffff' }),
      stroke: new Stroke({ color: isStart ? '#166534' : isWaypoint ? '#92400e' : '#991b1b', width: 2 }),
      offsetY: 0,
    }),
  })
}

function ensureProjectNumberingRoadLayer() {
  if (!projectNumberingRoadSource) {
    projectNumberingRoadSource = new VectorSource()
  }

  if (!projectNumberingRoadLayer) {
    projectNumberingRoadLayer = new VectorLayer({
      source: projectNumberingRoadSource,
      style: projectNumberingRoadFeatureStyle,
    })
    projectNumberingRoadLayer.setZIndex(90)
  }

  if (mapInstance && !mapInstance.getLayers().getArray().includes(projectNumberingRoadLayer)) {
    mapInstance.addLayer(projectNumberingRoadLayer)
  }
}

function roadNumberingAssetCoordinate(asset) {
  if (!asset || !isValidMapAsset(asset)) {
    return null
  }

  const latitude = parseCoordinate(asset.latitude)
  const longitude = parseCoordinate(asset.longitude)
  return fromLonLat([longitude, latitude])
}

function updateProjectNumberingRoadOverlay() {
  if (!mapInstance) {
    return
  }

  ensureProjectNumberingRoadLayer()
  if (!projectNumberingRoadSource) {
    return
  }

  projectNumberingRoadSource.clear()
  const projectId = projectNumberingSelectedProjectId.value
  const draft = normalizeProjectNumberingSettings(projectNumberingDraft.value)
  const shouldShow = isProjectNumberingRoadEditingActiveForProject(projectId)
  if (!shouldShow || !projectId) {
    return
  }

  const startAsset = projectNumberingRoadAssetById(draft.roadStartId, projectId)
  const endAsset = projectNumberingRoadAssetById(draft.roadEndId, projectId)
  const startCoordinate = roadNumberingAssetCoordinate(startAsset)
  const endCoordinate = roadNumberingAssetCoordinate(endAsset)
  const waypointCoordinates = normalizeProjectNumberingWaypoints(draft.roadWaypoints)
    .map((waypoint) => fromLonLat([waypoint.longitude, waypoint.latitude]))
  const pathCoordinates = [
    ...(startCoordinate ? [startCoordinate] : []),
    ...waypointCoordinates,
    ...(endCoordinate ? [endCoordinate] : []),
  ]

  if (pathCoordinates.length >= 2) {
    const lineFeature = new Feature({
      geometry: new LineString(pathCoordinates),
    })
    lineFeature.set('road_numbering_type', 'line')
    projectNumberingRoadSource.addFeature(lineFeature)
  }

  if (startCoordinate) {
    const startFeature = new Feature({
      geometry: new Point(startCoordinate),
    })
    startFeature.set('road_numbering_type', 'start')
    projectNumberingRoadSource.addFeature(startFeature)
  }

  waypointCoordinates.forEach((coordinate, index) => {
    const waypointFeature = new Feature({
      geometry: new Point(coordinate),
    })
    waypointFeature.set('road_numbering_type', 'waypoint')
    waypointFeature.set('road_numbering_label', `拐${index + 1}`)
    projectNumberingRoadSource.addFeature(waypointFeature)
  })

  if (endCoordinate) {
    const endFeature = new Feature({
      geometry: new Point(endCoordinate),
    })
    endFeature.set('road_numbering_type', 'end')
    projectNumberingRoadSource.addFeature(endFeature)
  }
}

function setupMapClickHandler() {
  if (!mapInstance || mapClickReady) {
    return
  }

  mapClickReady = true
  const viewport = mapInstance.getViewport?.()
  if (viewport && !markerLabelViewportDblClickHandler) {
    markerLabelViewportDblClickHandler = (event) => {
      resetMarkerLabelManualOffsetFromBrowserEvent(event)
    }
    viewport.addEventListener('dblclick', markerLabelViewportDblClickHandler, true)
  }

  if (viewport && markerLabelViewportPressHandlers.length === 0) {
    markerLabelViewportPressHandlers = [
      ['pointerdown', handleMarkerLabelViewportPress],
      ['mousedown', handleMarkerLabelViewportPress],
      ['touchstart', handleMarkerLabelViewportPress],
    ]
    markerLabelViewportPressHandlers.forEach(([type, handler]) => {
      viewport.addEventListener(type, handler, { capture: true, passive: false })
    })
  }

  mapInstance.on('singleclick', async (event) => {
    if (markerLabelSuppressNextClick) {
      markerLabelSuppressNextClick = false
      return
    }

    if (manualGpsAsset.value) {
      setManualGpsDraftFromMapCoordinate(event.coordinate)
      return
    }

    if (projectNumberingRoadPickMode.value) {
      handleProjectNumberingRoadMapClick(event)
      return
    }

    if (projectNumberingManualActive.value) {
      handleProjectNumberingManualMapClick(event)
      return
    }

    let selectedAssets = []

    mapInstance.forEachFeatureAtPixel(event.pixel, (feature) => {
      const assets = clusteredFeatureAssets(feature)
      if (assets.length > 0) {
        selectedAssets = assets
        return true
      }
      return false
    })

    if (selectedAssets.length > 1) {
      showMapPointGroup(selectedAssets)
    } else if (selectedAssets.length === 1) {
      await focusAssetInSidebarFromMap(selectedAssets[0], { keepZoom: true })
    }
  })

  mapInstance.on('pointerdown', (event) => {
    if (!markerLabelManualOptions.value.enabled || manualGpsAsset.value || projectNumberingRoadPickMode.value) {
      return
    }

    const hit = markerLabelHitAtPixel(event.pixel)
    if (hit) {
      startMarkerLabelDrag(event, hit)
    }
  })

  mapInstance.on('dblclick', (event) => {
    if (resetMarkerLabelManualOffsetFromEvent(event)) {
      return false
    }
    return undefined
  })

  mapInstance.on('pointermove', (event) => {
    const target = mapInstance.getTargetElement()

    if (!target) {
      return
    }

    if (manualGpsAsset.value) {
      target.style.cursor = 'crosshair'
      return
    }

    if (projectNumberingManualActive.value) {
      target.style.cursor = 'crosshair'
      return
    }

    if (projectNumberingRoadPickMode.value) {
      target.style.cursor = 'crosshair'
      return
    }

    if (markerLabelDragState) {
      target.style.cursor = 'grabbing'
      return
    }

    if (markerLabelManualOptions.value.enabled && markerLabelHitAtPixel(event.pixel)) {
      target.style.cursor = 'grab'
      return
    }

    target.style.cursor = mapInstance.hasFeatureAtPixel(event.pixel) ? 'pointer' : ''
  })

  mapInstance.on('moveend', () => {
    updateVisibleClusterStats()
    refreshMarkerLabelAvoidanceLayout()
  })
}

function updateMapMarkers(shouldFit = false) {
  if (!mapInstance) {
    return
  }

  ensureMapMarkerLayer()

  if (!mapMarkerSource) {
    return
  }

  mapMarkerSource.clear()
  const coordinates = []

  for (const group of buildDisplayMarkerGroups(mapAssets.value || [])) {
    const assets = group.items.map((item) => item.asset)
    if (assets.length === 0 || !group.center?.coordinate) {
      continue
    }

    const feature = new Feature({
      geometry: new Point(group.center.coordinate),
    })

    const labelItems = group.items.map((item) => buildMarkerLabelItem(
      item.asset,
      feature,
      item.mapLabelIndex,
      item.projectSequenceIndex,
    ))

    feature.set('asset', assets[0])
    feature.set('assets', assets)
    feature.set('point_count', assets.length)
    feature.set('map_label', group.items[0]?.mapLabelIndex || 1)
    feature.set('project_sequence_label', group.items[0]?.projectSequenceIndex || 1)
    feature.set('marker_label_items', labelItems)
    feature.set('marker_label_key', markerLabelKeyForAssets(assets))
    feature.set('project_numbering_manual_state', projectNumberingManualStateForAssets(assets))
    mapMarkerSource.addFeature(feature)
    group.items.forEach((item) => coordinates.push(item.coordinate))
  }

  if (mapClusterSource) {
    mapClusterSource.refresh()
  }

  refreshMarkerLabelAvoidanceLayout()

  if (shouldFit && coordinates.length > 0) {
    if (coordinates.length === 1) {
      mapInstance.getView().animate({
        center: coordinates[0],
        zoom: 15,
        duration: 350,
      })
    } else {
      mapInstance.getView().fit(boundingExtent(coordinates), {
        padding: [42, 42, 42, 42],
        maxZoom: 17,
        duration: 350,
      })
    }
  }

  updateVisibleClusterStats()
  updateProjectNumberingRoadOverlay()
  refreshMapSize()
}

function fitMapToAssetList(assetList, emptyMessage = '暂无可定位点位。') {
  if (!mapInstance) {
    projectMessage.value = '地图尚未初始化，暂时不能定位。'
    return false
  }

  const coordinates = []

  for (const asset of assetList || []) {
    if (!isValidMapAsset(asset)) {
      continue
    }

    const latitude = parseCoordinate(asset.latitude)
    const longitude = parseCoordinate(asset.longitude)
    coordinates.push(fromLonLat([longitude, latitude]))
  }

  if (coordinates.length === 0) {
    projectMessage.value = emptyMessage
    return false
  }

  if (coordinates.length === 1) {
    mapInstance.getView().animate({
      center: coordinates[0],
      zoom: 15,
      duration: 350,
    })
  } else {
    mapInstance.getView().fit(boundingExtent(coordinates), {
      padding: [42, 42, 42, 42],
      maxZoom: 17,
      duration: 350,
    })
  }

  return true
}

async function zoomToSelectedProjectPoints() {
  if (selectedProjectIdList.value.length === 0) {
    projectMessage.value = '当前未选择任何项目，请先勾选需要显示的项目。'
    return
  }

  await loadMapAssets(null, { fit: false })
  const fitted = fitMapToAssetList(mapDisplayAssets(mapAssets.value))

  if (!fitted) {
    projectMessage.value = '当前已勾选项目暂无可定位点位。'
  }
}

async function zoomToProjectPoints(project) {
  if (!project?.id) {
    return
  }

  try {
    const projectAssets = await fetchMapAssetsForProject(project.id)
    const fitted = fitMapToAssetList(mapDisplayAssets(projectAssets))

    if (!fitted) {
      projectMessage.value = `项目“${project.name}”暂无可定位点位。`
    }
  } catch (error) {
    projectMessage.value = `定位项目点位失败：${error.message}`
  }
}

async function scrollToHighlightedProject() {
  const projectId = Number(currentProject.value?.id)

  if (!projectId) {
    projectMessage.value = '当前没有高亮项目。'
    return
  }

  await nextTick()
  const element = document.querySelector(`[data-project-id="${projectId}"]`)

  if (!element) {
    projectMessage.value = '未找到高亮项目卡片。'
    return
  }

  element.scrollIntoView({
    behavior: 'smooth',
    block: 'center',
  })
  highlightedProjectFlashId.value = projectId
  window.setTimeout(() => {
    if (Number(highlightedProjectFlashId.value) === projectId) {
      highlightedProjectFlashId.value = null
    }
  }, 1400)
}

async function fetchMapAssetsForProject(projectId) {
  const response = await fetch(`${API_BASE}/projects/${projectId}/map-assets`)

  if (!response.ok) {
    const text = await response.text()
    throw new Error(`HTTP ${response.status} ${text}`)
  }

  const data = await response.json()
  return Array.isArray(data)
    ? data.map((item) => ({
        ...item,
        display_project_id: projectId,
        display_project_name: projects.value.find((project) => Number(project.id) === Number(projectId))?.name || '',
      }))
    : []
}

async function loadMapAssets(projectId = null, options = {}) {
  const projectIds = selectedProjectIdList.value

  if (projectIds.length === 0) {
    mapAssets.value = []
    mapAssetsMessage.value = '当前未选择任何项目，请在“项目”标签页勾选需要显示的项目。'
    updateMapMarkers(false)
    return
  }

  mapAssetsLoading.value = true

  try {
    const results = await Promise.all(projectIds.map((id) => fetchMapAssetsForProject(id)))
    mapAssets.value = results.flat()
    const validCount = mapDisplayAssets(mapAssets.value).filter((item) => isValidMapAsset(item)).length
    mapAssetsMessage.value = `地图点位已加载：${validCount} 个有效 GPS 点位，显示范围：${projectIds.length} 个项目。`

    await nextTick()
    updateMapMarkers(options.fit === true)
  } catch (error) {
    mapAssets.value = []
    mapAssetsMessage.value = `地图点位加载失败：${error.message}`
    updateMapMarkers(false)
  } finally {
    mapAssetsLoading.value = false
  }
}

function refreshMapSize() {
  if (!mapInstance) {
    return
  }

  requestAnimationFrame(() => {
    mapInstance?.updateSize()
    scheduleMaplibreSync()
  })

  setTimeout(() => {
    mapInstance?.updateSize()
    scheduleMaplibreSync()
  }, 120)
}

function refreshMapAfterPageResume(reason = 'page-resume') {
  const refresh = (step) => {
    try {
      mapInstance?.updateSize?.()
      mapInstance?.renderSync?.()
      mapInstance?.render?.()
    } catch (error) {
      console.warn('[MapResume] OpenLayers updateSize/render failed', error)
    }

    try {
      maplibreInstance?.resize?.()
      scheduleMaplibreSync(`page-resume-${reason}-${step}`)
      maplibreInstance?.triggerRepaint?.()
    } catch (error) {
      console.warn('[MapResume] MapLibre resize/repaint failed', error)
    }
  }

  requestAnimationFrame(() => refresh('raf'))
  window.setTimeout(() => refresh('100ms'), 100)
  window.setTimeout(() => refresh('500ms'), 500)
}

function handlePageVisibilityChange() {
  if (!document.hidden) {
    refreshMapAfterPageResume('visibilitychange')
  }
}

function handlePageFocus() {
  refreshMapAfterPageResume('focus')
}

function handlePageShow() {
  refreshMapAfterPageResume('pageshow')
}

function refreshMapSizeSoon() {
  nextTick(() => {
    refreshMapSize()
    setTimeout(() => refreshMapSize(), 260)
  })
}

function clampSidebarWidth(width) {
  const viewportWidth = window.innerWidth || SIDEBAR_DEFAULT_WIDTH
  const viewportLimit = Math.max(SIDEBAR_MIN_WIDTH, viewportWidth - 80)
  const dragLimit = Math.max(SIDEBAR_MIN_WIDTH, Math.min(SIDEBAR_MAX_WIDTH, Math.floor(viewportWidth * 0.6), viewportLimit))
  const numericWidth = Number(width)

  if (!Number.isFinite(numericWidth)) {
    return SIDEBAR_DEFAULT_WIDTH
  }

  return Math.round(Math.min(Math.max(numericWidth, SIDEBAR_MIN_WIDTH), dragLimit))
}

function setSidebarWidth(width, { remember = true } = {}) {
  sidebarWidth.value = clampSidebarWidth(width)

  if (remember && !sidebarMaximized.value) {
    sidebarWidthBeforeMaximize.value = sidebarWidth.value
  }
}

function toggleSidebarMaximize() {
  if (!sidebarMaximized.value) {
    sidebarWidthBeforeMaximize.value = sidebarWidth.value
    sidebarMaximized.value = true
  } else {
    sidebarMaximized.value = false
    setSidebarWidth(sidebarWidthBeforeMaximize.value || SIDEBAR_DEFAULT_WIDTH)
  }
}

function stopSidebarResize() {
  if (!sidebarResizing.value) {
    return
  }

  sidebarResizing.value = false
  window.removeEventListener('pointermove', handleSidebarResizeMove)
  window.removeEventListener('pointerup', stopSidebarResize)
  window.removeEventListener('pointercancel', stopSidebarResize)
}

function handleSidebarResizeMove(event) {
  if (!sidebarResizing.value) {
    return
  }

  setSidebarWidth(event.clientX, { remember: false })
  sidebarMaximized.value = false
  sidebarWidthBeforeMaximize.value = sidebarWidth.value
}

function startSidebarResize(event) {
  if (event.button !== undefined && event.button !== 0) {
    return
  }

  sidebarOpen.value = true
  sidebarResizing.value = true
  sidebarMaximized.value = false
  event.preventDefault()
  window.addEventListener('pointermove', handleSidebarResizeMove)
  window.addEventListener('pointerup', stopSidebarResize)
  window.addEventListener('pointercancel', stopSidebarResize)
}

function handleWindowResize() {
  setSidebarWidth(sidebarWidth.value, {
    remember: !sidebarMaximized.value,
  })
  if (remarkDialogOpen.value) {
    const size = getRemarkDialogSize()
    remarkDialogPosition.value = isRemarkDialogPositionInViewport(remarkDialogPosition.value, size)
      ? clampRemarkDialogPosition(remarkDialogPosition.value, size)
      : getDefaultRemarkDialogPosition(size)
  }
  refreshMapSizeSoon()
  refreshPrintPhotoImageMetrics()
}

function resetSidebarWidthState() {
  sidebarMaximized.value = false
  sidebarWidth.value = clampSidebarWidth(SIDEBAR_DEFAULT_WIDTH)
  sidebarWidthBeforeMaximize.value = sidebarWidth.value
}

function toggleSidebar() {
  if (sidebarOpen.value) {
    sidebarOpen.value = false
    resetSidebarWidthState()
  } else {
    resetSidebarWidthState()
    sidebarOpen.value = true
  }
}

function openSidebar() {
  resetSidebarWidthState()
  sidebarOpen.value = true
}

function closeSidebar() {
  sidebarOpen.value = false
  resetSidebarWidthState()
}

function setSidebarTab(tabKey) {
  activeSidebarTab.value = tabKey

  if (!sidebarOpen.value) {
    openSidebar()
  }

  if (tabKey === 'noGps') {
    assetFilter.value = 'no_gps'
  }

  if (tabKey === 'photos' && selectedPhotoProjectId.value) {
    void loadAssets(selectedPhotoProjectId.value)
  }
}

function showPlaceholderMessage(message) {
  mapUiMessage.value = message
  mapUiPanel.value = 'message'
}

function headerPlaceholder(name) {
  showPlaceholderMessage(`${name} 功能入口暂未接入，后续版本可接入账号、权限和多语言系统。`)
}

function currentProjectExportBaseUrl() {
  if (!currentProjectId.value) {
    return ''
  }

  return `${API_BASE}/projects/${currentProjectId.value}/exports`
}

function safeFilenamePart(value, fallback = '项目') {
  const text = String(value || '').trim() || fallback
  return text
    .replace(/[\\/:*?"<>|\r\n\t]+/g, '_')
    .replace(/\s+/g, '_')
    .replace(/^\.+|\.+$/g, '')
    .slice(0, 60) || fallback
}

function exportTimestampForFilename() {
  const now = new Date()
  const pad = (value) => String(value).padStart(2, '0')
  return [
    now.getFullYear(),
    pad(now.getMonth() + 1),
    pad(now.getDate()),
    '_',
    pad(now.getHours()),
    pad(now.getMinutes()),
    pad(now.getSeconds()),
  ].join('')
}

function currentProjectExportFilename(ext, label = '点位导出') {
  const projectName = safeFilenamePart(currentProject.value?.name, `project_${currentProjectId.value || '未选择'}`)
  return `${projectName}_${label}_${exportTimestampForFilename()}.${ext}`
}

function downloadBlobFile(blob, filename) {
  const objectUrl = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = objectUrl
  link.download = filename
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)

  setTimeout(() => URL.revokeObjectURL(objectUrl), 10000)
}

async function parseExportError(response) {
  try {
    const data = await response.json()
    return data?.detail || `导出失败，HTTP 状态码：${response.status}`
  } catch (error) {
    return `导出失败，HTTP 状态码：${response.status}`
  }
}

async function downloadProjectExport(ext, successText, options = {}) {
  if (!currentProjectId.value) {
    showPlaceholderMessage('请先选择一个项目，再执行导出。')
    return
  }

  const requireGps = options.requireGps ?? true
  const exportLabel = options.exportLabel || '点位导出'
  const endpoint = options.endpoint || `points.${ext}`

  if (requireGps && mapPointStats.value.valid < 1) {
    showPlaceholderMessage('当前项目没有可导出的 GPS 点位。请先上传带 GPS 的照片，或在“无GPS”标签中补点后再导出。')
    return
  }

  exportRunning.value = true

  try {
    const response = await fetch(`${currentProjectExportBaseUrl()}/${endpoint}`)

    if (!response.ok) {
      showPlaceholderMessage(await parseExportError(response))
      return
    }

    const blob = await response.blob()
    const filename = currentProjectExportFilename(ext, exportLabel)
    downloadBlobFile(blob, filename)

    const pointLine = requireGps ? `\n导出点位：${mapPointStats.value.valid} 个。` : ''
    showPlaceholderMessage(`${successText}\n\n文件名：${filename}${pointLine}`)
  } catch (error) {
    showPlaceholderMessage(`导出失败：${error?.message || String(error)}。请确认后端 API 容器正在运行。`)
  } finally {
    exportRunning.value = false
  }
}

function qgisSafeXml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&apos;')
}

function buildQgisQmlContent() {
  const projectName = qgisSafeXml(currentProjectName.value)

  return `<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>
<qgis version="3.34" styleCategories="Symbology|Labeling" labelsEnabled="1">
  <renderer-v2 type="singleSymbol" symbollevels="0" enableorderby="0" forceraster="0">
    <symbols>
      <symbol name="0" type="marker" alpha="1" clip_to_extent="1" force_rhr="0">
        <layer class="SimpleMarker" enabled="1" pass="0" locked="0">
          <Option type="Map">
            <Option name="name" type="QString" value="circle"/>
            <Option name="color" type="QString" value="37,99,235,255"/>
            <Option name="outline_color" type="QString" value="255,255,255,255"/>
            <Option name="outline_width" type="QString" value="0.55"/>
            <Option name="outline_width_unit" type="QString" value="MM"/>
            <Option name="size" type="QString" value="3.20"/>
            <Option name="size_unit" type="QString" value="MM"/>
          </Option>
        </layer>
      </symbol>
    </symbols>
  </renderer-v2>
  <labeling type="simple">
    <settings>
      <text-style fieldName="coalesce(&quot;point_no&quot;, &quot;asset_id&quot;)" isExpression="1" fontFamily="Microsoft YaHei" namedStyle="Bold" fontSize="11" fontSizeUnit="Point" fontWeight="75" textColor="15,23,42,255" previewBkgrdColor="#ffffff"/>
      <text-format multilineHeight="1" plussign="0" wrapChar=""/>
      <text-buffer bufferDraw="1" bufferSize="1.15" bufferSizeUnits="MM" bufferColor="255,255,255,255" bufferOpacity="1"/>
      <background shapeDraw="0"/>
      <shadow shadowDraw="0"/>
      <placement placement="1" dist="2.4" distUnits="MM" offsetType="0" xOffset="2.2" yOffset="-2.2" quadOffset="4"/>
      <rendering scaleVisibility="0" fontLimitPixelSize="0" minFeatureSize="0" obstacle="1" zIndex="0"/>
    </settings>
  </labeling>
  <customproperties>
    <Option type="Map">
      <Option name="photo-map-version" type="QString" value="V${APP_VERSION}"/>
      <Option name="photo-map-project" type="QString" value="${projectName}"/>
      <Option name="photo-map-note" type="QString" value="蓝色圆点 + point_no 编号标注；编号右上偏移并带白色描边。"/>
    </Option>
  </customproperties>
</qgis>
`
}

function buildQgisReadmeContent() {
  const now = new Date().toLocaleString('zh-CN', { hour12: false })

  return `工程照片地图管理系统 | QGIS 点位导出使用说明

一、项目导出信息
- 项目名称：${currentProjectName.value}
- 项目编号：${currentProject.value?.code || '-'}
- 项目 ID：${currentProjectId.value || '-'}
- 可导出 GPS 点位数量：${mapPointStats.value.valid}
- 说明生成时间：${now}
- 系统版本：V${APP_VERSION}

二、建议导出的文件
1. GeoJSON / QGIS 图层：项目名称_点位导出_日期时间.geojson
   - 推荐直接拖入 QGIS。
   - 坐标为 WGS84 经纬度，GeoJSON 坐标顺序为 longitude, latitude。

2. CSV 点位表：项目名称_点位导出_日期时间.csv
   - 可用 Excel 打开。
   - 在 QGIS 中作为分隔文本图层加载时，经度字段选 longitude，纬度字段选 latitude。

3. QGIS 样式文件：项目名称_QGIS样式_日期时间.qml
   - 先导入 GeoJSON 图层，再给该图层加载 QML 样式。
   - 样式会将点位显示为蓝色圆点，并优先用 point_no 字段显示编号。
   - 如果 point_no 为空，样式会尝试使用 asset_id 作为备用标注。
   - 编号字体已加大，并带白色描边，位置在点位右上方，适合打印时查看。

三、QGIS 推荐操作步骤
1. 打开 QGIS。
2. 先加载 OpenStreetMap 或其他底图。
3. 将 .geojson 文件拖入 QGIS。
4. 在左侧图层列表中右键点位图层。
5. 选择“属性” → “符号化” → “样式” → “加载样式”。
6. 选择同一批导出的 .qml 文件。
7. 如编号仍不明显，可进入“标注”页，把字号再调大，或调整偏移位置。
8. 保存 QGIS 工程文件 .qgz，作为本项目制图工程。

四、主要字段说明
- point_no：导出点位序号，建议用于地图编号标注。
- label：点位标签，通常为“序号 + 文件名”。
- asset_id：系统内部照片 ID。
- project_id：系统内部项目 ID。
- project_name：项目名称。
- filename：照片文件名。
- longitude：经度。
- latitude：纬度。
- gps_source：GPS 来源，常见值为 exif、manual_add、manual_update。
- gps_status：GPS 状态。

五、注意事项
- 正式归档时，建议优先使用“一键导出 QGIS 资料包 ZIP”。
- ZIP 内应包含 CSV、GeoJSON、QML 和本说明 TXT。
- 一旦开始真实工作试用，请注意备份数据库和上传原图目录。
`
}

function downloadTextFile(content, filename, mime = 'text/plain;charset=utf-8') {
  downloadBlobFile(new Blob([content], { type: mime }), filename)
}

async function fetchProjectExportBlob(endpoint) {
  const response = await fetch(`${currentProjectExportBaseUrl()}/${endpoint}`)

  if (!response.ok) {
    throw new Error(await parseExportError(response))
  }

  return response.blob()
}

function crc32ForBytes(bytes) {
  let crc = 0xffffffff
  for (let i = 0; i < bytes.length; i += 1) {
    crc ^= bytes[i]
    for (let j = 0; j < 8; j += 1) {
      crc = (crc >>> 1) ^ (0xedb88320 & -(crc & 1))
    }
  }
  return (crc ^ 0xffffffff) >>> 0
}

function uint16(value) {
  return [value & 255, (value >>> 8) & 255]
}

function uint32(value) {
  return [value & 255, (value >>> 8) & 255, (value >>> 16) & 255, (value >>> 24) & 255]
}

function createStoreZipBlob(files) {
  const encoder = new TextEncoder()
  const localParts = []
  const centralParts = []
  let offset = 0

  files.forEach((file) => {
    const nameBytes = encoder.encode(file.name)
    const dataBytes = file.data instanceof Uint8Array ? file.data : encoder.encode(String(file.data ?? ''))
    const crc = crc32ForBytes(dataBytes)
    const localHeader = new Uint8Array([
      ...uint32(0x04034b50),
      ...uint16(20),
      ...uint16(0x0800),
      ...uint16(0),
      ...uint16(0),
      ...uint16(0),
      ...uint32(crc),
      ...uint32(dataBytes.length),
      ...uint32(dataBytes.length),
      ...uint16(nameBytes.length),
      ...uint16(0),
    ])

    localParts.push(localHeader, nameBytes, dataBytes)

    const centralHeader = new Uint8Array([
      ...uint32(0x02014b50),
      ...uint16(20),
      ...uint16(20),
      ...uint16(0x0800),
      ...uint16(0),
      ...uint16(0),
      ...uint16(0),
      ...uint32(crc),
      ...uint32(dataBytes.length),
      ...uint32(dataBytes.length),
      ...uint16(nameBytes.length),
      ...uint16(0),
      ...uint16(0),
      ...uint16(0),
      ...uint16(0),
      ...uint32(0),
      ...uint32(offset),
    ])

    centralParts.push(centralHeader, nameBytes)
    offset += localHeader.length + nameBytes.length + dataBytes.length
  })

  const centralOffset = offset
  const centralSize = centralParts.reduce((sum, part) => sum + part.length, 0)
  const endHeader = new Uint8Array([
    ...uint32(0x06054b50),
    ...uint16(0),
    ...uint16(0),
    ...uint16(files.length),
    ...uint16(files.length),
    ...uint32(centralSize),
    ...uint32(centralOffset),
    ...uint16(0),
  ])

  return new Blob([...localParts, ...centralParts, endHeader], { type: 'application/zip' })
}

function downloadCurrentProjectCsv() {
  downloadProjectExport('csv', 'CSV 点位表已生成，可用 Excel 打开，也可在 QGIS 中按 longitude / latitude 字段加载。')
}

function downloadCurrentProjectGeoJson() {
  downloadProjectExport('geojson', 'GeoJSON / QGIS 图层已生成，可直接拖入 QGIS 显示照片点位。')
}

function downloadCurrentProjectQgisStyle() {
  if (!currentProjectId.value) {
    showPlaceholderMessage('请先选择一个项目，再导出 QGIS 样式。')
    return
  }

  const filename = currentProjectExportFilename('qml', 'QGIS样式')
  downloadTextFile(buildQgisQmlContent(), filename, 'application/xml;charset=utf-8')
  showPlaceholderMessage(`QGIS 样式文件已生成。导入 GeoJSON 图层后，请在 QGIS 中给该图层加载这个 QML 文件。\n\n文件名：${filename}\n样式：蓝色圆点、point_no 编号、白色描边、右上偏移。`)
}

function downloadCurrentProjectQgisReadme() {
  if (!currentProjectId.value) {
    showPlaceholderMessage('请先选择一个项目，再导出 QGIS 使用说明。')
    return
  }

  const filename = currentProjectExportFilename('txt', 'QGIS使用说明')
  downloadTextFile(buildQgisReadmeContent(), filename)
  showPlaceholderMessage(`QGIS 使用说明已生成。建议和 CSV、GeoJSON、QML 放在同一个目录。\n\n文件名：${filename}`)
}

async function downloadCurrentProjectQgisPackage() {
  if (!currentProjectId.value) {
    showPlaceholderMessage('请先选择一个项目，再导出 QGIS 资料包。')
    return
  }

  if (mapPointStats.value.valid < 1) {
    showPlaceholderMessage('当前项目没有可导出的 GPS 点位。请先上传带 GPS 的照片，或在“无GPS”标签中补点后再导出。')
    return
  }

  exportRunning.value = true

  try {
    const [csvBlob, geoJsonBlob] = await Promise.all([
      fetchProjectExportBlob('points.csv'),
      fetchProjectExportBlob('points.geojson'),
    ])

    const encoder = new TextEncoder()
    const qmlName = currentProjectExportFilename('qml', 'QGIS样式')
    const txtName = currentProjectExportFilename('txt', 'QGIS使用说明')
    const csvName = currentProjectExportFilename('csv', '点位导出')
    const geoJsonName = currentProjectExportFilename('geojson', '点位导出')
    const zipName = currentProjectExportFilename('zip', 'QGIS资料包')

    const zipBlob = createStoreZipBlob([
      { name: csvName, data: new Uint8Array(await csvBlob.arrayBuffer()) },
      { name: geoJsonName, data: new Uint8Array(await geoJsonBlob.arrayBuffer()) },
      { name: qmlName, data: encoder.encode(buildQgisQmlContent()) },
      { name: txtName, data: encoder.encode(buildQgisReadmeContent()) },
    ])

    downloadBlobFile(zipBlob, zipName)
    showPlaceholderMessage(`QGIS 资料包已生成。压缩包内包含 CSV、GeoJSON、QML 样式和 TXT 使用说明。\n\n文件名：${zipName}\n导出点位：${mapPointStats.value.valid} 个。`)
  } catch (error) {
    showPlaceholderMessage(`QGIS 资料包导出失败：${error?.message || String(error)}。请确认后端 API 容器正在运行。`)
  } finally {
    exportRunning.value = false
  }
}

function waitForMs(ms) {
  return new Promise((resolve) => {
    window.setTimeout(resolve, ms)
  })
}

function waitForOpenLayersRenderComplete(timeoutMs = 1200) {
  return new Promise((resolve) => {
    if (!mapInstance?.once) {
      window.setTimeout(resolve, Math.min(timeoutMs, 240))
      return
    }

    let settled = false
    let renderCompleteKey = null
    const finish = () => {
      if (settled) {
        return
      }
      settled = true
      if (renderCompleteKey) {
        unByKey(renderCompleteKey)
      }
      resolve()
    }

    renderCompleteKey = mapInstance.once('rendercomplete', finish)
    window.setTimeout(finish, timeoutMs)
    mapInstance.render?.()
  })
}

function maplibrePrintDebug(message, payload = undefined) {
  if (payload === undefined) {
    console.log(`[MapLibrePrintDebug] ${message}`)
    return
  }

  console.log(`[MapLibrePrintDebug] ${message}`, payload)
}

function maplibrePrintWarn(message, payload = undefined) {
  if (payload === undefined) {
    console.warn(`[MapLibrePrintDebug] ${message}`)
    return
  }

  console.warn(`[MapLibrePrintDebug] ${message}`, payload)
}

function mapPrintDpiDebug(message, payload = undefined) {
  if (payload === undefined) {
    console.log(`[MapPrintDpiDebug] ${message}`)
    return
  }

  console.log(`[MapPrintDpiDebug] ${message}`, payload)
}

function mapPrintDpiWarn(message, payload = undefined) {
  if (payload === undefined) {
    console.warn(`[MapPrintDpiDebug] ${message}`)
    return
  }

  console.warn(`[MapPrintDpiDebug] ${message}`, payload)
}

function printScaleDebug(message, payload = undefined) {
  if (payload === undefined) {
    console.log(`[PrintScaleDebug] ${message}`)
    return
  }

  console.log(`[PrintScaleDebug] ${message}`, payload)
}

function printScaleWarn(message, payload = undefined) {
  if (payload === undefined) {
    console.warn(`[PrintScaleDebug] ${message}`)
    return
  }

  console.warn(`[PrintScaleDebug] ${message}`, payload)
}

function printMapDebug(message, payload = undefined) {
  if (payload === undefined) {
    console.log(`[PrintMapDebug] ${message}`)
    return
  }

  console.log(`[PrintMapDebug] ${message}`, payload)
}

function ensurePrintMapProjectSelection() {
  const selectedId = Number(printMapProjectId.value)
  if (selectedId && projects.value.some((project) => Number(project.id) === selectedId)) {
    return selectedId
  }

  const fallbackId = Number(currentProjectId.value || projects.value[0]?.id || 0)
  printMapProjectId.value = fallbackId || null
  return Number(printMapProjectId.value) || null
}

async function handlePrintMapProjectChange() {
  const projectId = ensurePrintMapProjectSelection()
  const project = projects.value.find((item) => Number(item.id) === Number(projectId))
  if (project) {
    currentProject.value = project
    if (projectId && !selectedProjectIds.value.has(Number(projectId))) {
      selectedProjectIds.value = new Set([...selectedProjectIds.value, Number(projectId)])
      await loadMapAssets(null, { fit: false })
    }
  }
  printMapPreviewZoomOffset.value = 0
  schedulePrintMapPreviewRefresh()
}

function adjustPrintMapPreviewZoom(delta) {
  const nextValue = Math.max(-4, Math.min(4, Number(printMapPreviewZoomOffset.value || 0) + Number(delta || 0)))
  if (nextValue === printMapPreviewZoomOffset.value) {
    return
  }

  printMapPreviewZoomOffset.value = nextValue
  schedulePrintMapPreviewRefresh()
}

function loadImageFromDataUrl(dataUrl) {
  return new Promise((resolve, reject) => {
    const image = new Image()
    image.onload = () => resolve(image)
    image.onerror = () => reject(new Error('Image data failed to load.'))
    image.src = dataUrl
  })
}

function printMapPaperSizeMm() {
  const paperSize = String(printMapOptions.value.paperSize || 'A4').toUpperCase()
  const landscape = printMapOptions.value.orientation !== 'portrait'
  const base = paperSize === 'A3'
    ? { width: 297, height: 420 }
    : { width: 210, height: 297 }

  return landscape
    ? { width: base.height, height: base.width }
    : base
}

function printMapTargetAspect() {
  const paper = printMapPaperSizeMm()
  const horizontalPadding = 8
  const verticalPadding = 7.5
  const headerHeight = printMapOptions.value.showTitle ? 5 : 0
  const mapGap = printMapOptions.value.showTitle ? 2.5 : 0
  const width = Math.max(1, paper.width - horizontalPadding)
  const height = Math.max(1, paper.height - verticalPadding - headerHeight - mapGap)

  return width / height
}

function printMapCaptureCssSize(mapSize) {
  const width = Math.max(320, Math.round(Number(mapSize?.[0]) || 1024))
  const height = Math.max(240, Math.round(Number(mapSize?.[1]) || 768))
  const targetAspect = printMapTargetAspect()
  const currentAspect = width / height

  if (!Number.isFinite(targetAspect) || targetAspect <= 0) {
    return { width, height, targetAspect: currentAspect }
  }

  if (currentAspect > targetAspect) {
    return {
      width,
      height: Math.max(240, Math.round(width / targetAspect)),
      targetAspect,
    }
  }

  return {
    width: Math.max(320, Math.round(height * targetAspect)),
    height,
    targetAspect,
  }
}

function expandExtentToAspect(extent, targetAspect) {
  if (!Array.isArray(extent) || extent.length < 4 || !Number.isFinite(targetAspect) || targetAspect <= 0) {
    return extent
  }

  const [minX, minY, maxX, maxY] = extent.map((value) => Number(value))
  const width = maxX - minX
  const height = maxY - minY

  if (![minX, minY, maxX, maxY, width, height].every(Number.isFinite) || width <= 0 || height <= 0) {
    return extent
  }

  const centerX = (minX + maxX) / 2
  const centerY = (minY + maxY) / 2
  const currentAspect = width / height

  if (currentAspect > targetAspect) {
    const expandedHeight = width / targetAspect
    const halfHeight = expandedHeight / 2
    return [minX, centerY - halfHeight, maxX, centerY + halfHeight]
  }

  const expandedWidth = height * targetAspect
  const halfWidth = expandedWidth / 2
  return [centerX - halfWidth, minY, centerX + halfWidth, maxY]
}

function padPrintMapExtent(extent, paddingRatio = 0.14) {
  if (!Array.isArray(extent) || extent.length < 4) {
    return extent
  }

  const [minX, minY, maxX, maxY] = extent.map((value) => Number(value))
  const width = maxX - minX
  const height = maxY - minY
  if (![minX, minY, maxX, maxY, width, height].every(Number.isFinite)) {
    return extent
  }

  if (width <= 0 || height <= 0) {
    const view = mapInstance?.getView?.()
    const singlePointResolution = view?.getResolutionForZoom?.(SINGLE_ASSET_FOCUS_ZOOM) || view?.getResolution?.() || 1
    const singlePointBuffer = Math.max(120, singlePointResolution * 240)
    return [
      minX - singlePointBuffer,
      minY - singlePointBuffer,
      maxX + singlePointBuffer,
      maxY + singlePointBuffer,
    ]
  }

  const padX = Math.max(width * paddingRatio, 80)
  const padY = Math.max(height * paddingRatio, 80)
  return [minX - padX, minY - padY, maxX + padX, maxY + padY]
}

function printMapCandidateAssetsForRange(range) {
  const normalizedRange = normalizePrintMapRange(range)
  const selectedValidAssets = mapDisplayAssets(mapAssets.value).filter((asset) => isValidMapAsset(asset))

  if (normalizedRange === 'current_project') {
    const projectId = Number(printMapSelectedProjectId.value || currentProjectId.value)
    if (!projectId) {
      throw new Error('请先选择项目，再打印当前项目全部点位。')
    }

    return selectedValidAssets.filter((asset) => Number(assetProjectId(asset)) === projectId)
  }

  if (normalizedRange === 'all_projects') {
    return selectedValidAssets
  }

  return selectedValidAssets
}

function extentFromPrintMapAssets(assetList) {
  const coordinates = (assetList || [])
    .map((asset) => mapAssetCoordinateInfo(asset)?.coordinate)
    .filter((coordinate) => Array.isArray(coordinate) && coordinate.length >= 2)

  if (coordinates.length === 0) {
    return null
  }

  return padPrintMapExtent(boundingExtent(coordinates))
}

function resolvePrintMapCaptureTarget(originalExtent) {
  const normalizedRange = normalizePrintMapRange(printMapOptions.value.range)
  const candidateAssets = printMapCandidateAssetsForRange(normalizedRange)

  if (normalizedRange === 'current_view') {
    const visibleAssets = candidateAssets.filter((asset) => {
      const coordinate = mapAssetCoordinateInfo(asset)?.coordinate
      return coordinate && containsCoordinate(originalExtent, coordinate)
    })
    return {
      range: normalizedRange,
      extent: originalExtent,
      pointCount: visibleAssets.length,
    }
  }

  if (candidateAssets.length < 1) {
    throw new Error(normalizedRange === 'current_project'
      ? '当前项目没有可打印的 GPS 点位。'
      : '没有可打印的 GPS 点位。')
  }

  const extent = extentFromPrintMapAssets(candidateAssets)
  if (!extent) {
    throw new Error(normalizedRange === 'current_project'
      ? '当前项目没有可打印的 GPS 点位。'
      : '没有可打印的 GPS 点位。')
  }

  return {
    range: normalizedRange,
    extent,
    pointCount: candidateAssets.length,
  }
}

async function enterPrintMapCaptureView() {
  if (!mapInstance || !mapTarget.value) {
    return {
      restore: async () => {},
      rangeTarget: {
        range: normalizePrintMapRange(printMapOptions.value.range),
        extent: null,
        pointCount: 0,
      },
      scaleInfo: mapScaleInfoForPreview(),
    }
  }

  const view = mapInstance.getView()
  const originalTarget = mapInstance.getTargetElement?.() || mapTarget.value
  const originalSize = mapInstance.getSize?.() || [1024, 768]
  const captureSize = printMapCaptureCssSize(originalSize)
  const originalState = {
    center: view.getCenter()?.slice?.() || view.getCenter(),
    zoom: view.getZoom(),
    resolution: view.getResolution(),
    rotation: view.getRotation?.() || 0,
  }
  const originalExtent = view.calculateExtent(originalSize)
  const rangeTarget = resolvePrintMapCaptureTarget(originalExtent)
  const expandedExtent = expandExtentToAspect(rangeTarget.extent || originalExtent, captureSize.targetAspect)
  const offscreenContainer = document.createElement('div')
  offscreenContainer.className = 'print-map-capture-offscreen'
  offscreenContainer.style.width = `${captureSize.width}px`
  offscreenContainer.style.height = `${captureSize.height}px`
  document.body.appendChild(offscreenContainer)

  printMapDebug('print capture expanded bounds', {
    originalSize,
    captureSize,
    targetAspect: captureSize.targetAspect,
    range: rangeTarget.range,
    pointCount: rangeTarget.pointCount,
    previewZoomOffset: printMapPreviewZoomOffset.value,
    originalExtent,
    rangeExtent: rangeTarget.extent,
    expandedExtent,
  })

  mapInstance.setTarget(offscreenContainer)
  mapInstance.updateSize()
  view.fit(expandedExtent, {
    size: [captureSize.width, captureSize.height],
    padding: [0, 0, 0, 0],
    duration: 0,
  })
  const previewZoomOffset = Number(printMapPreviewZoomOffset.value) || 0
  if (previewZoomOffset && view.getZoom && view.setZoom) {
    const fittedZoom = Number(view.getZoom())
    if (Number.isFinite(fittedZoom)) {
      view.setZoom(Math.max(0, fittedZoom + previewZoomOffset))
    }
  }
  refreshMarkerLabelAvoidanceLayout()
  syncMaplibreToOpenLayers('print-capture-fit')
  mapInstance.renderSync()
  await waitForOpenLayersRenderComplete(1600)
  await waitForMs(120)
  const scaleInfo = mapScaleInfoForPreview()

  return {
    rangeTarget,
    scaleInfo,
    restore: async () => {
      if (Number.isFinite(originalState.rotation) && view.setRotation) {
        view.setRotation(originalState.rotation)
      }
      if (Array.isArray(originalState.center)) {
        view.setCenter(originalState.center)
      }
      if (Number.isFinite(originalState.resolution)) {
        view.setResolution(originalState.resolution)
      } else if (Number.isFinite(originalState.zoom)) {
        view.setZoom(originalState.zoom)
      }

      mapInstance?.setTarget(originalTarget)
      mapInstance?.updateSize()
      offscreenContainer.remove()
      await nextTick()
      refreshMarkerLabelAvoidanceLayout()
      mapInstance?.renderSync?.()
      scheduleMaplibreSync('print-capture-restore')
    },
  }
}

function printScaleWaitOptions(scale) {
  const normalized = normalizePrintMapScale(scale)
  if (normalized >= 8) {
    return {
      timeoutMs: 60000,
      softResolveMs: 2600,
      finalRenderWaitMs: 1200,
    }
  }

  if (normalized >= 4) {
    return {
      timeoutMs: 30000,
      softResolveMs: 1600,
      finalRenderWaitMs: 700,
    }
  }

  return {
    timeoutMs: 16000,
    softResolveMs: 900,
    finalRenderWaitMs: 260,
  }
}

function createPrintScaleFailureMessage(scale) {
  const normalized = normalizePrintMapScale(scale)
  if (normalized === 8) {
    return '8x 高清生成失败，可切换 4x 重试。'
  }
  if (normalized === 4) {
    return '4x 高清生成失败，可切换 2x 重试。'
  }
  return `${normalized}x 地图生成失败，请稍后重试。`
}

function cloneCurrentMaplibreStyleForPrint() {
  const style = maplibreInstance?.getStyle?.()
  if (!style?.sources || !Array.isArray(style?.layers)) {
    return null
  }

  return JSON.parse(JSON.stringify(style))
}

function waitForOffscreenMaplibreReady(map, timeoutMs = 12000, softResolveMs = 850) {
  return new Promise((resolve, reject) => {
    let settled = false
    let loadSeen = false
    let renderSeen = false
    let idleSeen = false
    let timeoutId = null
    let softResolveId = null

    const cleanup = () => {
      if (timeoutId) {
        window.clearTimeout(timeoutId)
        timeoutId = null
      }
      if (softResolveId) {
        window.clearTimeout(softResolveId)
        softResolveId = null
      }
      try {
        map.off?.('load', handleLoad)
        map.off?.('render', handleRender)
        map.off?.('idle', handleIdle)
        map.off?.('error', handleError)
      } catch {
        // Ignore listener cleanup errors from a map that is already being removed.
      }
    }

    const settle = (value, isError = false) => {
      if (settled) {
        return
      }
      settled = true
      cleanup()
      if (isError) {
        reject(value)
      } else {
        resolve(value)
      }
    }

    const scheduleSoftResolve = (reason) => {
      if (softResolveId) {
        return
      }
      softResolveId = window.setTimeout(() => {
        settle({
          reason,
          loadSeen,
          renderSeen,
          idleSeen,
        })
      }, softResolveMs)
    }

    function handleLoad() {
      loadSeen = true
      mapPrintDpiDebug('offscreen map load event')
      scheduleSoftResolve('load')
    }

    function handleRender() {
      renderSeen = true
      if (loadSeen) {
        scheduleSoftResolve('render-after-load')
      }
    }

    function handleIdle() {
      idleSeen = true
      settle({
        reason: 'idle',
        loadSeen,
        renderSeen,
        idleSeen,
      })
    }

    function handleError(event) {
      const error = event?.error
      const message = `${error?.name || ''} ${error?.message || ''}`.toLowerCase()
      if (loadSeen || message.includes('abort') || message.includes('cancel')) {
        mapPrintDpiWarn('offscreen map non-fatal error', {
          name: error?.name,
          message: error?.message,
          status: error?.status || error?.statusCode,
        })
        return
      }

      settle(error || new Error('Offscreen MapLibre map failed before load.'), true)
    }

    map.on?.('load', handleLoad)
    map.on?.('render', handleRender)
    map.on?.('idle', handleIdle)
    map.on?.('error', handleError)

    timeoutId = window.setTimeout(() => {
      if (loadSeen || renderSeen) {
        settle({
          reason: 'timeout-with-render',
          loadSeen,
          renderSeen,
          idleSeen,
        })
        return
      }

      settle(new Error('Offscreen MapLibre capture timeout.'), true)
    }, timeoutMs)

    try {
      if (map.loaded?.()) {
        handleLoad()
      }
      map.triggerRepaint?.()
    } catch (error) {
      settle(error, true)
    }
  })
}

async function captureOffscreenVectorBasemapAtScale(scale, width, height) {
  const maplibregl = await loadMaplibre()
  const style = cloneCurrentMaplibreStyleForPrint()
  if (!style) {
    throw new Error('Current MapLibre style is unavailable for print capture.')
  }

  const view = currentMaplibreView()
  const waitOptions = printScaleWaitOptions(scale)
  const cssWidth = Math.round(width)
  const cssHeight = Math.round(height)
  const expectedPixelWidth = Math.round(width * scale)
  const expectedPixelHeight = Math.round(height * scale)
  const estimatedPixels = expectedPixelWidth * expectedPixelHeight
  const offscreenContainer = document.createElement('div')
  offscreenContainer.className = 'print-maplibre-offscreen'
  offscreenContainer.style.width = `${cssWidth}px`
  offscreenContainer.style.height = `${cssHeight}px`
  document.body.appendChild(offscreenContainer)

  let offscreenMap = null
  try {
    mapPrintDpiDebug('start high dpi print capture', {
      selectedScale: normalizePrintMapScale(printMapOptions.value.renderScale),
      actualScale: scale,
      printCssWidth: width,
      printCssHeight: height,
      offscreenCssWidth: cssWidth,
      offscreenCssHeight: cssHeight,
      canvasPixelWidth: expectedPixelWidth,
      canvasPixelHeight: expectedPixelHeight,
      estimatedPixels,
      activeBasemap: activeBasemap.value,
      center: view.center,
      zoom: view.zoom,
      bounds: mapInstance?.getView?.()?.calculateExtent?.(mapInstance.getSize?.()),
      pixelRatioMode: true,
      styleScaleMode: false,
    })
    printScaleDebug('capture attempt', {
      selectedScale: normalizePrintMapScale(printMapOptions.value.renderScale),
      actualScale: scale,
      downgraded: false,
      downgradeReason: '',
      outputCssWidth: cssWidth,
      outputCssHeight: cssHeight,
      finalCanvasWidth: expectedPixelWidth,
      finalCanvasHeight: expectedPixelHeight,
      estimatedPixels,
      timeoutMs: waitOptions.timeoutMs,
      softResolveMs: waitOptions.softResolveMs,
      activeBasemap: activeBasemap.value,
    })

    offscreenMap = new maplibregl.Map({
      container: offscreenContainer,
      style,
      center: view.center,
      zoom: view.zoom,
      minZoom: 0,
      maxZoom: 24,
      interactive: false,
      attributionControl: false,
      bearing: 0,
      pitch: 0,
      renderWorldCopies: false,
      preserveDrawingBuffer: true,
      pixelRatio: scale,
    })
    disableMaplibreInteractions(offscreenMap)
    await waitForOffscreenMaplibreReady(offscreenMap, waitOptions.timeoutMs, waitOptions.softResolveMs)
    offscreenMap.resize?.()
    offscreenMap.jumpTo?.({
      center: view.center,
      zoom: view.zoom,
      bearing: 0,
      pitch: 0,
    })
    offscreenMap.triggerRepaint?.()
    await waitForMs(waitOptions.finalRenderWaitMs)

    const canvas = offscreenMap.getCanvas?.()
    const canvasWidth = canvas?.width || canvas?.clientWidth || 0
    const canvasHeight = canvas?.height || canvas?.clientHeight || 0
    if (!canvas || !canvasWidth || !canvasHeight) {
      throw new Error('Offscreen MapLibre canvas size is empty.')
    }

    const dataUrl = canvas.toDataURL('image/png')
    if (!dataUrl || dataUrl === 'data:,' || dataUrl.length < 128) {
      throw new Error('Offscreen MapLibre capture returned empty image data.')
    }
    mapPrintDpiDebug('capture success', {
      selectedScale: normalizePrintMapScale(printMapOptions.value.renderScale),
      actualScale: scale,
      printCssWidth: width,
      printCssHeight: height,
      offscreenCssWidth: cssWidth,
      offscreenCssHeight: cssHeight,
      canvasPixelWidth: canvasWidth,
      canvasPixelHeight: canvasHeight,
      canvasSize: [canvasWidth, canvasHeight],
      activeBasemap: activeBasemap.value,
      center: view.center,
      zoom: view.zoom,
      bounds: mapInstance?.getView?.()?.calculateExtent?.(mapInstance.getSize?.()),
      pixelRatioMode: true,
      styleScaleMode: false,
    })
    printScaleDebug('capture success', {
      selectedScale: normalizePrintMapScale(printMapOptions.value.renderScale),
      actualScale: scale,
      downgraded: false,
      downgradeReason: '',
      outputCssWidth: cssWidth,
      outputCssHeight: cssHeight,
      finalCanvasWidth: canvasWidth,
      finalCanvasHeight: canvasHeight,
      estimatedPixels: canvasWidth * canvasHeight,
      success: true,
      activeBasemap: activeBasemap.value,
    })
    return dataUrl
  } catch (error) {
    printScaleWarn('capture failed', {
      selectedScale: normalizePrintMapScale(printMapOptions.value.renderScale),
      actualScale: scale,
      downgraded: false,
      downgradeReason: error?.message || String(error),
      outputCssWidth: cssWidth,
      outputCssHeight: cssHeight,
      finalCanvasWidth: expectedPixelWidth,
      finalCanvasHeight: expectedPixelHeight,
      estimatedPixels,
      success: false,
      activeBasemap: activeBasemap.value,
      error,
    })
    throw error
  } finally {
    if (offscreenMap) {
      try {
        offscreenMap.remove()
      } catch (error) {
        mapPrintDpiWarn('offscreen map cleanup failed', { error })
      }
    }
    offscreenContainer.remove()
  }
}

async function captureHighDpiVectorBasemapForPrint(width, height, requestedScale) {
  const scale = normalizePrintMapScale(requestedScale)
  const dataUrl = await captureOffscreenVectorBasemapAtScale(scale, width, height)
  return {
    dataUrl,
    actualScale: scale,
    requestedScale: scale,
    downgraded: false,
    downgradeReason: '',
  }
}

async function waitForMaplibreRenderForPrint() {
  if (!maplibreInstance) {
    return
  }

  try {
    maplibreInstance.resize?.()
    syncMaplibreToOpenLayers('print-capture')
    maplibreInstance.triggerRepaint?.()
  } catch (error) {
    maplibrePrintWarn('render preparation failed', { error })
  }

  await new Promise((resolve) => {
    let settled = false
    const done = () => {
      if (settled) {
        return
      }
      settled = true
      resolve()
    }

    try {
      maplibreInstance.once?.('render', done)
      window.setTimeout(done, 260)
    } catch (error) {
      maplibrePrintWarn('render wait failed', { error })
      done()
    }
  })
}

async function captureCurrentVectorBasemapForPrint() {
  const snapshot = maplibreContainerSnapshot()
  maplibrePrintDebug('capture vector basemap start', {
    activeBasemap: activeBasemap.value,
    canvasWidth: snapshot.canvasWidth,
    canvasHeight: snapshot.canvasHeight,
  })

  if (!isVectorBasemapKey(activeBasemap.value)) {
    maplibrePrintDebug('capture vector basemap failed', {
      activeBasemap: activeBasemap.value,
      reason: 'active basemap is not vector',
    })
    return null
  }

  if (!maplibreInstance) {
    maplibrePrintDebug('capture vector basemap failed', {
      activeBasemap: activeBasemap.value,
      reason: 'maplibre instance is unavailable',
    })
    return null
  }

  const canvas = maplibreInstance.getCanvas?.()
  const width = canvas?.width || canvas?.clientWidth || 0
  const height = canvas?.height || canvas?.clientHeight || 0

  if (!canvas || !width || !height) {
    maplibrePrintDebug('capture vector basemap failed', {
      activeBasemap: activeBasemap.value,
      canvasWidth: width,
      canvasHeight: height,
      reason: 'canvas size is empty',
    })
    return null
  }

  try {
    await waitForMaplibreRenderForPrint()
    const dataUrl = canvas.toDataURL('image/png')
    maplibrePrintDebug('capture vector basemap success', {
      activeBasemap: activeBasemap.value,
      canvasWidth: width,
      canvasHeight: height,
    })
    return dataUrl
  } catch (error) {
    maplibrePrintWarn('capture vector basemap failed', {
      activeBasemap: activeBasemap.value,
      canvasWidth: width,
      canvasHeight: height,
      reason: error?.message || String(error),
      error,
    })
    return null
  }
}

async function captureCurrentMapImageLegacy() {
  if (!mapInstance) {
    throw new Error('地图尚未初始化。')
  }

  refreshMarkerLabelAvoidanceLayout()
  printMapDebug('print render start', printMapStateSnapshot({
    legacyCapture: true,
  }))
  mapInstance.renderSync()
  await waitForMs(180)

  const size = mapInstance.getSize()
  if (!size || size.length < 2 || !size[0] || !size[1]) {
    throw new Error('地图尺寸异常，无法生成预览。')
  }

  const exportCanvas = document.createElement('canvas')
  exportCanvas.width = Math.round(size[0])
  exportCanvas.height = Math.round(size[1])

  const context = exportCanvas.getContext('2d')
  if (!context) {
    throw new Error('浏览器不支持地图截图画布。')
  }

  let basemapWarning = ''
  if (isVectorBasemapKey(activeBasemap.value)) {
    const vectorBasemapDataUrl = await captureCurrentVectorBasemapForPrint()
    if (vectorBasemapDataUrl) {
      try {
        const vectorBasemapImage = await loadImageFromDataUrl(vectorBasemapDataUrl)
        context.drawImage(vectorBasemapImage, 0, 0, exportCanvas.width, exportCanvas.height)
        maplibrePrintDebug('print preview use vector basemap snapshot', {
          activeBasemap: activeBasemap.value,
          width: exportCanvas.width,
          height: exportCanvas.height,
        })
      } catch (error) {
        basemapWarning = '当前矢量底图打印截图失败，可切换标准地图后打印。'
        context.fillStyle = '#eef3f8'
        context.fillRect(0, 0, exportCanvas.width, exportCanvas.height)
        maplibrePrintWarn('capture vector basemap failed', {
          activeBasemap: activeBasemap.value,
          reason: error?.message || String(error),
          error,
        })
        throw new Error(createPrintScaleFailureMessage(printMapOptions.value.renderScale))
      }
    } else {
      basemapWarning = '当前矢量底图打印截图失败，可切换标准地图后打印。'
      context.fillStyle = '#eef3f8'
      context.fillRect(0, 0, exportCanvas.width, exportCanvas.height)
      throw new Error(createPrintScaleFailureMessage(printMapOptions.value.renderScale))
    }
  } else {
    maplibrePrintDebug('print preview use standard basemap', {
      activeBasemap: activeBasemap.value,
      width: exportCanvas.width,
      height: exportCanvas.height,
    })
  }

  const canvases = mapInstance.getViewport().querySelectorAll('.ol-layer canvas, canvas.ol-layer')
  canvases.forEach((canvas) => {
    if (!canvas.width || !canvas.height) {
      return
    }

    const parent = canvas.parentNode
    const opacity = parent?.style?.opacity || canvas.style.opacity || '1'
    context.globalAlpha = Number(opacity) || 1

    const transform = canvas.style.transform
    if (transform && transform.startsWith('matrix(')) {
      const matrix = transform
        .replace(/^matrix\(/, '')
        .replace(/\)$/, '')
        .split(',')
        .map((value) => Number(value.trim()))

      if (matrix.length === 6 && matrix.every((value) => Number.isFinite(value))) {
        context.setTransform(matrix[0], matrix[1], matrix[2], matrix[3], matrix[4], matrix[5])
      } else {
        context.setTransform(1, 0, 0, 1, 0, 0)
      }
    } else {
      const width = Number.parseFloat(canvas.style.width) || canvas.width
      const height = Number.parseFloat(canvas.style.height) || canvas.height
      context.setTransform(width / canvas.width, 0, 0, height / canvas.height, 0, 0)
    }

    const backgroundColor = parent?.style?.backgroundColor
    if (backgroundColor) {
      context.fillStyle = backgroundColor
      context.fillRect(0, 0, canvas.width, canvas.height)
    }

    context.drawImage(canvas, 0, 0)
  })

  context.globalAlpha = 1
  context.setTransform(1, 0, 0, 1, 0, 0)

  printMapDebug('print render completed', printMapStateSnapshot({
    legacyCapture: true,
    actualScale: 1,
    outputWidth: exportCanvas.width,
    outputHeight: exportCanvas.height,
    basemapWarning: basemapWarning || '',
  }))

  return {
    imageUrl: exportCanvas.toDataURL('image/png'),
    actualScale: 1,
    basemapWarning,
  }
}

async function captureCurrentMapImage() {
  if (!mapInstance) {
    throw new Error('地图尚未初始化。')
  }

  const printCaptureView = await enterPrintMapCaptureView()

  try {
  refreshMarkerLabelAvoidanceLayout()
  printMapDebug('print render start', printMapStateSnapshot({
    requestedScale: normalizePrintMapScale(printMapOptions.value.renderScale),
  }))
  mapInstance.renderSync()
  await waitForOpenLayersRenderComplete(1200)
  await waitForMs(120)

  const size = mapInstance.getSize()
  if (!size || size.length < 2 || !size[0] || !size[1]) {
    throw new Error('地图尺寸异常，无法生成预览。')
  }

  const cssWidth = Math.round(size[0])
  const cssHeight = Math.round(size[1])
  const requestedScale = normalizePrintMapScale(printMapOptions.value.renderScale)
  let outputScale = isVectorBasemapKey(activeBasemap.value) ? 1 : requestedScale
  let basemapWarning = ''
  const exportCanvas = document.createElement('canvas')
  exportCanvas.width = Math.round(cssWidth * outputScale)
  exportCanvas.height = Math.round(cssHeight * outputScale)

  const context = exportCanvas.getContext('2d')
  if (!context) {
    throw new Error('浏览器不支持地图截图画布。')
  }

  if (isVectorBasemapKey(activeBasemap.value)) {
    const vectorCapture = await captureHighDpiVectorBasemapForPrint(cssWidth, cssHeight, requestedScale)
    if (vectorCapture?.dataUrl) {
      try {
        outputScale = Math.max(1, Number(vectorCapture.actualScale) || 1)
        exportCanvas.width = Math.round(cssWidth * outputScale)
        exportCanvas.height = Math.round(cssHeight * outputScale)
        context.setTransform(1, 0, 0, 1, 0, 0)
        context.clearRect(0, 0, exportCanvas.width, exportCanvas.height)

        const vectorBasemapImage = await loadImageFromDataUrl(vectorCapture.dataUrl)
        context.drawImage(vectorBasemapImage, 0, 0, exportCanvas.width, exportCanvas.height)
        maplibrePrintDebug('print preview use vector basemap snapshot', {
          activeBasemap: activeBasemap.value,
          requestedScale: vectorCapture.requestedScale,
          actualScale: vectorCapture.actualScale,
          width: cssWidth,
          height: cssHeight,
          outputWidth: exportCanvas.width,
          outputHeight: exportCanvas.height,
        })
        mapPrintDpiDebug('print preview use vector basemap snapshot', {
          activeBasemap: activeBasemap.value,
          requestedScale: vectorCapture.requestedScale,
          actualScale: vectorCapture.actualScale,
          printMapCssSize: [cssWidth, cssHeight],
          outputPixelSize: [exportCanvas.width, exportCanvas.height],
        })
        printScaleDebug('print preview vector scale selected', {
          selectedScale: requestedScale,
          actualScale: outputScale,
          downgraded: false,
          downgradeReason: '',
          outputCssWidth: cssWidth,
          outputCssHeight: cssHeight,
          finalCanvasWidth: exportCanvas.width,
          finalCanvasHeight: exportCanvas.height,
          estimatedPixels: exportCanvas.width * exportCanvas.height,
          success: true,
          activeBasemap: activeBasemap.value,
        })
      } catch (error) {
        basemapWarning = '当前矢量底图打印截图失败，可切换标准地图后打印。'
        context.fillStyle = '#eef3f8'
        context.fillRect(0, 0, exportCanvas.width, exportCanvas.height)
        maplibrePrintWarn('capture vector basemap failed', {
          activeBasemap: activeBasemap.value,
          reason: error?.message || String(error),
          error,
        })
        throw new Error(createPrintScaleFailureMessage(requestedScale))
      }
    } else {
      basemapWarning = '当前矢量底图打印截图失败，可切换标准地图后打印。'
      context.fillStyle = '#eef3f8'
      context.fillRect(0, 0, exportCanvas.width, exportCanvas.height)
    }
  } else {
    maplibrePrintDebug('print preview use standard basemap', {
      activeBasemap: activeBasemap.value,
      width: exportCanvas.width,
      height: exportCanvas.height,
    })
    mapPrintDpiDebug('print preview use standard basemap', {
      activeBasemap: activeBasemap.value,
      selectedScale: requestedScale,
      note: 'standard raster basemap keeps existing capture logic',
    })
    printScaleDebug('print preview standard scale selected', {
      selectedScale: requestedScale,
      actualScale: outputScale,
      downgraded: false,
      downgradeReason: '',
      outputCssWidth: cssWidth,
      outputCssHeight: cssHeight,
      finalCanvasWidth: exportCanvas.width,
      finalCanvasHeight: exportCanvas.height,
      estimatedPixels: exportCanvas.width * exportCanvas.height,
      success: true,
      activeBasemap: activeBasemap.value,
    })
  }

  const canvases = mapInstance.getViewport().querySelectorAll('.ol-layer canvas, canvas.ol-layer')
  canvases.forEach((canvas) => {
    if (!canvas.width || !canvas.height) {
      return
    }

    const parent = canvas.parentNode
    const opacity = parent?.style?.opacity || canvas.style.opacity || '1'
    context.globalAlpha = Number(opacity) || 1

    const transform = canvas.style.transform
    if (transform && transform.startsWith('matrix(')) {
      const matrix = transform
        .replace(/^matrix\(/, '')
        .replace(/\)$/, '')
        .split(',')
        .map((value) => Number(value.trim()))

      if (matrix.length === 6 && matrix.every((value) => Number.isFinite(value))) {
        context.setTransform(
          matrix[0] * outputScale,
          matrix[1] * outputScale,
          matrix[2] * outputScale,
          matrix[3] * outputScale,
          matrix[4] * outputScale,
          matrix[5] * outputScale,
        )
      } else {
        context.setTransform(outputScale, 0, 0, outputScale, 0, 0)
      }
    } else {
      const width = Number.parseFloat(canvas.style.width) || canvas.width
      const height = Number.parseFloat(canvas.style.height) || canvas.height
      context.setTransform((width / canvas.width) * outputScale, 0, 0, (height / canvas.height) * outputScale, 0, 0)
    }

    const backgroundColor = parent?.style?.backgroundColor
    if (backgroundColor) {
      context.fillStyle = backgroundColor
      context.fillRect(0, 0, canvas.width, canvas.height)
    }

    context.drawImage(canvas, 0, 0)
  })

  context.globalAlpha = 1
  context.setTransform(1, 0, 0, 1, 0, 0)

  printMapDebug('print render completed', printMapStateSnapshot({
    actualScale: outputScale,
    outputWidth: exportCanvas.width,
    outputHeight: exportCanvas.height,
    basemapWarning: basemapWarning || '',
  }))
  printScaleDebug('print render completed', {
    selectedScale: requestedScale,
    actualScale: outputScale,
    downgraded: false,
    downgradeReason: '',
    outputCssWidth: cssWidth,
    outputCssHeight: cssHeight,
    finalCanvasWidth: exportCanvas.width,
    finalCanvasHeight: exportCanvas.height,
    estimatedPixels: exportCanvas.width * exportCanvas.height,
    success: true,
    activeBasemap: activeBasemap.value,
  })

  return {
    imageUrl: exportCanvas.toDataURL('image/png'),
    actualScale: outputScale,
    basemapWarning,
    scaleInfo: printCaptureView.scaleInfo,
    pointCount: printCaptureView.rangeTarget?.pointCount ?? 0,
  }
  } finally {
    await printCaptureView.restore()
  }
}

function chooseNiceScaleLength(rawMeters) {
  if (!Number.isFinite(rawMeters) || rawMeters <= 0) {
    return 100
  }

  const exponent = Math.floor(Math.log10(rawMeters))
  const base = 10 ** exponent
  const normalized = rawMeters / base

  if (normalized >= 5) return 5 * base
  if (normalized >= 2) return 2 * base
  return base
}

function formatMetersForScale(meters) {
  if (!Number.isFinite(meters) || meters <= 0) {
    return '100 m'
  }

  if (meters >= 1000) {
    const km = meters / 1000
    return `${Number.isInteger(km) ? km.toFixed(0) : km.toFixed(1)} km`
  }

  return `${Math.round(meters)} m`
}

function mapScaleInfoForPreview() {
  if (!mapInstance) {
    return { text: '0 ───── 100 m', label: '100 m', width: 120 }
  }

  const view = mapInstance.getView()
  const resolution = view.getResolution()
  const center = view.getCenter()

  if (!Number.isFinite(resolution) || !center) {
    return { text: '0 ───── 100 m', label: '100 m', width: 120 }
  }

  const [, lat] = toLonLat(center)
  const latitudeFactor = Math.max(Math.cos((lat * Math.PI) / 180), 0.15)
  const metersPerPixel = resolution * latitudeFactor
  const targetPixels = 150
  const niceMeters = chooseNiceScaleLength(metersPerPixel * targetPixels)
  const width = Math.max(74, Math.min(180, Math.round(niceMeters / metersPerPixel)))
  const label = formatMetersForScale(niceMeters)

  return {
    text: `0 ───── ${label}`,
    label,
    width,
  }
}

async function openPrintMapPreview(options = {}) {
  const { silent = false } = options
  const wasOpen = printMapPreview.value.open
  if (!wasOpen && !silent) {
    printMapPreviewZoomOffset.value = 0
  }
  ensurePrintMapProjectSelection()
  printMapOptions.value.range = normalizePrintMapRange(printMapOptions.value.range)
  printMapPreviewLoading.value = true
  printCleanMode.value = true
  if (!silent) {
    showPlaceholderMessage('正在生成地图打印预览，请稍候……')
  }

  try {
    await nextTick()
    await waitForMs(180)

    const { imageUrl, basemapWarning, actualScale, scaleInfo, pointCount } = await captureCurrentMapImage()
    const createdAt = new Date().toLocaleString('zh-CN', { hour12: false })
    const previewScaleInfo = scaleInfo || mapScaleInfoForPreview()
    const previewProjectName = printMapProjectName.value

    printMapPreview.value = {
      open: true,
      imageUrl,
      title: printMapSelectedProjectId.value ? `${previewProjectName} 工程照片点位图` : '工程照片点位图',
      projectName: previewProjectName,
      createdAt,
      optionsText: printMapOptionText.value,
      pointCount: Number(pointCount) || 0,
      paperSize: printMapOptions.value.paperSize,
      orientation: printMapOptions.value.orientation,
      scaleText: previewScaleInfo.text,
      scaleLabel: previewScaleInfo.label,
      scaleBarWidth: previewScaleInfo.width,
      actualScale: Number(actualScale) || normalizePrintMapScale(printMapOptions.value.renderScale),
      basemapWarning,
    }

    if (!silent) {
      showPlaceholderMessage(`地图打印预览已生成。

当前参数：${printMapOptionText.value}
点位数量：${Number(pointCount) || 0} 个。
提示：本版继续优化标题、指北针、米制比例尺和页脚样式，适合作为现场点位图预览打印。`)
    }
  } catch (error) {
    showPlaceholderMessage(`地图打印预览生成失败：${error?.message || String(error)}。`)
  } finally {
    printCleanMode.value = false
    printMapPreviewLoading.value = false
    if (printMapPreviewRefreshPending && printMapPreview.value.open) {
      printMapPreviewRefreshPending = false
      schedulePrintMapPreviewRefresh()
    }
  }
}

function closePrintMapPreview() {
  if (printMapPreviewRefreshTimer) {
    window.clearTimeout(printMapPreviewRefreshTimer)
    printMapPreviewRefreshTimer = null
  }
  printMapPreviewRefreshPending = false
  printMapPreview.value = {
    ...printMapPreview.value,
    open: false,
  }
}

function schedulePrintMapPreviewRefresh() {
  if (!printMapPreview.value.open) {
    return
  }

  if (printMapPreviewLoading.value) {
    printMapPreviewRefreshPending = true
    return
  }

  if (printMapPreviewRefreshTimer) {
    window.clearTimeout(printMapPreviewRefreshTimer)
  }

  printMapPreviewRefreshTimer = window.setTimeout(() => {
    printMapPreviewRefreshTimer = null
    if (printMapPreview.value.open && !printMapPreviewLoading.value) {
      openPrintMapPreview({ silent: true })
    }
  }, 240)
}

function escapeHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

function printMapPreviewByBrowser() {
  if (!printMapPreview.value.imageUrl) {
    showPlaceholderMessage('尚未生成地图预览，不能打印。')
    return
  }

  const paperSize = printMapPreview.value.paperSize || 'A4'
  const orientation = printMapPreview.value.orientation || 'landscape'
  const showTitle = printMapOptions.value.showTitle
  const showScale = printMapOptions.value.showScale
  const showNorth = printMapOptions.value.showNorth
  const basemapWarningHtml = ''
  printScaleDebug('browser print requested', {
    selectedScale: normalizePrintMapScale(printMapOptions.value.renderScale),
    actualScale: Number(printMapPreview.value.actualScale) || normalizePrintMapScale(printMapOptions.value.renderScale),
    downgraded: false,
    downgradeReason: '',
    outputCssWidth: null,
    outputCssHeight: null,
    finalCanvasWidth: null,
    finalCanvasHeight: null,
    estimatedPixels: null,
    success: true,
    activeBasemap: activeBasemap.value,
  })

  const printWindow = window.open('', '_blank', 'width=1200,height=850')
  if (!printWindow) {
    showPlaceholderMessage('浏览器拦截了打印窗口。请允许弹出窗口后重试。')
    return
  }

  printWindow.document.write(`<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>${escapeHtml(printMapPreview.value.title)}</title>
<style>
  @page { size: ${paperSize} ${orientation}; margin: 4mm; }
  * { box-sizing: border-box; }
  html, body { width: 100%; height: 100%; }
  body { margin: 0; background: #fff; color: #0f172a; font-family: "Microsoft YaHei", Arial, sans-serif; }
  .sheet { width: 100%; height: 100vh; padding: 3.5mm 4mm 4mm; background: #fff; display: flex; flex-direction: column; overflow: hidden; page-break-after: avoid; break-after: avoid; }
  .subtitle { display: ${showTitle ? 'block' : 'none'}; flex: 0 0 auto; min-height: 0; padding: 0 0 2.5mm; text-align: center; color: #334155; font-size: 9.5px; line-height: 1.25; border-bottom: 1px solid #cbd5e1; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .map-wrap { position: relative; flex: 1 1 auto; min-height: 0; margin-top: ${showTitle ? '2.5mm' : '0'}; border: 1px solid #94a3b8; overflow: hidden; background: #e2e8f0; }
  .map-wrap img { width: 100%; height: 100%; object-fit: contain; display: block; }
  .legend, .footer { display: none !important; }
  .warning { position: absolute; left: 50%; top: 50%; max-width: min(520px, calc(100% - 40px)); transform: translate(-50%, -50%); padding: 10px 14px; border: 1px solid rgba(245,158,11,.36); border-radius: 8px; background: rgba(255,251,235,.92); color: #92400e; font-size: 12px; line-height: 1.45; text-align: center; box-shadow: 0 10px 24px rgba(15,23,42,.12); }
  .north { display: ${showNorth ? 'flex' : 'none'}; position: absolute; top: 12px; right: 12px; width: 42px; height: 60px; align-items: center; justify-content: center; flex-direction: column; border: 1px solid rgba(15,23,42,.18); border-radius: 10px; background: rgba(255,255,255,.92); box-shadow: 0 4px 12px rgba(15,23,42,.18); font-weight: 900; }
  .north span { font-size: 27px; line-height: .9; }
  .north strong { font-size: 13px; line-height: 1; }
  .scale { display: ${showScale ? 'block' : 'none'}; position: absolute; left: 12px; bottom: 12px; min-width: 160px; padding: 6px 8px; border: 1px solid rgba(15,23,42,.16); border-radius: 8px; background: rgba(255,255,255,.94); color: #0f172a; font-size: 10px; font-weight: 800; box-shadow: 0 3px 10px rgba(15,23,42,.15); }
  .scale-line { height: 8px; border-left: 3px solid #0f172a; border-right: 3px solid #0f172a; border-bottom: 3px solid #0f172a; margin-bottom: 4px; }
  @media print { body { background: #fff; } .sheet { height: 100vh; } }
</style>
</head>
<body>
  <div class="sheet">
    <div class="subtitle">项目名称：${escapeHtml(printMapPreview.value.projectName || printMapProjectName.value)}　点位数量：${escapeHtml(printMapPreview.value.pointCount)} 个　生成时间：${escapeHtml(printMapPreview.value.createdAt)}　纸张：${escapeHtml(paperSize)} ${escapeHtml(orientation === 'landscape' ? '横向' : '纵向')}</div>
    <div class="map-wrap">
      <img src="${printMapPreview.value.imageUrl}" alt="地图打印预览">
      <div class="north"><span>↑</span><strong>N</strong></div>
      ${basemapWarningHtml}
      <div class="scale"><div class="scale-line" style="width:${Number(printMapPreview.value.scaleBarWidth) || 120}px"></div>${escapeHtml(printMapPreview.value.scaleText)}</div>
    </div>
    <div class="legend">
      <span><b>图例：</b>蓝色编号点为当前项目照片 GPS 点位；编号对应照片清单中的编号。</span>
      <span>${escapeHtml(printMapPreview.value.optionsText)}</span>
    </div>
    <div class="footer">
      <span>工程照片地图管理系统 V${APP_VERSION}</span>
      <span>说明：本图由当前地图视图生成，适合阶段预览打印；高清 PDF 后续版本增强。</span>
    </div>
  </div>
  <script>window.addEventListener('load', function () { window.focus(); window.print(); });<\/script>
</body>
</html>`)
  printWindow.document.close()
}

function parsePrintPhotoLayout(layout) {
  const matched = String(layout || '2x2').match(/^(\d+)x(\d+)$/)
  if (!matched) {
    return { columns: 2, rows: 2 }
  }

  const columns = Math.min(Math.max(Number(matched[1]) || 2, 1), 9)
  const rows = Math.min(Math.max(Number(matched[2]) || 2, 1), 9)
  return { columns, rows }
}

function printPhotoPerPage(layout) {
  const { columns, rows } = parsePrintPhotoLayout(layout)
  return columns * rows
}

function printPhotoGridClass(layout) {
  return ['print-photo-grid', `layout-${layout || '2x2'}`, printPhotoDensityClass(layout)]
}

function printPhotoGridStyle(layout) {
  const { columns, rows } = parsePrintPhotoLayout(layout)
  return {
    gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))`,
    gridTemplateRows: `repeat(${rows}, minmax(0, 1fr))`,
  }
}

function printPaperDimensions(paperSize, orientation) {
  const isA3 = String(paperSize || 'A4').toUpperCase() === 'A3'
  const isLandscape = orientation === 'landscape'
  const pageWidth = isA3 ? (isLandscape ? 420 : 297) : (isLandscape ? 297 : 210)
  const pageHeight = isA3 ? (isLandscape ? 297 : 420) : (isLandscape ? 210 : 297)
  const margin = 8

  return {
    pageWidth,
    pageHeight,
    contentWidth: pageWidth - margin * 2,
    contentHeight: pageHeight - margin * 2,
    margin,
  }
}

function formatAssetPrintNumber(asset, value) {
  const text = String(value || '').trim()
  const projectName = markerProjectName(asset)
  if (
    ['project_point', 'project_sequence'].includes(markerLabelOptions.value.mode)
    && projectName
    && projectName !== '未分项目'
    && /^\d+$/.test(text)
  ) {
    return `${projectName}${text}`
  }
  return text || '-'
}

function formatAssetPrintDisplayNumber(asset, value) {
  const text = String(value || '').trim()
  return text ? formatAssetPrintNumber(asset, text) : '-'
}

function assetPrintNumberText(asset, fallback = '') {
  if (!asset) {
    return ''
  }

  const numberingStatus = projectNumberingNumberStatusForAsset(asset)
  const explicitNumber = String(numberingStatus.number || '').trim()
  if (explicitNumber) {
    return explicitNumber
  }

  if (numberingStatus.suppressOriginal) {
    return ''
  }

  const rawNumber = String(asset?.point_no || asset?.display_index || asset?.map_label || fallback || '').trim()
  return rawNumber ? paddedMarkerNumber(rawNumber) : ''
}

function assetPrintDisplayNumber(asset, fallback = '') {
  const numberText = assetPrintNumberText(asset, fallback)
  return numberText ? formatAssetPrintDisplayNumber(asset, numberText) : '-'
}

function rawAssetPrintNumber(asset, fallback = '') {
  if (!asset) {
    return ''
  }

  const numberingStatus = projectNumberingNumberStatusForAsset(asset)
  const explicitNumber = String(numberingStatus.number || '').trim()
  if (explicitNumber) {
    return explicitNumber
  }

  if (numberingStatus.suppressOriginal) {
    return ''
  }

  return String(asset?.point_no || asset?.display_index || asset?.map_label || fallback || '').trim()
}

function assetPrintLabelText(asset, { pointNumber = '', projectSequenceNumber = '' } = {}) {
  if (!asset || !markerLabelIsEnabled()) {
    return '-'
  }

  const projectName = markerProjectName(asset)
  const normalizedPointNumber = String(pointNumber || '').trim()
  const normalizedProjectSequenceNumber = String(projectSequenceNumber || '').trim()

  switch (markerLabelOptions.value.mode) {
    case 'none':
      return '-'
    case 'point':
      return normalizedPointNumber || '-'
    case 'filename':
      return assetFilename(asset) || '-'
    case 'time':
      return markerDateLabel(asset) || '-'
    case 'project_sequence':
      return normalizedProjectSequenceNumber ? `${projectName}${normalizedProjectSequenceNumber}` : '-'
    case 'remark':
      return markerRemarkLabel(asset) || '-'
    case 'project_point':
    default:
      return normalizedPointNumber ? `${projectName}${normalizedPointNumber}` : '-'
  }
}

function assetPrintNo(asset, index = 0) {
  if (!asset) {
    return '-'
  }

  const printLabel = String(asset?.__printDisplayLabel || '').trim()
  if (printLabel) {
    return printLabel
  }

  const fallbackNumber = assetPrintNumberText(asset, index + 1)
  return assetPrintLabelText(asset, {
    pointNumber: fallbackNumber,
    projectSequenceNumber: fallbackNumber,
  })
}

function assetPrintSourceText(asset) {
  const source = gpsSourceText(asset)
  return source === '-' ? '无 GPS' : source
}

function formatPrintDate(value) {
  const text = formatDate(value)
  return text === '-' ? '-' : text
}

function assetPrintGpsStatusText(asset) {
  if (!itemHasGps(asset)) {
    return '无 GPS'
  }

  const rawStatus = String(
    asset?.gps_status ||
    asset?.gpsStatus ||
    asset?.gps_state ||
    asset?.gpsState ||
    '',
  ).trim()

  const status = rawStatus.toLowerCase()

  if (status.includes('edit') || status.includes('修改') || status.includes('edited')) {
    return '已修改'
  }

  if (status.includes('valid') || status.includes('ok') || status.includes('有效')) {
    return '有效'
  }

  if (status.includes('manual') || status.includes('补点')) {
    return '手动补点'
  }

  if (rawStatus) {
    return rawStatus
  }

  return '有效'
}

function assetPrintCoordinateText(asset) {
  const text = assetCoordinateText(asset)
  return text === '-' ? '无 GPS 坐标' : text
}

function assetPrintStatusText(asset) {
  return assetStatusText(asset)
}

function printPhotoDensityClass(layout) {
  const perPage = printPhotoPerPage(layout)

  if (perPage >= 36) {
    return 'density-tiny'
  }

  if (perPage >= 16) {
    return 'density-compact'
  }

  return 'density-normal'
}

function printPhotoNumberSortKey(displayNumber) {
  const text = String(displayNumber || '').trim()
  if (!text || text === '-') {
    return {
      unnumbered: true,
      numeric: Number.POSITIVE_INFINITY,
    }
  }

  const matches = text.match(/\d+/g)
  if (!matches || matches.length === 0) {
    return {
      unnumbered: true,
      numeric: Number.POSITIVE_INFINITY,
    }
  }

  return {
    unnumbered: false,
    numeric: Number(matches[matches.length - 1]),
  }
}

function printPhotoTimeSortValue(asset) {
  const timestamp = assetShotTimestamp(asset)
  return Number.isFinite(timestamp) ? timestamp : Number.POSITIVE_INFINITY
}

function comparePrintPhotoAssets(left, right) {
  const leftKey = printPhotoNumberSortKey(left?.__printSortNumber || left?.__printDisplayNumber)
  const rightKey = printPhotoNumberSortKey(right?.__printSortNumber || right?.__printDisplayNumber)

  if (leftKey.unnumbered !== rightKey.unnumbered) {
    return leftKey.unnumbered ? 1 : -1
  }

  if (leftKey.numeric !== rightKey.numeric) {
    return leftKey.numeric - rightKey.numeric
  }

  const leftTime = printPhotoTimeSortValue(left)
  const rightTime = printPhotoTimeSortValue(right)
  if (leftTime !== rightTime) {
    return leftTime - rightTime
  }

  const filenameCompare = assetFilename(left).localeCompare(assetFilename(right), 'zh-CN', { numeric: true })
  if (filenameCompare !== 0) {
    return filenameCompare
  }

  return String(left?.id || projectNumberingAssetKey(left) || '').localeCompare(
    String(right?.id || projectNumberingAssetKey(right) || ''),
    'zh-CN',
    { numeric: true },
  )
}

function buildPrintPhotoLabelLookups(sourceAssets = []) {
  const sortLookup = new globalThis.Map()
  const labelLookup = new globalThis.Map()

  for (const item of buildMapAssetMarkerItems(sourceAssets)) {
    const assetKey = projectNumberingAssetKey(item.asset)
    if (!assetKey) {
      continue
    }

    const pointNumber = assetPrintNumberText(item.asset, item.mapLabelIndex)
    const projectSequenceNumber = assetPrintNumberText(item.asset, item.projectSequenceIndex)
    sortLookup.set(assetKey, pointNumber || '-')
    labelLookup.set(assetKey, assetPrintLabelText(item.asset, {
      pointNumber,
      projectSequenceNumber,
    }))
  }

  sourceAssets.forEach((asset) => {
    const assetKey = projectNumberingAssetKey(asset)
    if (!assetKey || sortLookup.has(assetKey)) {
      return
    }

    const pointNumber = assetPrintNumberText(asset, '')
    sortLookup.set(assetKey, pointNumber || '-')
    labelLookup.set(assetKey, assetPrintLabelText(asset, {
      pointNumber,
      projectSequenceNumber: pointNumber,
    }))
  })

  return {
    sortLookup,
    labelLookup,
  }
}

function buildPrintPhotoPages(sourceAssets, layout, lookupAssets = null) {
  const perPage = printPhotoPerPage(layout)
  const labelSourceAssets = Array.isArray(lookupAssets) && lookupAssets.length > 0
    ? lookupAssets
    : ((printPhotoAssets.value || []).length > 0 ? printPhotoAssets.value : sourceAssets)
  const { sortLookup, labelLookup } = buildPrintPhotoLabelLookups(labelSourceAssets)
  const sortedAssets = [...sourceAssets]
    .map((asset) => {
      const assetKey = projectNumberingAssetKey(asset)
      return {
        ...asset,
        __printDisplayNumber: assetKey ? (sortLookup.get(assetKey) || '-') : '-',
        __printSortNumber: assetKey ? (sortLookup.get(assetKey) || '-') : '-',
        __printDisplayLabel: assetKey ? (labelLookup.get(assetKey) || '-') : '-',
      }
    })
    .sort(comparePrintPhotoAssets)
  const pages = []

  for (let index = 0; index < sortedAssets.length; index += perPage) {
    pages.push(sortedAssets.slice(index, index + perPage))
  }

  return pages
}

function printPhotoAssetKey(asset) {
  return String(projectNumberingAssetKey(asset) || asset?.id || assetFilename(asset) || '')
}

function saveAssetPrintRotationSettings(settings = printPhotoRotationByAsset.value) {
  try {
    window.localStorage.setItem(ASSET_PRINT_ROTATION_STORAGE_KEY, JSON.stringify(normalizeAssetPrintRotationSettings(settings)))
  } catch {
    // Rotation is a local print-only preference; storage failure should not block printing.
  }
}

function getAssetPrintRotation(asset) {
  const assetKey = printPhotoAssetKey(asset)
  if (!assetKey) {
    return 0
  }
  return normalizeAssetPrintRotationAngle(printPhotoRotationByAsset.value?.[assetKey])
}

function setAssetPrintRotation(asset, angle) {
  const assetKey = printPhotoAssetKey(asset)
  if (!assetKey) {
    return
  }

  const normalizedAngle = normalizeAssetPrintRotationAngle(angle)
  const nextSettings = {
    ...(printPhotoRotationByAsset.value || {}),
  }
  if (normalizedAngle === 0) {
    delete nextSettings[assetKey]
  } else {
    nextSettings[assetKey] = normalizedAngle
  }
  printPhotoRotationByAsset.value = nextSettings
  saveAssetPrintRotationSettings(nextSettings)
}

function rotateAssetPrintClockwise(asset) {
  setAssetPrintRotation(asset, getAssetPrintRotation(asset) + 90)
  refreshPrintPhotoImageMetrics()
}

function calculatePrintPhotoImageFit(naturalWidth, naturalHeight, frameWidth, frameHeight, angle) {
  const imageWidth = Number(naturalWidth)
  const imageHeight = Number(naturalHeight)
  const containerWidth = Number(frameWidth)
  const containerHeight = Number(frameHeight)
  if (
    !Number.isFinite(imageWidth)
    || !Number.isFinite(imageHeight)
    || !Number.isFinite(containerWidth)
    || !Number.isFinite(containerHeight)
    || imageWidth <= 0
    || imageHeight <= 0
    || containerWidth <= 0
    || containerHeight <= 0
  ) {
    return null
  }

  const normalizedAngle = normalizeAssetPrintRotationAngle(angle)
  const rotatedWidth = normalizedAngle === 90 || normalizedAngle === 270 ? imageHeight : imageWidth
  const rotatedHeight = normalizedAngle === 90 || normalizedAngle === 270 ? imageWidth : imageHeight
  const scale = Math.min(containerWidth / rotatedWidth, containerHeight / rotatedHeight)
  if (!Number.isFinite(scale) || scale <= 0) {
    return null
  }

  return {
    width: Math.max(1, imageWidth * scale),
    height: Math.max(1, imageHeight * scale),
  }
}

function setPrintPhotoImageMetrics(assetKey, imageElement) {
  if (!assetKey || !imageElement) {
    return
  }

  const frame = imageElement.closest?.('.print-photo-image')
  const nextMetrics = {
    naturalWidth: imageElement.naturalWidth || 0,
    naturalHeight: imageElement.naturalHeight || 0,
    frameWidth: frame?.clientWidth || 0,
    frameHeight: frame?.clientHeight || 0,
  }

  if (!nextMetrics.naturalWidth || !nextMetrics.naturalHeight || !nextMetrics.frameWidth || !nextMetrics.frameHeight) {
    return
  }

  const previousMetrics = printPhotoImageMetricsByAsset.value?.[assetKey]
  if (
    previousMetrics
    && previousMetrics.naturalWidth === nextMetrics.naturalWidth
    && previousMetrics.naturalHeight === nextMetrics.naturalHeight
    && previousMetrics.frameWidth === nextMetrics.frameWidth
    && previousMetrics.frameHeight === nextMetrics.frameHeight
  ) {
    return
  }

  printPhotoImageMetricsByAsset.value = {
    ...(printPhotoImageMetricsByAsset.value || {}),
    [assetKey]: nextMetrics,
  }
}

function updatePrintPhotoImageMetrics(asset, event) {
  const assetKey = printPhotoAssetKey(asset)
  const imageElement = event?.target
  if (!assetKey || !imageElement) {
    return
  }
  setPrintPhotoImageMetrics(assetKey, imageElement)
}

function refreshPrintPhotoImageMetrics() {
  if (!printPhotoPreview.value.open) {
    return
  }

  nextTick(() => {
    window.requestAnimationFrame(() => {
      document
        .querySelectorAll('.print-photo-preview-modal .print-photo-image img[data-print-photo-asset-key]')
        .forEach((imageElement) => {
          setPrintPhotoImageMetrics(imageElement.dataset.printPhotoAssetKey, imageElement)
        })
    })
  })
}

function printPhotoRotationStyle(asset, layout = printPhotoOptions.value.layout, paperSize = printPhotoOptions.value.paperSize, orientation = printPhotoOptions.value.orientation) {
  const angle = getAssetPrintRotation(asset)
  const assetKey = printPhotoAssetKey(asset)
  const metrics = assetKey ? printPhotoImageMetricsByAsset.value?.[assetKey] : null
  const fit = metrics
    ? calculatePrintPhotoImageFit(metrics.naturalWidth, metrics.naturalHeight, metrics.frameWidth, metrics.frameHeight, angle)
    : null
  const style = {
    '--print-photo-rotation': `${angle}deg`,
    '--print-photo-rotation-scale': '1',
  }
  if (fit) {
    style.width = `${fit.width}px`
    style.height = `${fit.height}px`
    style.maxWidth = 'none'
    style.maxHeight = 'none'
  }
  return style
}

function printPhotoRotationStyleText(asset, layout = printPhotoOptions.value.layout, paperSize = printPhotoOptions.value.paperSize, orientation = printPhotoOptions.value.orientation) {
  const style = printPhotoRotationStyle(asset, layout, paperSize, orientation)
  const widthStyle = style.width ? `width:${style.width};height:${style.height};max-width:none;max-height:none;` : ''
  return `--print-photo-rotation:${style['--print-photo-rotation']};--print-photo-rotation-scale:${style['--print-photo-rotation-scale']};${widthStyle}`
}

function printPhotoRotationPrintScript() {
  return `<script>
    (function () {
      function normalizeAngle(value) {
        var numeric = Number(value);
        if (!Number.isFinite(numeric)) return 0;
        return ((Math.round(numeric / 90) * 90) % 360 + 360) % 360;
      }
      function fitImage(image) {
        var frame = image.closest('.photo-image');
        if (!frame || !image.naturalWidth || !image.naturalHeight || !frame.clientWidth || !frame.clientHeight) return;
        var angle = normalizeAngle(image.dataset.printPhotoRotation || image.style.getPropertyValue('--print-photo-rotation') || 0);
        var naturalWidth = image.naturalWidth;
        var naturalHeight = image.naturalHeight;
        var rotatedWidth = angle === 90 || angle === 270 ? naturalHeight : naturalWidth;
        var rotatedHeight = angle === 90 || angle === 270 ? naturalWidth : naturalHeight;
        var scale = Math.min(frame.clientWidth / rotatedWidth, frame.clientHeight / rotatedHeight);
        if (!Number.isFinite(scale) || scale <= 0) return;
        image.style.width = Math.max(1, naturalWidth * scale) + 'px';
        image.style.height = Math.max(1, naturalHeight * scale) + 'px';
        image.style.maxWidth = 'none';
        image.style.maxHeight = 'none';
        image.style.setProperty('--print-photo-rotation-scale', '1');
      }
      function fitAllImages() {
        Array.prototype.forEach.call(document.querySelectorAll('.photo-image img'), fitImage);
      }
      window.addEventListener('resize', fitAllImages);
      window.addEventListener('load', function () {
        fitAllImages();
        requestAnimationFrame(fitAllImages);
        setTimeout(fitAllImages, 100);
        setTimeout(fitAllImages, 300);
      });
      window.__fitPrintPhotoImages = fitAllImages;
    })();
  <\/script>`
}

function printPhotoProjectKey(projectId = printPhotoProjectId.value) {
  const numericId = Number(projectId)
  return numericId ? String(numericId) : ''
}

function assetPrintSelectionProjectKey(projectId) {
  return printPhotoProjectKey(projectId)
}

function saveAssetPrintSelectionSettings(settings = printPhotoSelectionByProject.value) {
  try {
    window.localStorage.setItem(ASSET_PRINT_SELECTION_STORAGE_KEY, JSON.stringify(normalizeAssetPrintSelectionSettings(settings)))
  } catch {
    // Local display/print selection is a frontend-only draft; storage failure should not block normal use.
  }
}

function assetPrintSelectedSettingsForProject(projectId) {
  const projectKey = assetPrintSelectionProjectKey(projectId)
  return projectKey ? (printPhotoSelectionByProject.value?.[projectKey] || {}) : {}
}

function isAssetPrintSelected(asset, projectId = assetProjectId(asset)) {
  const assetKey = printPhotoAssetKey(asset)
  const projectKey = assetPrintSelectionProjectKey(projectId || assetProjectId(asset))
  if (!assetKey || !projectKey) {
    return true
  }

  const projectSelection = assetPrintSelectedSettingsForProject(projectKey)
  return Object.prototype.hasOwnProperty.call(projectSelection, assetKey)
    ? projectSelection[assetKey] !== false
    : true
}

function setAssetPrintSelectedByKey(projectId, assetKey, selected, options = {}) {
  const { persist = true, refresh = true } = options
  const projectKey = assetPrintSelectionProjectKey(projectId)
  const normalizedAssetKey = String(assetKey || '')
  if (!projectKey || !normalizedAssetKey) {
    return
  }

  const nextProjectSelection = {
    ...(printPhotoSelectionByProject.value?.[projectKey] || {}),
  }

  if (selected === false) {
    nextProjectSelection[normalizedAssetKey] = false
  } else {
    delete nextProjectSelection[normalizedAssetKey]
  }

  const nextSettings = {
    ...(printPhotoSelectionByProject.value || {}),
  }

  if (Object.keys(nextProjectSelection).length > 0) {
    nextSettings[projectKey] = nextProjectSelection
  } else {
    delete nextSettings[projectKey]
  }

  printPhotoSelectionByProject.value = nextSettings
  if (persist) {
    saveAssetPrintSelectionSettings(nextSettings)
  }
  if (refresh) {
    refreshMapAfterAssetPrintSelectionChange()
  }
}

function setAssetPrintSelected(projectId, asset, selected) {
  setAssetPrintSelectedByKey(projectId || assetProjectId(asset), printPhotoAssetKey(asset), selected)
}

function toggleAssetPrintSelected(asset, projectId = assetProjectId(asset)) {
  setAssetPrintSelected(projectId, asset, !isAssetPrintSelected(asset, projectId))
}

function selectAllProjectPrintAssets(projectId, sourceAssets = []) {
  ;(sourceAssets || []).forEach((asset) => {
    setAssetPrintSelectedByKey(projectId || assetProjectId(asset), printPhotoAssetKey(asset), true, { persist: false, refresh: false })
  })
  saveAssetPrintSelectionSettings()
  refreshMapAfterAssetPrintSelectionChange()
}

function clearAllProjectPrintAssets(projectId, sourceAssets = []) {
  ;(sourceAssets || []).forEach((asset) => {
    setAssetPrintSelectedByKey(projectId || assetProjectId(asset), printPhotoAssetKey(asset), false, { persist: false, refresh: false })
  })
  saveAssetPrintSelectionSettings()
  refreshMapAfterAssetPrintSelectionChange()
}

function invertProjectPrintAssets(projectId, sourceAssets = []) {
  ;(sourceAssets || []).forEach((asset) => {
    const targetProjectId = projectId || assetProjectId(asset)
    setAssetPrintSelectedByKey(targetProjectId, printPhotoAssetKey(asset), !isAssetPrintSelected(asset, targetProjectId), { persist: false, refresh: false })
  })
  saveAssetPrintSelectionSettings()
  refreshMapAfterAssetPrintSelectionChange()
}

function selectedPrintAssetCount(projectId, sourceAssets = []) {
  return (sourceAssets || []).filter((asset) => isAssetPrintSelected(asset, projectId || assetProjectId(asset))).length
}

function projectPrintSelectionSummary(projectId, sourceAssets = []) {
  const total = (sourceAssets || []).length
  return {
    total,
    selected: selectedPrintAssetCount(projectId, sourceAssets),
  }
}

function refreshMapAfterAssetPrintSelectionChange() {
  markerCountStyleCache.clear()
  updateMapMarkers(false)
}

const printPhotoProject = computed(() => {
  const numericId = Number(printPhotoProjectId.value)
  return projects.value.find((project) => Number(project.id) === numericId) || null
})

const printPhotoProjectName = computed(() => {
  return printPhotoProject.value?.name || '请选择项目'
})

function printPhotoProjectSelectionSet(projectId = printPhotoProjectId.value) {
  return new Set((printPhotoAssets.value || [])
    .filter((asset) => isAssetPrintSelected(asset, projectId || assetProjectId(asset)))
    .map((asset) => printPhotoAssetKey(asset))
    .filter(Boolean))
}

function setPrintPhotoProjectSelection(projectId, assetKeys) {
  const selectedKeys = new Set((assetKeys || []).filter(Boolean).map((key) => String(key)))
  ;(printPhotoAssets.value || []).forEach((asset) => {
    const assetKey = printPhotoAssetKey(asset)
    setAssetPrintSelectedByKey(projectId || assetProjectId(asset), assetKey, selectedKeys.has(assetKey), { persist: false, refresh: false })
  })
  saveAssetPrintSelectionSettings()
  refreshMapAfterAssetPrintSelectionChange()
}

function ensurePrintPhotoProjectSelection(projectId, sourceAssets = printPhotoAssets.value) {
  void projectId
  void sourceAssets
}

const printPhotoSelectedAssetKeys = computed(() => {
  return printPhotoProjectSelectionSet(printPhotoProjectId.value)
})

function isPrintPhotoAssetSelected(asset) {
  return isAssetPrintSelected(asset, printPhotoProjectId.value || assetProjectId(asset))
}

const printPhotoSelectedAssets = computed(() => {
  return printPhotoAssets.value.filter((asset) => isPrintPhotoAssetSelected(asset))
})

const printPhotoVisibleAssets = computed(() => {
  if (printPhotoViewMode.value === 'selected') {
    return printPhotoSelectedAssets.value
  }

  if (printPhotoViewMode.value === 'unselected') {
    return printPhotoAssets.value.filter((asset) => !isPrintPhotoAssetSelected(asset))
  }

  if (printPhotoSelectedAssets.value.length < 1 && printPhotoAssets.value.length > 0) {
    return []
  }

  return printPhotoAssets.value
})

const printPhotoPreviewPages = computed(() => {
  return buildPrintPhotoPages(printPhotoVisibleAssets.value, printPhotoOptions.value.layout)
})

const printPhotoSelectedCount = computed(() => printPhotoSelectedAssets.value.length)
const printPhotoVisibleCount = computed(() => printPhotoVisibleAssets.value.length)

const printPhotoPreviewEmptyText = computed(() => {
  if (printPhotoAssetsLoading.value) {
    return ''
  }

  if (printPhotoLoadMessage.value) {
    return printPhotoLoadMessage.value
  }

  if (!printPhotoProjectId.value) {
    return projects.value.length > 0 ? '请选择项目' : '暂无项目'
  }

  if (printPhotoAssets.value.length < 1) {
    return '当前项目暂无照片'
  }

  if (printPhotoSelectedCount.value < 1 && printPhotoViewMode.value !== 'unselected') {
    return '未选择照片'
  }

  if (printPhotoVisibleCount.value < 1) {
    if (printPhotoViewMode.value === 'selected') {
      return '未选择照片'
    }
    if (printPhotoViewMode.value === 'unselected') {
      return '暂无未选照片'
    }
  }

  return ''
})

function setPrintPhotoViewMode(mode) {
  printPhotoViewMode.value = ['all', 'selected', 'unselected'].includes(mode) ? mode : 'all'
}

function selectAllPrintPhotos() {
  selectAllProjectPrintAssets(printPhotoProjectId.value, printPhotoAssets.value)
}

function clearAllPrintPhotos() {
  clearAllProjectPrintAssets(printPhotoProjectId.value, printPhotoAssets.value)
}

function invertPrintPhotos() {
  invertProjectPrintAssets(printPhotoProjectId.value, printPhotoAssets.value)
}

function togglePrintPhotoAssetSelection(asset) {
  toggleAssetPrintSelected(asset, printPhotoProjectId.value || assetProjectId(asset))
}

async function loadPrintPhotoProject(projectId) {
  const numericProjectId = Number(projectId)
  const requestId = ++printPhotoLoadRequestId
  printPhotoProjectId.value = numericProjectId || null
  printPhotoAssets.value = []
  printPhotoLoadMessage.value = ''
  printPhotoViewMode.value = 'all'

  if (!numericProjectId) {
    return
  }

  printPhotoAssetsLoading.value = true

  try {
    const loadedAssets = await fetchAssetsForProject(numericProjectId)
    if (requestId !== printPhotoLoadRequestId) {
      return
    }
    printPhotoAssets.value = loadedAssets
    ensurePrintPhotoProjectSelection(numericProjectId, loadedAssets)
  } catch (error) {
    if (requestId !== printPhotoLoadRequestId) {
      return
    }
    printPhotoLoadMessage.value = error?.message || '照片加载失败'
  } finally {
    if (requestId === printPhotoLoadRequestId) {
      printPhotoAssetsLoading.value = false
    }
  }
}

function handlePrintPhotoProjectChange(projectId) {
  void loadPrintPhotoProject(projectId)
}

async function openPrintPhotoListPreview() {
  printPhotoViewMode.value = 'all'
  printPhotoLoadMessage.value = ''
  const createdAt = new Date().toLocaleString('zh-CN', { hour12: false })
  const initialProjectId = currentProjectId.value || null

  printPhotoPreview.value = {
    open: true,
    title: '工程照片清单',
    createdAt,
    optionsText: printPhotoOptionText.value,
    paperSize: printPhotoOptions.value.paperSize,
    orientation: printPhotoOptions.value.orientation,
    layout: printPhotoOptions.value.layout,
    includeInfo: printPhotoOptions.value.includeInfo,
    includePageNo: printPhotoOptions.value.includePageNo,
    includeBorder: printPhotoOptions.value.includeBorder,
    includeHeader: printPhotoOptions.value.includeHeader,
    totalCount: 0,
    pages: [],
  }

  if (!initialProjectId) {
    printPhotoProjectId.value = null
    printPhotoAssets.value = []
    return
  }

  await loadPrintPhotoProject(initialProjectId)
}

function closePrintPhotoPreview() {
  printPhotoLoadRequestId += 1
  printPhotoPreview.value = {
    ...printPhotoPreview.value,
    open: false,
  }
  printPhotoProjectId.value = null
  printPhotoAssets.value = []
  printPhotoAssetsLoading.value = false
  printPhotoLoadMessage.value = ''
  printPhotoViewMode.value = 'all'
}

function openPrintPhotoListPreviewLegacy() {
  if (!currentProjectId.value) {
    showPlaceholderMessage('请先选择项目，再生成照片清单预览。')
    return
  }

  if (assetStats.value.total < 1) {
    showPlaceholderMessage('当前项目没有照片，不能生成照片清单。')
    return
  }

  const createdAt = new Date().toLocaleString('zh-CN', { hour12: false })
  const pages = buildPrintPhotoPages(assets.value, printPhotoOptions.value.layout)

  printPhotoPreview.value = {
    open: true,
    title: `${currentProjectName.value} 工程照片清单`,
    createdAt,
    optionsText: printPhotoOptionText.value,
    paperSize: printPhotoOptions.value.paperSize,
    orientation: printPhotoOptions.value.orientation,
    layout: printPhotoOptions.value.layout,
    includeInfo: printPhotoOptions.value.includeInfo,
    includePageNo: printPhotoOptions.value.includePageNo,
    totalCount: assets.value.length,
    pages,
  }

  showPlaceholderMessage(`照片清单预览已生成。

当前参数：${printPhotoOptionText.value}
照片数量：${assets.value.length} 张。`)
}

function closePrintPhotoPreviewLegacy() {
  printPhotoPreview.value = {
    ...printPhotoPreview.value,
    open: false,
  }
}

function photoPrintCardHtml(asset, index, includeInfo, includeBorder = true) {
  const imageUrl = assetPreviewUrl(asset) || assetThumbUrl(asset) || assetOriginalUrl(asset)
  const assetKey = printPhotoAssetKey(asset)
  const rotationAngle = getAssetPrintRotation(asset)
  const imageHtml = imageUrl
    ? `<img src="${escapeHtml(imageUrl)}" alt="${escapeHtml(assetFilename(asset))}" data-print-photo-asset-key="${escapeHtml(assetKey)}" data-print-photo-rotation="${escapeHtml(rotationAngle)}" style="${printPhotoRotationStyleText(asset)}">`
    : '<div class="photo-empty">暂无图片</div>'
  const borderClass = includeBorder ? '' : ' borderless'

  const infoHtml = includeInfo
    ? `<div class="photo-meta">
        <div class="photo-meta-line"><strong>标识：</strong>${escapeHtml(assetPrintNo(asset, index))}<span></span><strong>时间：</strong>${escapeHtml(formatPrintDate(asset.shot_at))}</div>
      </div>`
    : ''

  return `<article class="photo-card-print${borderClass}">
    <div class="photo-image">${imageHtml}</div>
    ${infoHtml}
  </article>`
}

function printPhotoPreviewByBrowser() {
  if (!printPhotoPreview.value.open) {
    showPlaceholderMessage('尚未打开照片清单预览，不能打印。')
    return
  }

  if (!printPhotoProjectId.value) {
    showPlaceholderMessage('请先选择项目。')
    return
  }

  const selectedAssets = printPhotoSelectedAssets.value
  if (selectedAssets.length < 1) {
    showPlaceholderMessage('请选择至少一张照片。')
    return
  }

  const paperSize = printPhotoOptions.value.paperSize || 'A4'
  const orientation = printPhotoOptions.value.orientation || 'portrait'
  const layout = printPhotoOptions.value.layout || '1x1'
  const { columns, rows } = parsePrintPhotoLayout(layout)
  const paper = printPaperDimensions(paperSize, orientation)
  const includeInfo = printPhotoOptions.value.includeInfo
  const includePageNo = printPhotoOptions.value.includePageNo
  const includeBorder = printPhotoOptions.value.includeBorder
  const includeHeader = printPhotoOptions.value.includeHeader
  const pages = buildPrintPhotoPages(selectedAssets, layout)
  const createdAt = printPhotoPreview.value.createdAt || new Date().toLocaleString('zh-CN', { hour12: false })
  const optionsText = printPhotoOptionText.value

  const printWindow = window.open('', '_blank', 'width=1200,height=850')
  if (!printWindow) {
    showPlaceholderMessage('浏览器拦截了打印窗口。请允许弹出窗口后重试。')
    return
  }

  const pagesHtml = pages.map((pageAssets, pageIndex) => {
    const startIndex = pages.slice(0, pageIndex).reduce((sum, page) => sum + page.length, 0)
    const cards = pageAssets.map((asset, itemIndex) => photoPrintCardHtml(asset, startIndex + itemIndex, includeInfo, includeBorder)).join('')
    const pageNo = includePageNo ? `<div class="page-no">第 ${pageIndex + 1} 页 / 共 ${pages.length} 页</div>` : ''
    const headerHtml = `<header${includeHeader ? '' : ' class="header-hidden"'}>
        <div class="subtitle">
          <span>项目名称：${escapeHtml(printPhotoProjectName.value)}</span>
          <span>照片总数：${escapeHtml(selectedAssets.length)} 张</span>
          <span>生成时间：${escapeHtml(createdAt)}</span>
          <span>版式：${escapeHtml(optionsText)}</span>
        </div>
      </header>`

    return `<section class="sheet">
      ${headerHtml}
      <div class="photo-grid layout-${escapeHtml(layout)} ${escapeHtml(printPhotoDensityClass(layout))}" style="grid-template-columns: repeat(${columns}, minmax(0, 1fr)); grid-template-rows: repeat(${rows}, minmax(0, 1fr));">${cards}</div>
      ${pageNo}
    </section>`
  }).join('')

  printWindow.document.write(`<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>${escapeHtml(printPhotoProjectName.value)} 工程照片清单</title>
<style>
  @page { size: ${paperSize} ${orientation}; margin: ${paper.margin}mm; }
  * { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; }
  body { background: #f1f5f9; color: #0f172a; font-family: "Microsoft YaHei", Arial, sans-serif; }
  .sheet { width: ${paper.contentWidth}mm; height: ${paper.contentHeight}mm; margin: 0 auto 14px; padding: 0; background: #fff; page-break-after: always; break-after: page; display: flex; flex-direction: column; gap: 5px; overflow: hidden; }
  .sheet:last-child { page-break-after: auto; break-after: auto; }
  .subtitle { display: flex; flex-wrap: nowrap; justify-content: center; align-items: center; gap: 0 9px; text-align: center; color: #475569; font-size: 7.5px; line-height: 1.22; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  header { flex: 0 0 auto; padding: 0.6mm 1mm 0.6mm; }
  header.header-hidden .subtitle { visibility: hidden; }
  .photo-grid { flex: 1 1 auto; display: grid; column-gap: 2.5mm; row-gap: 3.2mm; padding-bottom: 2.3mm; min-height: 0; overflow: visible; }
  .photo-grid.density-compact { column-gap: 1.8mm; row-gap: 2.5mm; padding-bottom: 1.8mm; }
  .photo-grid.density-tiny { column-gap: 1mm; row-gap: 1.8mm; padding-bottom: 1.2mm; }
  .photo-card-print { position: relative; min-height: 0; border: 1px solid #cbd5e1; border-radius: 0; overflow: visible; display: flex; flex-direction: column; background: #fff; break-inside: avoid; page-break-inside: avoid; }
  .photo-card-print.borderless { border: 0; }
  .photo-grid.density-compact .photo-card-print,
  .photo-grid.density-tiny .photo-card-print { border-radius: 0; }
  .photo-image { position: relative; flex: 1 1 auto; min-height: 0; display: flex; align-items: center; justify-content: center; overflow: hidden; background: #fff; }
  .photo-image img { width: 100%; height: 100%; object-fit: contain; display: block; border-radius: 0; transform: rotate(var(--print-photo-rotation, 0deg)) scale(var(--print-photo-rotation-scale, 1)); transform-origin: center center; }
  .photo-empty { color: #94a3b8; font-size: 12px; }
  .photo-meta { position: absolute; z-index: 2; left: 0; right: 0; top: calc(100% + .35mm); bottom: auto; padding: 0 4px; border-top: 0; background: rgba(255,255,255,.9); color: #334155; font-size: 7.5px; line-height: 1.2; pointer-events: none; word-break: keep-all; }
  .photo-card-print.borderless .photo-meta { border-top: 0; }
  .photo-grid.density-compact .photo-meta { padding: 0 3px; font-size: 6.2px; line-height: 1.15; }
  .photo-grid.density-tiny .photo-meta { padding: 0 2px; font-size: 5px; line-height: 1.1; }
  .photo-meta div { margin: 0; }
  .photo-meta-line { display: flex; align-items: center; justify-content: center; gap: 5px; text-align: center; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .photo-meta-line span { flex: 0 0 10px; }
  .page-no { flex: 0 0 auto; text-align: center; color: #64748b; font-size: 8px; line-height: 1.2; }
  @media screen { body { padding: 12px; } .sheet { box-shadow: 0 10px 30px rgba(15,23,42,.16); } }
  @media print { body { background: #fff; } .sheet { margin: 0; box-shadow: none; } }
</style>
</head>
<body>
  ${pagesHtml}
  ${printPhotoRotationPrintScript()}
  <script>window.addEventListener('load', function () { window.focus(); setTimeout(function(){ if (window.__fitPrintPhotoImages) window.__fitPrintPhotoImages(); window.print(); }, 350); });<\/script>
</body>
</html>`)
  printWindow.document.close()
}

function printPhotoPreviewByBrowserLegacy() {
  if (!printPhotoPreview.value.open || printPhotoPreview.value.totalCount < 1) {
    showPlaceholderMessage('尚未生成照片清单预览，不能打印。')
    return
  }

  const paperSize = printPhotoPreview.value.paperSize || 'A4'
  const orientation = printPhotoPreview.value.orientation || 'portrait'
  const layout = printPhotoPreview.value.layout || '2x2'
  const { columns, rows } = parsePrintPhotoLayout(layout)
  const paper = printPaperDimensions(paperSize, orientation)
  const includeInfo = printPhotoPreview.value.includeInfo
  const includePageNo = printPhotoPreview.value.includePageNo
  const pages = printPhotoPreview.value.pages || []

  const printWindow = window.open('', '_blank', 'width=1200,height=850')
  if (!printWindow) {
    showPlaceholderMessage('浏览器拦截了打印窗口。请允许弹出窗口后重试。')
    return
  }

  const pagesHtml = pages.map((pageAssets, pageIndex) => {
    const startIndex = pages.slice(0, pageIndex).reduce((sum, page) => sum + page.length, 0)
    const cards = pageAssets.map((asset, itemIndex) => photoPrintCardHtml(asset, startIndex + itemIndex, includeInfo)).join('')
    const pageNo = includePageNo ? `<div class="page-no">第 ${pageIndex + 1} 页 / 共 ${pages.length} 页</div>` : ''

    return `<section class="sheet">
      <header>
        <div class="subtitle">
          <span>项目名称：${escapeHtml(currentProjectName.value)}</span>
          <span>照片总数：${escapeHtml(printPhotoPreview.value.totalCount)} 张</span>
          <span>生成时间：${escapeHtml(printPhotoPreview.value.createdAt)}</span>
          <span>版式：${escapeHtml(printPhotoPreview.value.optionsText)}</span>
        </div>
      </header>
      <div class="photo-grid layout-${escapeHtml(layout)} ${escapeHtml(printPhotoDensityClass(layout))}" style="grid-template-columns: repeat(${columns}, minmax(0, 1fr)); grid-template-rows: repeat(${rows}, minmax(0, 1fr));">${cards}</div>
      ${pageNo}
    </section>`
  }).join('')

  printWindow.document.write(`<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>${escapeHtml(printPhotoPreview.value.title)}</title>
<style>
  @page { size: ${paperSize} ${orientation}; margin: ${paper.margin}mm; }
  * { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; }
  body { background: #f1f5f9; color: #0f172a; font-family: "Microsoft YaHei", Arial, sans-serif; }
  .sheet { width: ${paper.contentWidth}mm; height: ${paper.contentHeight}mm; margin: 0 auto 14px; padding: 0; background: #fff; page-break-after: always; break-after: page; display: flex; flex-direction: column; gap: 5px; overflow: hidden; }
  .sheet:last-child { page-break-after: auto; break-after: auto; }
  .subtitle { display: flex; flex-wrap: nowrap; justify-content: center; align-items: center; gap: 0 9px; text-align: center; color: #475569; font-size: 7.5px; line-height: 1.22; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  header { flex: 0 0 auto; padding: 0.6mm 1mm 0.6mm; }
  header.header-hidden .subtitle { visibility: hidden; }
  .photo-grid { flex: 1 1 auto; display: grid; column-gap: 2.5mm; row-gap: 3.2mm; padding-bottom: 2.3mm; min-height: 0; overflow: visible; }
  .photo-grid.density-compact { column-gap: 1.8mm; row-gap: 2.5mm; padding-bottom: 1.8mm; }
  .photo-grid.density-tiny { column-gap: 1mm; row-gap: 1.8mm; padding-bottom: 1.2mm; }
  .photo-card-print { position: relative; min-height: 0; border: 1px solid #cbd5e1; border-radius: 0; overflow: visible; display: flex; flex-direction: column; background: #fff; break-inside: avoid; page-break-inside: avoid; }
  .photo-grid.density-compact .photo-card-print,
  .photo-grid.density-tiny .photo-card-print { border-radius: 0; }
  .photo-image { position: relative; flex: 1 1 auto; min-height: 0; display: flex; align-items: center; justify-content: center; overflow: hidden; background: #fff; }
  .photo-image img { width: 100%; height: 100%; object-fit: contain; display: block; border-radius: 0; transform: rotate(var(--print-photo-rotation, 0deg)) scale(var(--print-photo-rotation-scale, 1)); transform-origin: center center; }
  .photo-empty { color: #94a3b8; font-size: 12px; }
  .photo-meta { position: absolute; z-index: 2; left: 0; right: 0; top: calc(100% + .35mm); bottom: auto; padding: 0 4px; border-top: 0; background: rgba(255,255,255,.9); color: #334155; font-size: 7.5px; line-height: 1.2; pointer-events: none; word-break: keep-all; }
  .photo-grid.density-compact .photo-meta { padding: 0 3px; font-size: 6.2px; line-height: 1.15; }
  .photo-grid.density-tiny .photo-meta { padding: 0 2px; font-size: 5px; line-height: 1.1; }
  .photo-meta div { margin: 0; }
  .photo-meta-line { display: flex; align-items: center; justify-content: center; gap: 5px; text-align: center; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .photo-meta-line span { flex: 0 0 10px; }
  .page-no { flex: 0 0 auto; text-align: center; color: #64748b; font-size: 8px; line-height: 1.2; }
  @media screen { body { padding: 12px; } .sheet { box-shadow: 0 10px 30px rgba(15,23,42,.16); } }
  @media print { body { background: #fff; } .sheet { margin: 0; box-shadow: none; } }
</style>
</head>
<body>
  ${pagesHtml}
  ${printPhotoRotationPrintScript()}
  <script>window.addEventListener('load', function () { window.focus(); setTimeout(function(){ if (window.__fitPrintPhotoImages) window.__fitPrintPhotoImages(); window.print(); }, 350); });<\/script>
</body>
</html>`)
  printWindow.document.close()
}

function runMapSearch() {
  const keyword = mapSearchKeyword.value.trim()
  if (!keyword) {
    showPlaceholderMessage('请输入照片名称、编号、道路名称或备注关键词。搜索接口后续版本接入。')
    return
  }

  showPlaceholderMessage(`已收到搜索关键词：“${keyword}”。后续版本会按照片文件名、项目名称、标识、备注和坐标进行检索定位。`)
}

function zoomMapBy(delta) {
  if (!mapInstance) {
    return
  }

  const view = mapInstance.getView()
  const currentZoom = Number(view.getZoom() || 0)
  view.animate({
    zoom: currentZoom + delta,
    duration: 180,
  })
}

function zoomMapIn() {
  zoomMapBy(1)
}

function zoomMapOut() {
  zoomMapBy(-1)
}

function locateCurrentPosition() {
  if (!navigator.geolocation) {
    showPlaceholderMessage('当前浏览器不支持定位功能。')
    return
  }

  mapUiMessage.value = '正在读取当前位置……'
  mapUiPanel.value = 'message'

  navigator.geolocation.getCurrentPosition(
    (position) => {
      const longitude = position.coords.longitude
      const latitude = position.coords.latitude
      const coordinate = fromLonLat([longitude, latitude])

      if (mapInstance) {
        mapInstance.getView().animate({
          center: coordinate,
          zoom: 17,
          duration: 420,
        })
      }

      mapUiMessage.value = `已定位到当前位置：${latitude.toFixed(6)}, ${longitude.toFixed(6)}`
    },
    (error) => {
      mapUiMessage.value = `读取当前位置失败：${error.message || '浏览器未授权定位'}`
    },
    {
      enableHighAccuracy: true,
      timeout: 8000,
      maximumAge: 30000,
    },
  )
}

function toggleMapPanel(panelName) {
  mapUiPanel.value = mapUiPanel.value === panelName ? null : panelName
}

function closeMapPanel() {
  mapUiPanel.value = null
}

function maplibreDebug(message, payload = undefined) {
  if (payload === undefined) {
    console.log(`[MapLibreDebug] ${message}`)
    return
  }

  console.log(`[MapLibreDebug] ${message}`, payload)
}

function maplibreDebugError(message, payload = undefined) {
  if (payload === undefined) {
    console.error(`[MapLibreDebug] ${message}`)
    return
  }

  console.error(`[MapLibreDebug] ${message}`, payload)
}

function maplibreDebugWarn(message, payload = undefined) {
  if (payload === undefined) {
    console.warn(`[MapLibreDebug] ${message}`)
    return
  }

  console.warn(`[MapLibreDebug] ${message}`, payload)
}

function territoryDebug(message, payload = undefined) {
  if (payload === undefined) {
    console.log(`[MapLibreTerritoryDebug] ${message}`)
    return
  }

  console.log(`[MapLibreTerritoryDebug] ${message}`, payload)
}

function territoryDebugWarn(message, payload = undefined) {
  if (payload === undefined) {
    console.warn(`[MapLibreTerritoryDebug] ${message}`)
    return
  }

  console.warn(`[MapLibreTerritoryDebug] ${message}`, payload)
}

function territoryDebugError(message, payload = undefined) {
  if (payload === undefined) {
    console.error(`[MapLibreTerritoryDebug] ${message}`)
    return
  }

  console.error(`[MapLibreTerritoryDebug] ${message}`, payload)
}

function maplibreSwitchDebug(message, payload = undefined) {
  if (payload === undefined) {
    console.log(`[MapLibreSwitchDebug] ${message}`)
    return
  }

  console.log(`[MapLibreSwitchDebug] ${message}`, payload)
}

function maplibreSwitchWarn(message, payload = undefined) {
  if (payload === undefined) {
    console.warn(`[MapLibreSwitchDebug] ${message}`)
    return
  }

  console.warn(`[MapLibreSwitchDebug] ${message}`, payload)
}

function saveBasemapKey(key) {
  try {
    window.localStorage.setItem(BASEMAP_STORAGE_KEY, key)
  } catch {
    // localStorage may be unavailable; keep the map usable.
  }
}

function maplibreSwitchSnapshot(requestId = currentBasemapRequestId, targetBasemap = pendingBasemap.value) {
  return {
    requestId,
    targetBasemap,
    activeBasemap: activeBasemap.value,
    pendingBasemap: pendingBasemap.value,
    lastSuccessfulBasemap: lastSuccessfulBasemap.value,
    activeBasemapRequestId,
    currentBasemapRequestId,
    isStale: requestId !== currentBasemapRequestId,
    isDestroyingVectorMap: vectorMapDestroying,
  }
}

function clearMaplibreLoadTimeout(reason, requestId = currentBasemapRequestId) {
  if (!maplibreLoadTimeout) {
    return
  }

  maplibreSwitchDebug('clear old timeout', {
    reason,
    timeoutRequestId: maplibreLoadTimeoutRequestId,
    ...maplibreSwitchSnapshot(requestId),
  })
  clearTimeout(maplibreLoadTimeout)
  maplibreLoadTimeout = null
  maplibreLoadTimeoutRequestId = null
}

function beginBasemapRequest(targetBasemap, options = {}) {
  currentBasemapRequestId += 1
  const requestId = currentBasemapRequestId
  pendingBasemap.value = targetBasemap
  vectorMapFallbackTriggered.value = false
  vectorBasemapReady.value = false
  maplibreErrorMessage.value = ''
  clearMaplibreLoadTimeout('new basemap request', requestId)
  maplibreSwitchDebug('start request', {
    persist: options.persist !== false,
    ...maplibreSwitchSnapshot(requestId, targetBasemap),
  })
  return requestId
}

function isStaleBasemapRequest(requestId, targetBasemap, reason) {
  const stale = requestId !== currentBasemapRequestId
  if (stale) {
    maplibreSwitchWarn('ignore stale callback', {
      reason,
      ...maplibreSwitchSnapshot(requestId, targetBasemap),
    })
  }
  return stale
}

function maplibreContainerSnapshot() {
  const container = maplibreTarget.value
  const containerRect = container?.getBoundingClientRect()
  const canvas = maplibreInstance?.getCanvas?.()
  const canvasRect = canvas?.getBoundingClientRect?.()
  const view = currentMaplibreView()
  const style = maplibreInstance?.getStyle?.()
  const sources = style?.sources ? Object.keys(style.sources) : []
  const layers = Array.isArray(style?.layers) ? style.layers : []

  return {
    activeBasemap: activeBasemap.value,
    pendingBasemap: pendingBasemap.value,
    lastSuccessfulBasemap: lastSuccessfulBasemap.value,
    currentBasemapRequestId,
    activeBasemapRequestId,
    currentVectorBasemapKey: currentVectorBasemapKey.value,
    vectorMapInitializing: vectorMapInitializing.value,
    vectorMapLoaded: vectorMapLoaded.value,
    vectorMapFailed: vectorMapFailed.value,
    vectorMapFallbackTriggered: vectorMapFallbackTriggered.value,
    vectorBasemapReady: vectorBasemapReady.value,
    vectorMapDestroying,
    containerExists: Boolean(container),
    containerWidth: Math.round(containerRect?.width || 0),
    containerHeight: Math.round(containerRect?.height || 0),
    canvasExists: Boolean(canvas),
    canvasWidth: Math.round(canvasRect?.width || canvas?.width || 0),
    canvasHeight: Math.round(canvasRect?.height || canvas?.height || 0),
    center: view.center,
    zoom: view.zoom,
    openLayersZoom: view.openLayersZoom,
    maplibreZoomOffset: MAPLIBRE_ZOOM_OFFSET,
    hasStyle: Boolean(style),
    sourceCount: sources.length,
    sources,
    layerCount: layers.length,
    loaded: Boolean(maplibreInstance?.loaded?.()),
    styleLoaded: Boolean(maplibreInstance?.isStyleLoaded?.()),
  }
}

function vectorBasemapEvidence(signals = {}) {
  const snapshot = maplibreContainerSnapshot()
  const canvasOk = Boolean(snapshot.canvasWidth && snapshot.canvasHeight)
  const styleOk = Boolean(snapshot.sourceCount && snapshot.layerCount)
  const targetBasemap = signals.targetBasemap || pendingBasemap.value || currentVectorBasemapKey.value
  const reasons = []

  if (vectorBasemapReady.value) {
    reasons.push('vector-ready-state')
  }

  if (targetBasemap && isVectorBasemapKey(targetBasemap)
    && (activeBasemap.value === targetBasemap || lastSuccessfulBasemap.value === targetBasemap)) {
    reasons.push('target-already-active-or-successful')
  }

  if (canvasOk && styleOk && (signals.sawLoad || signals.sawStyleData)) {
    reasons.push('style-event-with-canvas')
  }

  if (canvasOk && styleOk && (signals.sawSourceData || signals.sawTileData || signals.sawLoadedTile)) {
    reasons.push('source-event-with-canvas')
  }

  if (canvasOk && styleOk && signals.tileProbeOk
    && (signals.sawStyleData || signals.sawSourceData || signals.sawLoad)) {
    reasons.push('tile-probe-and-maplibre-events')
  }

  return {
    ready: reasons.length > 0,
    reasons,
    canvasOk,
    styleOk,
    snapshot,
  }
}

function markVectorBasemapReady(requestId, targetBasemap, reason, options = {}) {
  if (isStaleBasemapRequest(requestId, targetBasemap, reason)) {
    return false
  }

  const snapshot = maplibreContainerSnapshot()
  if (!snapshot.canvasWidth || !snapshot.canvasHeight || !snapshot.sourceCount || !snapshot.layerCount) {
    maplibreSwitchWarn('vector basemap ready deferred', {
      reason,
      snapshot,
      ...maplibreSwitchSnapshot(requestId, targetBasemap),
    })
    return false
  }

  clearMaplibreLoadTimeout('vector basemap ready', requestId)
  vectorMapInitializing.value = false
  vectorMapLoaded.value = true
  vectorMapFailed.value = false
  vectorMapFallbackTriggered.value = false
  vectorBasemapReady.value = true
  currentVectorBasemapKey.value = targetBasemap
  activeBasemap.value = targetBasemap
  pendingBasemap.value = null
  lastSuccessfulBasemap.value = targetBasemap
  activeBasemapRequestId = requestId

  if (mapBaseLayer) {
    mapBaseLayer.setVisible(false)
  }

  if (options.persist !== false) {
    saveBasemapKey(targetBasemap)
  }

  maplibreErrorMessage.value = ''
  maplibreSwitchDebug('clear basemap error on success', {
    reason,
    ...maplibreSwitchSnapshot(requestId, targetBasemap),
  })
  maplibreSwitchDebug('vector basemap ready', {
    reason,
    snapshot,
    ...maplibreSwitchSnapshot(requestId, targetBasemap),
  })
  logMaplibreSnapshot('init success')
  syncMaplibreToOpenLayers(`basemap-ready:${reason}`)
  return true
}

function shouldFallbackVectorBasemap(requestId, targetBasemap, reason, detail = {}, signals = {}) {
  if (isStaleBasemapRequest(requestId, targetBasemap, reason)) {
    return false
  }

  const evidence = vectorBasemapEvidence({ ...signals, targetBasemap })
  const message = `${detail?.name || ''} ${detail?.message || ''} ${detail?.reason || ''} ${reason || ''}`.toLowerCase()

  if (vectorMapDestroying
    || message.includes('abort')
    || message.includes('aborted')
    || message.includes('canceled')
    || message.includes('cancelled')) {
    maplibreSwitchWarn('fallback blocked by non-fatal maplibre lifecycle error', {
      reason,
      detail,
      evidence,
      ...maplibreSwitchSnapshot(requestId, targetBasemap),
    })
    return false
  }

  if (activeBasemap.value === targetBasemap
    || lastSuccessfulBasemap.value === targetBasemap
    || vectorBasemapReady.value
    || evidence.ready) {
    maplibreSwitchWarn('fallback blocked by ready state', {
      reason,
      detail,
      evidence,
      ...maplibreSwitchSnapshot(requestId, targetBasemap),
    })
    if (evidence.ready && isVectorBasemapKey(targetBasemap)) {
      markVectorBasemapReady(requestId, targetBasemap, `fallback-blocked:${reason}`)
    }
    return false
  }

  const hardFailureReason = /fetch|parse|constructor|container size|canvas size|init failed|fatal|timeout|unavailable/i.test(reason || '')
  const hasAnySuccessSignal = Boolean(signals.sawLoad
    || signals.sawStyleData
    || signals.sawSourceData
    || signals.sawTileData
    || signals.sawLoadedTile
    || signals.tileProbeOk)
  const noCanvas = !evidence.snapshot.canvasWidth || !evidence.snapshot.canvasHeight
  const noStyle = !evidence.snapshot.sourceCount || !evidence.snapshot.layerCount
  const allowed = Boolean(noCanvas || noStyle || (hardFailureReason && !hasAnySuccessSignal))

  maplibreSwitchDebug(allowed ? 'fallback allowed' : 'fallback blocked by weak failure evidence', {
    reason,
    detail,
    hardFailureReason,
    hasAnySuccessSignal,
    noCanvas,
    noStyle,
    evidence,
    ...maplibreSwitchSnapshot(requestId, targetBasemap),
  })

  return allowed
}

function logMaplibreSnapshot(label) {
  maplibreDebug(label, maplibreContainerSnapshot())
}

function ensureMaplibreCss() {
  if (document.getElementById(MAPLIBRE_CSS_ID)) {
    return
  }

  const link = document.createElement('link')
  link.id = MAPLIBRE_CSS_ID
  link.rel = 'stylesheet'
  link.href = MAPLIBRE_CSS_URL
  document.head.appendChild(link)
}

function loadMaplibre() {
  maplibreDebug('loader requested', {
    hasGlobal: Boolean(window.maplibregl),
    hasPendingPromise: Boolean(maplibreLoaderPromise),
    scriptUrl: MAPLIBRE_SCRIPT_URL,
    cssUrl: MAPLIBRE_CSS_URL,
  })

  if (window.maplibregl) {
    maplibreDebug('global already available')
    return Promise.resolve(window.maplibregl)
  }

  if (maplibreLoaderPromise) {
    return maplibreLoaderPromise
  }

  ensureMaplibreCss()
  maplibreDebug('script load start')

  maplibreLoaderPromise = new Promise((resolve, reject) => {
    const existing = document.getElementById(MAPLIBRE_SCRIPT_ID)

    if (existing) {
      existing.addEventListener('load', () => {
        if (window.maplibregl) {
          resolve(window.maplibregl)
        } else {
          reject(new Error('MapLibre global is unavailable.'))
        }
      }, { once: true })
      existing.addEventListener('error', reject, { once: true })
      return
    }

    const script = document.createElement('script')
    script.id = MAPLIBRE_SCRIPT_ID
    script.src = MAPLIBRE_SCRIPT_URL
    script.async = true
    script.onload = () => {
      if (window.maplibregl) {
        maplibreDebug('script load success')
        resolve(window.maplibregl)
      } else {
        reject(new Error('MapLibre global is unavailable.'))
      }
    }
    script.onerror = () => {
      maplibreDebugError('script load failed')
      reject(new Error('MapLibre script failed to load.'))
    }
    document.head.appendChild(script)
  }).catch((error) => {
    maplibreLoaderPromise = null
    throw error
  })

  return maplibreLoaderPromise
}

function maplibreStyleUrl(key) {
  const item = basemapConfig[key]
  return item?.styleUrl || basemapConfig['vector-colorful'].styleUrl
}

function maplibreBasemapConfig(key) {
  return basemapConfig[key] || basemapConfig['vector-colorful']
}

function isArcgisVectorBasemapKey(key) {
  return maplibreBasemapConfig(key)?.styleKind === 'arcgis'
}

function normalizeShortbreadVectorStyleForMapLibre(styleJson, key) {
  const next = JSON.parse(JSON.stringify(styleJson || {}))
  const config = maplibreBasemapConfig(key)
  const resources = vectorBasemapResources[config.resourceKey || 'shortbread'] || vectorBasemapResources.shortbread
  const sourceEntries = Object.entries(next.sources || {})

  if (!sourceEntries.length) {
    throw new Error('Shortbread style has no usable vector source.')
  }

  for (const [sourceId, source] of sourceEntries) {
    if ((source?.type === 'vector' || Array.isArray(source?.tiles) || source?.url) && !Array.isArray(source?.tiles) && !source?.url) {
      next.sources[sourceId] = {
        ...source,
        type: 'vector',
        tiles: resources.tiles,
        minzoom: resources.minzoom,
        maxzoom: resources.maxzoom,
        attribution: resources.attribution,
      }
      delete next.sources[sourceId].url
    }
  }

  if (!next.glyphs && resources.glyphs) {
    next.glyphs = resources.glyphs
  }

  if (!next.sprite && resources.sprite) {
    next.sprite = resources.sprite
  }

  maplibreDebug('shortbread style normalized from local public asset', {
    key,
    styleUrl: config.styleUrl,
    fallbackTiles: resources.tiles,
    glyphs: next.glyphs || null,
    sprite: next.sprite || null,
    sourceCount: Object.keys(next.sources || {}).length,
    layerCount: Array.isArray(next.layers) ? next.layers.length : 0,
  })

  return next
}

function maplibreStyleSummary(styleJson) {
  const sourceEntries = Object.entries(styleJson?.sources || {})
  return {
    version: styleJson?.version,
    sourceCount: sourceEntries.length,
    sources: sourceEntries.map(([id, source]) => ({
      id,
      type: source?.type,
      url: source?.url || null,
      tiles: Array.isArray(source?.tiles) ? source.tiles.slice(0, 3) : [],
      minzoom: source?.minzoom,
      maxzoom: source?.maxzoom,
    })),
    layerCount: Array.isArray(styleJson?.layers) ? styleJson.layers.length : 0,
    hasGlyphs: Boolean(styleJson?.glyphs),
    glyphs: styleJson?.glyphs || null,
    hasSprite: Boolean(styleJson?.sprite),
    sprite: styleJson?.sprite || null,
  }
}

function resolveStyleResourceUrl(baseStyleUrl, resourcePath) {
  if (!resourcePath || typeof resourcePath !== 'string') {
    return resourcePath
  }

  if (/^https?:\/\//i.test(resourcePath)) {
    return resourcePath
  }

  try {
    return new URL(resourcePath, baseStyleUrl).toString()
  } catch (error) {
    territoryDebugWarn('resource url resolve failed', {
      baseStyleUrl,
      resourcePath,
      error,
    })
    return resourcePath
  }
}

function styleSourceLayerList(styleJson) {
  return [...new Set((styleJson?.layers || [])
    .map((layer) => layer?.['source-layer'])
    .filter(Boolean))]
}

function territoryStyleDiagnostics(styleJson, styleUrl) {
  if (!styleJson) {
    return
  }

  const sourceEntries = Object.entries(styleJson.sources || {})
  const layers = Array.isArray(styleJson.layers) ? styleJson.layers : []
  const layerSourceIds = new Set(layers.map((layer) => layer?.source).filter(Boolean))
  const sourceIds = new Set(sourceEntries.map(([id]) => id))
  const unsupportedLayerTypes = layers
    .filter((layer) => layer?.type && !SUPPORTED_MAPLIBRE_LAYER_TYPES.has(layer.type))
    .map((layer) => ({ id: layer.id, type: layer.type }))
  const missingSourceLayers = layers
    .filter((layer) => layer?.source && sourceIds.has(layer.source) && !layer?.['source-layer'] && layer.type !== 'background' && styleJson.sources?.[layer.source]?.type === 'vector')
    .map((layer) => layer.id)
  const missingSources = [...layerSourceIds].filter((sourceId) => !sourceIds.has(sourceId))

  territoryDebug('raw style diagnostics', {
    styleUrl,
    version: styleJson.version,
    sourceKeys: sourceEntries.map(([id]) => id),
    layerCount: layers.length,
    glyphs: styleJson.glyphs || null,
    sprite: styleJson.sprite || null,
    sources: sourceEntries.map(([id, source]) => ({
      id,
      type: source?.type,
      url: source?.url || null,
      tiles: Array.isArray(source?.tiles) ? source.tiles.slice(0, 3) : [],
      minzoom: source?.minzoom,
      maxzoom: source?.maxzoom,
      hasArcgisUrl: typeof source?.url === 'string' && /VectorTileServer/i.test(source.url),
    })),
    hasRelativeGlyphs: Boolean(styleJson.glyphs && !/^https?:\/\//i.test(styleJson.glyphs)),
    hasRelativeSprite: Boolean(typeof styleJson.sprite === 'string' && !/^https?:\/\//i.test(styleJson.sprite)),
    unsupportedLayerTypes,
    missingSources,
    missingSourceLayers,
    sourceLayerList: styleSourceLayerList(styleJson),
    arcgisLikeFields: Object.keys(styleJson).filter((key) => /^esri/i.test(key) || /^arcgis/i.test(key)),
  })
}

function isArcgisVectorSource(source) {
  const url = String(source?.url || '')
  const tiles = Array.isArray(source?.tiles) ? source.tiles.join(' ') : ''
  return source?.type === 'vector'
    || /VectorTileServer/i.test(url)
    || /\.pbf|\.mvt/i.test(tiles)
}

function normalizeArcgisVectorStyleForMapLibre(styleJson, styleUrl) {
  const next = JSON.parse(JSON.stringify(styleJson || {}))
  const sourceEntries = Object.entries(next.sources || {})
  const vectorSourceEntries = sourceEntries.filter(([, source]) => isArcgisVectorSource(source))

  if (!vectorSourceEntries.length) {
    throw new Error('ArcGIS style has no usable vector source.')
  }

  const primarySourceId = vectorSourceEntries[0][0]

  if (typeof next.glyphs === 'string') {
    next.glyphs = resolveStyleResourceUrl(styleUrl, next.glyphs)
    territoryDebug('normalized glyphs', next.glyphs)
  }

  if (typeof next.sprite === 'string') {
    next.sprite = resolveStyleResourceUrl(styleUrl, next.sprite)
    territoryDebug('normalized sprite', next.sprite)
  }

  for (const [sourceId, source] of vectorSourceEntries) {
    next.sources[sourceId] = {
      ...source,
      type: 'vector',
      tiles: [TERRITORY_VECTOR_TILE_URL],
      minzoom: 0,
      maxzoom: 14,
      scheme: 'xyz',
    }
    delete next.sources[sourceId].url
  }

  const validSourceIds = new Set(Object.keys(next.sources || {}))
  const sourceLayerList = styleSourceLayerList(next)
  const normalizedLayers = []
  const droppedLayers = []
  const repairedLayerSources = []

  for (const layer of next.layers || []) {
    if (!layer?.id || !SUPPORTED_MAPLIBRE_LAYER_TYPES.has(layer.type)) {
      droppedLayers.push({ id: layer?.id, reason: 'unsupported layer type', type: layer?.type })
      continue
    }

    const normalizedLayer = { ...layer }

    if (normalizedLayer.source && !validSourceIds.has(normalizedLayer.source)) {
      repairedLayerSources.push({
        id: normalizedLayer.id,
        from: normalizedLayer.source,
        to: primarySourceId,
      })
      normalizedLayer.source = primarySourceId
    }

    if (normalizedLayer.source && next.sources?.[normalizedLayer.source]?.type === 'vector' && !normalizedLayer['source-layer']) {
      droppedLayers.push({ id: normalizedLayer.id, reason: 'missing source-layer', source: normalizedLayer.source })
      continue
    }

    normalizedLayers.push(normalizedLayer)
  }

  next.layers = normalizedLayers
  territoryDebug('normalized style summary', {
    primarySourceId,
    sourceLayerList,
    repairedLayerSources,
    droppedLayerCount: droppedLayers.length,
    droppedLayers: droppedLayers.slice(0, 30),
    layerCount: next.layers.length,
    sources: Object.entries(next.sources || {}).map(([id, source]) => ({
      id,
      type: source?.type,
      tiles: source?.tiles,
      minzoom: source?.minzoom,
      maxzoom: source?.maxzoom,
      scheme: source?.scheme,
    })),
  })

  if (!next.layers.length) {
    throw new Error('ArcGIS style normalization removed all layers.')
  }

  return next
}

function createMinimalTerritoryStyle(rawStyleJson = null) {
  const sourceLayers = styleSourceLayerList(rawStyleJson).slice(0, 36)
  const layers = [
    {
      id: 'territory-background',
      type: 'background',
      paint: {
        'background-color': '#f8fafc',
      },
    },
  ]

  for (const sourceLayer of sourceLayers) {
    const safeId = String(sourceLayer).replace(/[^a-z0-9_-]/gi, '-').toLowerCase()
    layers.push({
      id: `territory-fill-${safeId}`,
      type: 'fill',
      source: 'territory',
      'source-layer': sourceLayer,
      filter: ['==', ['geometry-type'], 'Polygon'],
      paint: {
        'fill-color': '#edf2f7',
        'fill-opacity': 0.72,
        'fill-outline-color': '#d6dde8',
      },
    })
    layers.push({
      id: `territory-line-${safeId}`,
      type: 'line',
      source: 'territory',
      'source-layer': sourceLayer,
      filter: ['==', ['geometry-type'], 'LineString'],
      paint: {
        'line-color': '#aab7c7',
        'line-width': [
          'interpolate',
          ['linear'],
          ['zoom'],
          4,
          0.35,
          10,
          0.8,
          14,
          1.4,
        ],
        'line-opacity': 0.72,
      },
    })
  }

  territoryDebug('minimal territory style built', {
    sourceLayerCount: sourceLayers.length,
    sourceLayers,
    layerCount: layers.length,
  })

  return {
    version: 8,
    name: 'Charted Territory Map - minimal fallback',
    sources: {
      territory: {
        type: 'vector',
        tiles: [TERRITORY_VECTOR_TILE_URL],
        minzoom: 0,
        maxzoom: 14,
        scheme: 'xyz',
      },
    },
    layers,
  }
}

function firstTileProbeUrl(styleJson) {
  const source = Object.values(styleJson?.sources || {}).find((item) => Array.isArray(item?.tiles) && item.tiles.length > 0)
  const template = source?.tiles?.[0]

  if (!template || /\{bbox/i.test(template)) {
    return null
  }

  return template
    .replace(/\{z\}/g, '0')
    .replace(/\{x\}/g, '0')
    .replace(/\{y\}/g, '0')
}

async function probeMaplibreTile(styleJson) {
  const tileUrl = firstTileProbeUrl(styleJson)

  if (!tileUrl) {
    maplibreDebug('tile probe skipped', {
      reason: 'no direct {z}/{x}/{y} tile template found',
    })
    return false
  }

  maplibreDebug('tile probe start', { tileUrl })

  try {
    const response = await fetch(tileUrl)
    maplibreDebug('tile probe response', {
      tileUrl,
      ok: response.ok,
      status: response.status,
      contentType: response.headers.get('content-type'),
      corsVisible: response.type,
    })
    return response.ok
  } catch (error) {
    maplibreDebugError('tile probe failed', {
      tileUrl,
      error,
    })
    return false
  }
}

async function fetchMaplibreStyleForDiagnostics(styleUrl, key = '') {
  maplibreDebug('style fetch start', { styleUrl })
  const response = await fetch(styleUrl, { cache: 'no-cache' })
  maplibreDebug('style fetch response', {
    styleUrl,
    ok: response.ok,
    status: response.status,
    statusText: response.statusText,
    contentType: response.headers.get('content-type'),
    corsVisible: response.type,
  })

  if (!response.ok) {
    throw new Error(`Style fetch failed: ${response.status} ${response.statusText}`)
  }

  const styleJson = await response.json()
  const summary = maplibreStyleSummary(styleJson)
  maplibreDebug('style json parsed', summary)

  if (isArcgisVectorBasemapKey(key)) {
    territoryStyleDiagnostics(styleJson, styleUrl)
  }

  if (!styleJson || Number(styleJson.version) !== 8) {
    throw new Error(`Style is not a MapLibre style v8 document. version=${styleJson?.version}`)
  }

  if (!summary.sourceCount) {
    throw new Error('Style has no sources.')
  }

  if (!summary.layerCount) {
    throw new Error('Style has no layers.')
  }

  probeMaplibreTile(styleJson)
  return styleJson
}

function prepareMaplibreStyleForBasemap(key, rawStyleJson, styleUrl, options = {}) {
  const config = maplibreBasemapConfig(key)

  if (config.styleKind === 'shortbread') {
    return normalizeShortbreadVectorStyleForMapLibre(rawStyleJson, key)
  }

  if (!isArcgisVectorBasemapKey(key)) {
    return styleUrl
  }

  if (options.minimalTerritory) {
    return createMinimalTerritoryStyle(rawStyleJson)
  }

  return normalizeArcgisVectorStyleForMapLibre(rawStyleJson, styleUrl)
}

function openLayersZoomToMaplibreZoom(zoom) {
  const safeZoom = Number.isFinite(zoom) ? zoom : 10
  return Math.max(0, safeZoom + MAPLIBRE_ZOOM_OFFSET)
}

function currentMaplibreView() {
  const view = mapInstance?.getView()
  const center = view?.getCenter()
  const zoom = view?.getZoom()
  const [longitude, latitude] = center ? toLonLat(center) : [113.3077, 33.735]
  const openLayersZoom = Number.isFinite(zoom) ? zoom : 10

  return {
    center: [longitude, latitude],
    openLayersZoom,
    zoom: openLayersZoomToMaplibreZoom(openLayersZoom),
  }
}

function logMaplibrePixelDelta(reason, view) {
  if (!maplibreInstance || !mapInstance || maplibreSyncDebugCount >= MAPLIBRE_SYNC_DEBUG_LIMIT) {
    return
  }

  const samples = (mapAssets.value || [])
    .filter((asset) => isValidMapAsset(asset))
    .slice(0, 3)

  if (samples.length === 0) {
    return
  }

  maplibreSyncDebugCount += 1
  const deltas = samples.map((asset) => {
    const latitude = parseCoordinate(asset.latitude)
    const longitude = parseCoordinate(asset.longitude)
    const coordinate = fromLonLat([longitude, latitude])
    const openLayersPoint = mapInstance.getPixelFromCoordinate(coordinate)
    const maplibrePoint = maplibreInstance.project([longitude, latitude])

    return {
      assetId: asset.id,
      openLayersPoint,
      maplibrePoint: maplibrePoint ? [maplibrePoint.x, maplibrePoint.y] : null,
      dx: openLayersPoint && maplibrePoint ? Number((maplibrePoint.x - openLayersPoint[0]).toFixed(2)) : null,
      dy: openLayersPoint && maplibrePoint ? Number((maplibrePoint.y - openLayersPoint[1]).toFixed(2)) : null,
    }
  })

  const openLayersSize = mapInstance.getSize?.() || []
  const maplibreCanvas = maplibreInstance.getCanvas?.()
  console.log('[MapLibreSyncDebug] pixel delta', {
    reason,
    openLayersZoom: view.openLayersZoom,
    maplibreZoom: maplibreInstance.getZoom?.(),
    targetMaplibreZoom: view.zoom,
    zoomOffset: MAPLIBRE_ZOOM_OFFSET,
    openLayersCenter: view.center,
    maplibreCenter: maplibreInstance.getCenter?.()?.toArray?.(),
    openLayersSize,
    maplibreCanvasSize: [maplibreCanvas?.clientWidth || 0, maplibreCanvas?.clientHeight || 0],
    deltas,
  })
}

function syncMaplibreToOpenLayers(reason = 'sync') {
  if (!maplibreInstance || !mapInstance || (!isVectorBasemapKey(activeBasemap.value) && !currentVectorBasemapKey.value)) {
    return
  }

  const view = currentMaplibreView()
  try {
    maplibreInstance.resize()
    maplibreInstance.jumpTo({
      center: view.center,
      zoom: view.zoom,
      bearing: 0,
      pitch: 0,
    })
    logMaplibrePixelDelta(reason, view)
  } catch (error) {
    console.error('MapLibre vector basemap sync failed.', error)
  }
}

function scheduleMaplibreSync(reason = 'scheduled') {
  if (maplibreSyncFrame) {
    return
  }

  maplibreSyncFrame = requestAnimationFrame(() => {
    maplibreSyncFrame = null
    syncMaplibreToOpenLayers(reason)
  })
}

function bindMaplibreSyncEvents() {
  if (!mapInstance || maplibreSyncEventKeys.length > 0) {
    return
  }

  const view = mapInstance.getView()
  maplibreSyncEventKeys = [
    view.on('change:center', () => scheduleMaplibreSync('view-change-center')),
    view.on('change:resolution', () => scheduleMaplibreSync('view-change-resolution')),
    view.on('change:rotation', () => scheduleMaplibreSync('view-change-rotation')),
    mapInstance.on('movestart', () => syncMaplibreToOpenLayers('movestart')),
    mapInstance.on('postrender', () => scheduleMaplibreSync('postrender')),
    mapInstance.on('moveend', () => syncMaplibreToOpenLayers('moveend')),
    mapInstance.on('change:size', () => scheduleMaplibreSync('change-size')),
  ]
}

function unbindMaplibreSyncEvents() {
  if (maplibreSyncEventKeys.length > 0) {
    unByKey(maplibreSyncEventKeys)
    maplibreSyncEventKeys = []
  }

  clearMaplibreLoadTimeout('unbind maplibre sync events')

  if (maplibreSyncFrame) {
    cancelAnimationFrame(maplibreSyncFrame)
    maplibreSyncFrame = null
  }
}

function clearMaplibreEventHandlers(reason = 'clear handlers') {
  if (!maplibreEventHandlers.length) {
    return
  }

  maplibreSwitchDebug('clear maplibre event handlers', {
    reason,
    count: maplibreEventHandlers.length,
    ...maplibreSwitchSnapshot(),
  })

  for (const binding of maplibreEventHandlers) {
    try {
      binding.instance?.off?.(binding.type, binding.handler)
    } catch (error) {
      maplibreDebugWarn('remove maplibre event handler failed', {
        reason,
        type: binding.type,
        error,
      })
    }
  }

  maplibreEventHandlers = []
}

function bindMaplibreEvent(instance, type, handler) {
  instance.on(type, handler)
  maplibreEventHandlers.push({ instance, type, handler })
}

function destroyMaplibreBasemap() {
  maplibreLoadSerial += 1
  unbindMaplibreSyncEvents()
  clearMaplibreEventHandlers('destroy vector basemap')
  maplibreDebug('destroy vector basemap')
  vectorMapDestroying = true
  vectorMapInitializing.value = false
  vectorMapLoaded.value = false
  vectorBasemapReady.value = false
  currentVectorBasemapKey.value = null

  if (maplibreInstance) {
    try {
      maplibreInstance.remove()
    } catch (error) {
      console.error('MapLibre vector basemap cleanup failed.', error)
    }
    maplibreInstance = null
  }

  if (maplibreTarget.value) {
    maplibreTarget.value.innerHTML = ''
  }

  window.setTimeout(() => {
    vectorMapDestroying = false
  }, 250)
}

function fallbackToStandardBasemap(reason, error = null, requestId = currentBasemapRequestId, targetBasemap = pendingBasemap.value) {
  if (isStaleBasemapRequest(requestId, targetBasemap, reason)) {
    return
  }

  if (vectorMapFallbackTriggered.value) {
    maplibreDebugWarn('fallback skipped because it has already been triggered', {
      reason,
      error,
      snapshot: maplibreContainerSnapshot(),
      switchState: maplibreSwitchSnapshot(requestId, targetBasemap),
    })
    return
  }

  if (!shouldFallbackVectorBasemap(requestId, targetBasemap, reason, error)) {
    return
  }

  clearMaplibreLoadTimeout('fallback', requestId)
  vectorMapFallbackTriggered.value = true
  vectorMapInitializing.value = false
  vectorMapLoaded.value = false
  vectorMapFailed.value = true
  vectorBasemapReady.value = false
  pendingBasemap.value = null
  maplibreDebugError('fallback to standard map', {
    reason,
    error,
    snapshot: maplibreContainerSnapshot(),
    switchState: maplibreSwitchSnapshot(requestId, targetBasemap),
  })
  maplibreSwitchWarn('fallback to last successful basemap', {
    reason,
    fallbackBasemap: 'standard',
    previousSuccessfulBasemap: lastSuccessfulBasemap.value,
    ...maplibreSwitchSnapshot(requestId, targetBasemap),
  })

  maplibreErrorMessage.value = '矢量底图加载失败，已自动回退标准地图。请查看浏览器控制台 [MapLibreDebug] 日志。'
  activeBasemap.value = 'standard'
  lastSuccessfulBasemap.value = 'standard'
  activeBasemapRequestId = requestId
  saveBasemapKey('standard')
  destroyMaplibreBasemap()

  if (mapBaseLayer) {
    mapBaseLayer.setVisible(true)
  }
}

function maplibreErrorDetail(event) {
  const error = event?.error || event || {}
  const message = String(error?.message || event?.message || '')

  return {
    error,
    name: error?.name || event?.name || '',
    message,
    status: error?.status || event?.status || '',
    statusCode: error?.statusCode || event?.statusCode || '',
    url: error?.url || event?.url || error?.request?.url || '',
    sourceId: event?.sourceId || '',
    tile: event?.tile || null,
    tileState: event?.tile?.state || '',
    targetType: event?.target?.constructor?.name || '',
    currentVectorBasemapKey: currentVectorBasemapKey.value,
    vectorMapInitializing: vectorMapInitializing.value,
    vectorMapLoaded: vectorMapLoaded.value,
    vectorMapFailed: vectorMapFailed.value,
    vectorMapFallbackTriggered: vectorMapFallbackTriggered.value,
    vectorMapDestroying,
    activeBasemap: activeBasemap.value,
    pendingBasemap: pendingBasemap.value,
    currentBasemapRequestId,
    activeBasemapRequestId,
  }
}

function isAbortLikeMaplibreError(detail) {
  const text = `${detail.name} ${detail.message}`.toLowerCase()
  return text.includes('abort') || text.includes('aborted') || text.includes('canceled') || text.includes('cancelled')
}

function isResourceMaplibreError(detail) {
  const text = `${detail.message} ${detail.url} ${detail.sourceId}`.toLowerCase()
  return Boolean(detail.tile)
    || text.includes('tile')
    || text.includes('glyph')
    || text.includes('sprite')
    || text.includes('.pbf')
    || text.includes('.mvt')
}

function isFatalMapLibreError(detail) {
  if (vectorMapDestroying || vectorMapFallbackTriggered.value || isAbortLikeMaplibreError(detail)) {
    return false
  }

  if (vectorMapLoaded.value) {
    return false
  }

  const status = Number(detail.status || detail.statusCode || 0)
  if ([401, 403, 404].includes(status) && !isResourceMaplibreError(detail)) {
    return true
  }

  if (isResourceMaplibreError(detail)) {
    return false
  }

  return vectorMapInitializing.value
}

function handleMaplibreError(event) {
  const detail = maplibreErrorDetail(event)
  const fatal = isFatalMapLibreError(detail)
  const payload = {
    ...detail,
    fatal,
    snapshot: maplibreContainerSnapshot(),
  }

  if (!fatal) {
    maplibreDebugWarn('non-fatal error event detail', payload)
    return { fatal: false, detail }
  }

  maplibreDebugError('fatal error event detail', payload)
  return { fatal: true, detail }
}

function createMaplibreDiagnosticStyle() {
  return {
    version: 8,
    sources: {
      diagnosticShortbread: {
        type: 'vector',
        tiles: vectorBasemapResources.shortbread.tiles,
        minzoom: 0,
        maxzoom: 14,
      },
    },
    layers: [
      {
        id: 'diagnostic-background',
        type: 'background',
        paint: {
          'background-color': '#dbeafe',
        },
      },
    ],
  }
}

function runMaplibreMinimalDiagnostic(maplibregl, reason) {
  if (!maplibregl || !document?.body) {
    return
  }

  const container = document.createElement('div')
  container.style.cssText = 'position:fixed;left:-10000px;top:-10000px;width:256px;height:256px;pointer-events:none;'
  document.body.appendChild(container)
  maplibreDebug('minimal style diagnostic start', { reason })

  let diagnosticMap = null
  let settled = false
  const cleanup = () => {
    try {
      diagnosticMap?.remove()
    } catch (error) {
      maplibreDebugError('minimal style diagnostic cleanup failed', error)
    }
    container.remove()
  }

  const timer = window.setTimeout(() => {
    if (settled) {
      return
    }

    settled = true
    maplibreDebugError('minimal style diagnostic timeout')
    cleanup()
  }, 4000)

  try {
    diagnosticMap = new maplibregl.Map({
      container,
      style: createMaplibreDiagnosticStyle(),
      center: [113.3077, 33.735],
      zoom: 3,
      interactive: false,
      attributionControl: false,
    })
    diagnosticMap.on('load', () => {
      if (settled) {
        return
      }

      settled = true
      window.clearTimeout(timer)
      const canvas = diagnosticMap.getCanvas?.()
      maplibreDebug('minimal style diagnostic success', {
        canvasWidth: canvas?.width || 0,
        canvasHeight: canvas?.height || 0,
        styleLoaded: diagnosticMap.isStyleLoaded?.(),
      })
      cleanup()
    })
    diagnosticMap.on('error', (event) => {
      maplibreDebugError('minimal style diagnostic error', event?.error || event)
    })
  } catch (error) {
    settled = true
    window.clearTimeout(timer)
    maplibreDebugError('minimal style diagnostic threw', error)
    cleanup()
  }
}

function disableMaplibreInteractions(maplibreMap) {
  if (!maplibreMap) {
    return
  }

  const handlers = [
    'dragPan',
    'scrollZoom',
    'boxZoom',
    'doubleClickZoom',
    'keyboard',
    'touchZoomRotate',
    'dragRotate',
    'touchPitch',
  ]

  for (const handler of handlers) {
    try {
      maplibreMap[handler]?.disable?.()
    } catch (error) {
      maplibreDebugWarn('disable interaction failed', {
        handler,
        error,
      })
    }
  }
}

async function activateMaplibreBasemap(key, options = {}, requestId = beginBasemapRequest(key, options)) {
  if (!mapInstance || !maplibreTarget.value) {
    fallbackToStandardBasemap('MapLibre container or OpenLayers map is unavailable.', null, requestId, key)
    return
  }

  const serial = ++maplibreLoadSerial
  const item = basemapOptions.find((option) => option.key === key)
  const styleUrl = maplibreStyleUrl(key)
  const containerRect = maplibreTarget.value.getBoundingClientRect()
  const view = currentMaplibreView()
  let sawStyleData = false
  let sawLoad = false
  let sawSourceData = false
  let sawTileData = false
  let sawLoadedTile = false
  let tileProbeOk = false
  let sourceDataLogCount = 0
  let rawStyleJson = null
  let mapStyle = styleUrl
  let usingTerritoryMinimalStyle = false

  vectorMapDestroying = false
  vectorMapInitializing.value = true
  vectorMapLoaded.value = false
  vectorMapFailed.value = false
  vectorMapFallbackTriggered.value = false
  vectorBasemapReady.value = false
  currentVectorBasemapKey.value = key
  maplibreSyncDebugCount = 0
  maplibreErrorMessage.value = ''
  maplibreDebug('init start', {
    requestId,
    key,
    name: item?.name,
    styleUrl,
    center: view.center,
    zoom: view.zoom,
    containerExists: Boolean(maplibreTarget.value),
    containerWidth: Math.round(containerRect.width || 0),
    containerHeight: Math.round(containerRect.height || 0),
  })

  if (!containerRect.width || !containerRect.height) {
    fallbackToStandardBasemap('MapLibre container size is 0.', null, requestId, key)
    return
  }

  try {
    const maplibregl = await loadMaplibre()

    if (serial !== maplibreLoadSerial || isStaleBasemapRequest(requestId, key, 'maplibre script loaded')) {
      return
    }

    rawStyleJson = await fetchMaplibreStyleForDiagnostics(styleUrl, key)
    try {
      mapStyle = prepareMaplibreStyleForBasemap(key, rawStyleJson, styleUrl)
    } catch (error) {
      if (!isArcgisVectorBasemapKey(key)) {
        throw error
      }

      territoryDebugWarn('territory style normalization failed, using minimal territory style', { error })
      usingTerritoryMinimalStyle = true
      mapStyle = prepareMaplibreStyleForBasemap(key, rawStyleJson, styleUrl, { minimalTerritory: true })
    }
    tileProbeOk = await probeMaplibreTile(mapStyle)

    if (serial !== maplibreLoadSerial || isStaleBasemapRequest(requestId, key, 'style prepared')) {
      return
    }

    clearMaplibreEventHandlers('new basemap request')

    const switchToMinimalTerritoryStyle = (reason, detail = {}) => {
      if (!isArcgisVectorBasemapKey(key)
        || usingTerritoryMinimalStyle
        || !maplibreInstance
        || serial !== maplibreLoadSerial
        || isStaleBasemapRequest(requestId, key, reason)) {
        return false
      }

      try {
        usingTerritoryMinimalStyle = true
        sawStyleData = false
        sawLoad = false
        sawSourceData = false
        sawTileData = false
        sawLoadedTile = false
        tileProbeOk = false
        sourceDataLogCount = 0
        mapStyle = prepareMaplibreStyleForBasemap(key, rawStyleJson, styleUrl, { minimalTerritory: true })
        territoryDebugWarn('normalized territory style failed, trying minimal territory style', {
          reason,
          detail,
          summary: maplibreStyleSummary(mapStyle),
        })
        probeMaplibreTile(mapStyle).then((ok) => {
          if (!isStaleBasemapRequest(requestId, key, 'minimal tile probe')) {
            tileProbeOk = tileProbeOk || ok
          }
        })
        maplibreInstance.setStyle(mapStyle)
        startMaplibreLoadTimeout('MapLibre minimal territory style load timeout after 8 seconds.')
        scheduleMaplibreSync('territory-minimal-style')
        return true
      } catch (error) {
        territoryDebugError('minimal territory style switch failed', {
          reason,
          detail,
          error,
        })
        return false
      }
    }

    const startMaplibreLoadTimeout = (reason) => {
      clearMaplibreLoadTimeout('start new vector load timeout', requestId)

      maplibreLoadTimeout = window.setTimeout(() => {
        if (serial !== maplibreLoadSerial || isStaleBasemapRequest(requestId, key, 'load timeout')) {
          return
        }

        const timeoutPayload = {
          sawStyleData,
          sawLoad,
          sawSourceData,
          sawTileData,
          sawLoadedTile,
          tileProbeOk,
          usingTerritoryMinimalStyle,
          snapshot: maplibreContainerSnapshot(),
        }

        const evidence = vectorBasemapEvidence({ ...timeoutPayload, targetBasemap: key })
        if (evidence.ready) {
          markVectorBasemapReady(requestId, key, `timeout ignored because basemap is already visible: ${reason}`)
          maplibreSwitchDebug('timeout ignored because basemap is already visible', {
            reason,
            evidence,
            ...maplibreSwitchSnapshot(requestId, key),
          })
          return
        }

        if (switchToMinimalTerritoryStyle(reason, timeoutPayload)) {
          return
        }

        if (shouldFallbackVectorBasemap(requestId, key, reason, timeoutPayload, timeoutPayload)) {
          fallbackToStandardBasemap(reason, timeoutPayload, requestId, key)
        }
      }, MAPLIBRE_LOAD_TIMEOUT_MS)
      maplibreLoadTimeoutRequestId = requestId
    }

    const maplibreStyleKind = () => (typeof mapStyle === 'string'
      ? 'url'
      : usingTerritoryMinimalStyle
        ? 'minimal-territory-object'
        : 'object')

    const currentReadySignals = () => ({
      sawStyleData,
      sawLoad,
      sawSourceData,
      sawTileData,
      sawLoadedTile,
      tileProbeOk,
      targetBasemap: key,
    })

    const maybeMarkReadyFromSignals = (reason) => {
      if (vectorBasemapReady.value && activeBasemap.value === key && pendingBasemap.value !== key) {
        return false
      }

      const evidence = vectorBasemapEvidence(currentReadySignals())
      if (!evidence.ready) {
        return false
      }

      return markVectorBasemapReady(requestId, key, reason, options)
    }

    let styleLoadCompleted = false

    const createAndBindMaplibreMap = (styleInput) => {
      const completeStyleLoad = (eventName) => {
        if (isStaleBasemapRequest(requestId, key, eventName)) {
          return
        }

        if (styleLoadCompleted) {
          return
        }

        styleLoadCompleted = true
        sawLoad = true

        const snapshot = maplibreContainerSnapshot()
        maplibreDebug(`${eventName} event`, {
          ...snapshot,
          requestId,
          key,
        })

        if (!snapshot.canvasWidth || !snapshot.canvasHeight) {
          if (shouldFallbackVectorBasemap(requestId, key, 'MapLibre canvas size is 0 after load.', snapshot, {
            sawStyleData,
            sawLoad,
            sawSourceData,
            sawTileData,
            sawLoadedTile,
            tileProbeOk,
          })) {
            fallbackToStandardBasemap('MapLibre canvas size is 0 after load.', snapshot, requestId, key)
          }
          return
        }

        if (usingTerritoryMinimalStyle) {
          territoryDebug('fallback minimal territory style success')
        }

        const ready = markVectorBasemapReady(requestId, key, eventName, options)
        maplibreSwitchDebug('style load success', {
          eventName,
          ready,
          ...maplibreSwitchSnapshot(requestId, key),
        })
      }

      const bindRequestHandlers = (instance) => {
        bindMaplibreEvent(instance, 'styledata', () => {
          if (isStaleBasemapRequest(requestId, key, 'styledata')) {
            return
          }
          sawStyleData = true
          logMaplibreSnapshot('styledata event')
          maybeMarkReadyFromSignals('styledata')
        })
        bindMaplibreEvent(instance, 'sourcedata', (event) => {
          if (isStaleBasemapRequest(requestId, key, 'sourcedata')) {
            return
          }
          sawSourceData = true
          if (event?.sourceDataType === 'content' || event?.isSourceLoaded) {
            sawTileData = true
          }
          if (event?.isSourceLoaded || event?.tile || event?.tile?.state === 'loaded') {
            sawLoadedTile = true
          }

          if (sourceDataLogCount < 16) {
            sourceDataLogCount += 1
            maplibreDebug('sourcedata event', {
              sourceId: event?.sourceId,
              sourceDataType: event?.sourceDataType,
              isSourceLoaded: event?.isSourceLoaded,
              hasTile: Boolean(event?.tile),
              tileState: event?.tile?.state,
              coord: event?.coord,
            })
          }
          maybeMarkReadyFromSignals('sourcedata')
        })
        bindMaplibreEvent(instance, 'load', () => completeStyleLoad('load'))
        bindMaplibreEvent(instance, 'style.load', () => completeStyleLoad('style.load'))
        bindMaplibreEvent(instance, 'error', (event) => {
          if (isStaleBasemapRequest(requestId, key, 'error')) {
            return
          }
          const result = handleMaplibreError(event)
          if (result?.fatal) {
            const signals = currentReadySignals()
            if (!shouldFallbackVectorBasemap(requestId, key, 'MapLibre fatal error event', result.detail, signals)) {
              return
            }
            if (switchToMinimalTerritoryStyle('MapLibre territory fatal error event', result.detail)) {
              return
            }
            fallbackToStandardBasemap('MapLibre fatal error event', result.detail?.error || result.detail, requestId, key)
            runMaplibreMinimalDiagnostic(maplibregl, 'MapLibre fatal error event')
          }
        })
      }

      maplibreDebug('map constructor start', {
        key,
        requestId,
        styleUrl,
        styleKind: maplibreStyleKind(),
        styleSummary: typeof styleInput === 'string' ? null : maplibreStyleSummary(styleInput),
      })

      if (maplibreInstance) {
        bindRequestHandlers(maplibreInstance)
        disableMaplibreInteractions(maplibreInstance)
        maplibreSwitchDebug('reuse maplibre instance with setStyle', {
          ...maplibreSwitchSnapshot(requestId, key),
          styleKind: maplibreStyleKind(),
        })
        maplibreInstance.setStyle(styleInput)
        return
      }

      const instance = new maplibregl.Map({
        container: maplibreTarget.value,
        style: styleInput,
        center: view.center,
        zoom: view.zoom,
        minZoom: 0,
        maxZoom: 20,
        interactive: false,
        attributionControl: true,
        bearing: 0,
        pitch: 0,
        renderWorldCopies: false,
        preserveDrawingBuffer: true,
      })
      maplibreInstance = instance
      disableMaplibreInteractions(instance)
      bindRequestHandlers(instance)
    }

    startMaplibreLoadTimeout('MapLibre load timeout after 8 seconds.')

    try {
      createAndBindMaplibreMap(mapStyle)
    } catch (error) {
      if (isArcgisVectorBasemapKey(key) && rawStyleJson && !usingTerritoryMinimalStyle) {
        territoryDebugWarn('normalized territory constructor failed, trying minimal territory style', { error })
        usingTerritoryMinimalStyle = true
        sawStyleData = false
        sawLoad = false
        sawSourceData = false
        sawTileData = false
        sawLoadedTile = false
        tileProbeOk = false
        sourceDataLogCount = 0
        mapStyle = prepareMaplibreStyleForBasemap(key, rawStyleJson, styleUrl, { minimalTerritory: true })
        probeMaplibreTile(mapStyle).then((ok) => {
          if (!isStaleBasemapRequest(requestId, key, 'constructor minimal tile probe')) {
            tileProbeOk = tileProbeOk || ok
          }
        })
        startMaplibreLoadTimeout('MapLibre minimal territory style load timeout after 8 seconds.')
        createAndBindMaplibreMap(mapStyle)
      } else {
        throw error
      }
    }

    bindMaplibreSyncEvents()
    scheduleMaplibreSync('basemap-created')
  } catch (error) {
    const maplibregl = window.maplibregl
    if (maplibregl) {
      runMaplibreMinimalDiagnostic(maplibregl, 'external style activation failed')
    }
    maplibreDebugError('init failed', {
      key,
      styleUrl,
      styleKind: typeof mapStyle === 'string' ? 'url' : usingTerritoryMinimalStyle ? 'minimal-territory-object' : 'object',
      error,
      snapshot: maplibreContainerSnapshot(),
    })

    if (serial === maplibreLoadSerial && !isStaleBasemapRequest(requestId, key, 'init failed')) {
      fallbackToStandardBasemap('MapLibre init failed.', error, requestId, key)
    }
  }
}

function setBasemap(key, options = {}) {
  const item = basemapOptions.find((option) => option.key === key) || basemapOptions[0]
  if (pendingBasemap.value === item.key) {
    maplibreSwitchDebug('skip same basemap click', {
      reason: 'request already pending',
      ...maplibreSwitchSnapshot(currentBasemapRequestId, item.key),
    })
    return
  }

  if (!pendingBasemap.value && activeBasemap.value === item.key) {
    maplibreSwitchDebug('skip same basemap click', {
      reason: 'already active',
      ...maplibreSwitchSnapshot(currentBasemapRequestId, item.key),
    })
    return
  }

  const requestId = beginBasemapRequest(item.key, options)
  maplibreDebug('select basemap', {
    requestId,
    requestedKey: key,
    selectedKey: item.key,
    isVector: isVectorBasemapKey(item.key),
    persist: options.persist !== false,
  })
  if (isVectorBasemapKey(item.key)) {
    activateMaplibreBasemap(item.key, options, requestId)
  } else {
    activeBasemap.value = item.key
    lastSuccessfulBasemap.value = item.key
    activeBasemapRequestId = requestId
    pendingBasemap.value = null
    maplibreErrorMessage.value = ''
    vectorMapInitializing.value = false
    vectorMapLoaded.value = false
    vectorMapFailed.value = false
    vectorMapFallbackTriggered.value = false
    vectorBasemapReady.value = false
    destroyMaplibreBasemap()
    if (mapBaseLayer) {
      mapBaseLayer.setVisible(true)
    }

    if (options.persist !== false) {
      saveBasemapKey(item.key)
    }
  }
}

function initMap() {
  if (!mapTarget.value) {
    return
  }

  if (mapInstance) {
    mapInstance.setTarget(mapTarget.value)
    ensureMapMarkerLayer()
    ensureManualGpsLayer()
    updateMapMarkers(false)
    setBasemap(activeBasemap.value, { persist: false })
    refreshMapSize()
    return
  }

  mapBaseLayer = new TileLayer({
    source: new OSM({
      crossOrigin: 'anonymous',
    }),
  })

  mapInstance = new Map({
    target: mapTarget.value,
    layers: [
      mapBaseLayer,
    ],
    view: new View({
      center: fromLonLat([113.3077, 33.735]),
      zoom: 10,
    }),
  })

  mapInstance.addControl(new ScaleLine({
    units: 'metric',
    minWidth: 92,
  }))

  ensureMapMarkerLayer()
  ensureManualGpsLayer()
  setupMapClickHandler()
  updateMapMarkers(false)
  setBasemap(initialBasemapKey, { persist: false })
  refreshMapSize()
}

function detachMap() {
  if (!mapInstance) {
    return
  }

  mapInstance.setTarget(undefined)
  destroyMaplibreBasemap()
}

async function restoreHomeMap() {
  await nextTick()
  initMap()
  refreshMapSize()

  setTimeout(() => {
    refreshMapSize()
  }, 300)
}

function formatDate(value) {
  if (!value) {
    return '-'
  }

  const text = String(value)
  return text.replace('T', ' ').replace(/\.\d+$/, '')
}

function safeJson(value) {
  if (!value) {
    return '{}'
  }

  try {
    return JSON.stringify(value, null, 2)
  } catch {
    return String(value)
  }
}

function mediaUrl(value) {
  if (!value || value === '-') {
    return ''
  }

  const text = String(value)

  if (text.startsWith('http://') || text.startsWith('https://')) {
    return text
  }

  if (text.startsWith('/media/')) {
    return `${MEDIA_BASE}${text}`
  }

  if (text.startsWith('media/')) {
    return `${MEDIA_BASE}/${text}`
  }

  return `${MEDIA_BASE}/media/${text}`
}

function openMedia(value) {
  const url = mediaUrl(value)

  if (!url) {
    alert('暂无可打开的图片地址')
    return
  }

  window.open(url, '_blank')
}

function itemHasGps(item) {
  return item?.has_gps === true || item?.has_gps === 'true' || item?.gps === true || isValidMapAsset(item)
}

function assetProcessed(item) {
  return Boolean(item?.thumb_url || item?.preview_url || item?.thumb_path || item?.preview_path)
}

function assetFilename(item) {
  return item?.filename || item?.original_filename || item?.name || `asset-${item?.id || ''}`
}

function assetThumbUrl(item) {
  return mediaUrl(item?.thumb_url || item?.thumb_path)
}

function assetPreviewUrl(item) {
  return mediaUrl(item?.preview_url || item?.preview_path || item?.original_url || item?.storage_path)
}

function assetOriginalUrl(item) {
  return mediaUrl(item?.original_url || item?.storage_path)
}

function assetStatusText(item) {
  if (assetProcessed(item)) {
    return '已处理'
  }

  return '未处理'
}

function assetStatusClass(item) {
  if (assetProcessed(item)) {
    return 'badge-success'
  }

  return 'badge-muted'
}

function gpsText(item) {
  return itemHasGps(item) ? '是' : '否'
}

function gpsSourceText(item) {
  if (!itemHasGps(item)) {
    return '-'
  }

  const rawSource = String(
    item?.gps_source ||
    item?.gpsSource ||
    item?.gps_origin ||
    item?.gpsOrigin ||
    item?.source ||
    '',
  ).trim()

  const source = rawSource.toLowerCase()

  if (source.includes('manual') || source.includes('hand') || source.includes('补点')) {
    return '手动补点'
  }

  if (source.includes('edit') || source.includes('modify') || source.includes('update') || source.includes('修正') || source.includes('修改')) {
    return '手动修改'
  }

  if (source.includes('exif') || source.includes('photo') || source.includes('camera') || source.includes('相机')) {
    return 'EXIF'
  }

  if (rawSource) {
    return rawSource
  }

  return '未知/历史数据'
}

function gpsStatusText(item) {
  if (!itemHasGps(item)) {
    return '无 GPS'
  }

  const sourceText = gpsSourceText(item)
  const rawStatus = String(
    item?.gps_status ||
    item?.gpsStatus ||
    item?.gps_state ||
    item?.gpsState ||
    '',
  ).trim()
  const status = rawStatus.toLowerCase()

  if (sourceText === '手动修改' || status.includes('edit') || status.includes('modify') || status.includes('update') || status.includes('修改')) {
    return '已修改'
  }

  if (sourceText === '手动补点' || status.includes('manual') || status.includes('补点')) {
    return '手动补点'
  }

  if (status.includes('valid') || status.includes('ok') || status.includes('有效')) {
    return '有效'
  }

  return rawStatus || '有效'
}

function setAssetFilter(value) {
  assetFilter.value = value
}

function toggleAssetDetail(assetId) {
  const next = new Set(expandedAssetIds.value)

  if (next.has(assetId)) {
    next.delete(assetId)
  } else {
    next.add(assetId)
  }

  expandedAssetIds.value = next
}

function isAssetExpanded(assetId) {
  return expandedAssetIds.value.has(assetId)
}

async function showPreview(asset, options = {}) {
  if (!asset) {
    return
  }

  previewAsset.value = asset

  if (options.select !== false) {
    selectAsset(asset)
  }

  if (options.scroll === true) {
    await scrollAssetIntoView(asset)
  }
}

function closePreview() {
  previewAsset.value = null
}

async function showAdjacentPreviewAsset(direction) {
  if (!previewAsset.value) {
    return
  }

  const currentIndex = previewAssetIndex.value
  const nextIndex = currentIndex + direction

  if (currentIndex < 0 || nextIndex < 0 || nextIndex >= filteredAssets.value.length) {
    return
  }

  await showPreview(filteredAssets.value[nextIndex], {
    select: true,
    scroll: true,
  })
}

function handlePreviewWheel(event) {
  if (!previewAsset.value) {
    return
  }

  if (event.cancelable) {
    event.preventDefault()
  }

  const now = Date.now()
  if (now - previewWheelLastAt < 300 || Math.abs(event.deltaY) < 8) {
    return
  }

  previewWheelLastAt = now

  if (event.deltaY > 0) {
    void showAdjacentPreviewAsset(1)
  } else {
    void showAdjacentPreviewAsset(-1)
  }
}

function updateAssetEverywhere(updatedAsset) {
  if (!updatedAsset?.id) {
    return
  }

  const sameAsset = (asset) => String(asset?.id) === String(updatedAsset.id)
  const mergeAsset = (asset) => sameAsset(asset) ? { ...asset, ...updatedAsset } : asset

  assets.value = assets.value.map(mergeAsset)
  mapAssets.value = mapAssets.value.map(mergeAsset)
  mapPointGroupAssets.value = mapPointGroupAssets.value.map(mergeAsset)

  if (previewAsset.value && sameAsset(previewAsset.value)) {
    previewAsset.value = { ...previewAsset.value, ...updatedAsset }
  }

  if (remarkAsset.value && sameAsset(remarkAsset.value)) {
    remarkAsset.value = { ...remarkAsset.value, ...updatedAsset }
  }
}

function openAssetRemarkDialog(asset) {
  remarkAsset.value = asset
  remarkDraft.value = asset?.remark || ''
  remarkMessage.value = ''
  remarkDialogOpen.value = true
  void nextTick(() => {
    prepareRemarkDialogPosition()
  })
}

function closeAssetRemarkDialog(force = false) {
  if (remarkSaving.value && !force) {
    return
  }

  saveRemarkDialogPosition()
  stopRemarkDialogDrag()
  remarkDialogOpen.value = false
  remarkAsset.value = null
  remarkDraft.value = ''
  remarkMessage.value = ''
}

async function saveAssetRemark() {
  if (!remarkAsset.value?.id) {
    return
  }

  remarkSaving.value = true
  remarkMessage.value = ''

  try {
    const response = await fetch(`${API_BASE}/assets/${remarkAsset.value.id}`, {
      method: 'PATCH',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        remark: remarkDraft.value,
      }),
    })

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}))
      throw new Error(errorData.detail || `保存备注失败：HTTP ${response.status}`)
    }

    const updatedAsset = await response.json()
    updateAssetEverywhere(updatedAsset)
    addAssetOperationRecord({
      type: '编辑备注',
      filename: assetFilename(updatedAsset),
      projectName: assetProjectName(updatedAsset),
      description: `${assetFilename(updatedAsset)} 已更新备注。`,
    })
    closeAssetRemarkDialog(true)
  } catch (error) {
    remarkMessage.value = error.message || '保存备注失败。'
  } finally {
    remarkSaving.value = false
  }
}

function removeAssetIdFromExpanded(assetId) {
  const next = new Set(expandedAssetIds.value)
  next.delete(assetId)
  next.delete(String(assetId))
  expandedAssetIds.value = next
}

function removeDeletedAssetLocally(assetId) {
  const targetId = String(assetId)
  const withoutTarget = (list) => (Array.isArray(list) ? list.filter((item) => String(item?.id) !== targetId) : [])

  assets.value = withoutTarget(assets.value)
  mapAssets.value = withoutTarget(mapAssets.value)
  mapPointGroupAssets.value = withoutTarget(mapPointGroupAssets.value)

  removeAssetIdFromExpanded(assetId)

  if (String(selectedAssetId.value) === targetId) {
    selectAsset(null)
  }

  if (previewAsset.value && String(previewAsset.value.id) === targetId) {
    closePreview()
  }

  if (remarkAsset.value && String(remarkAsset.value.id) === targetId) {
    closeAssetRemarkDialog(true)
  }

  if (manualGpsAsset.value && String(manualGpsAsset.value.id) === targetId) {
    cancelManualGps('照片已删除到回收站，补点模式已退出。')
  }

  updateMapMarkers(false)
}

function openAssetDeleteDialog(asset) {
  assetDeleteTarget.value = asset
  assetDeleteMessage.value = ''
  assetDeleteDialogOpen.value = true
}

function closeAssetDeleteDialog(force = false) {
  if (assetDeleteRunning.value && !force) {
    return
  }

  assetDeleteDialogOpen.value = false
  assetDeleteTarget.value = null
  assetDeleteMessage.value = ''
}

async function softDeleteAsset() {
  if (!assetDeleteTarget.value?.id) {
    return
  }

  const assetId = assetDeleteTarget.value.id
  const targetAsset = assetDeleteTarget.value
  assetDeleteRunning.value = true
  assetDeleteMessage.value = ''

  try {
    const response = await fetch(`${API_BASE}/assets/${assetId}`, {
      method: 'DELETE',
    })

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}))
      throw new Error(errorData.detail || `删除照片失败：HTTP ${response.status}`)
    }

    removeDeletedAssetLocally(assetId)
    addAssetOperationRecord({
      type: '删除照片',
      filename: assetFilename(targetAsset),
      projectName: assetProjectName(targetAsset),
      description: `${assetFilename(targetAsset)} 已移入照片回收站。`,
    })
    closeAssetDeleteDialog(true)
    uploadMessage.value = '照片已移入回收站，真实照片文件未被物理删除。'

    await loadProjects()
    await loadAssetTrash()
    await loadMapAssets(null, { fit: false })
  } catch (error) {
    assetDeleteMessage.value = error.message || '删除照片失败。'
  } finally {
    assetDeleteRunning.value = false
  }
}

function normalizeAssetProjectDisplay(item) {
  const projectId = Number(item?.project_id)
  const project = projects.value.find((candidate) => Number(candidate.id) === projectId)

  return {
    ...item,
    display_project_id: projectId || item?.project_id,
    display_project_name: item?.project_name || project?.name || '',
  }
}

function removeAssetFromTrashLocally(assetId) {
  const targetId = String(assetId)
  assetTrash.value = assetTrash.value.filter((item) => String(item?.id) !== targetId)
}

async function loadAssetTrash() {
  assetTrashLoading.value = true
  assetTrashMessage.value = ''

  try {
    const response = await fetch(`${API_BASE}/assets/trash`)

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}))
      throw new Error(errorData.detail || `读取照片回收站失败：HTTP ${response.status}`)
    }

    const data = await response.json()
    assetTrash.value = Array.isArray(data)
      ? data.map((item) => normalizeAssetProjectDisplay(item))
      : []
  } catch (error) {
    assetTrashMessage.value = error.message || '读取照片回收站失败。'
  } finally {
    assetTrashLoading.value = false
  }
}

async function openAssetTrashDialog() {
  assetTrashOpen.value = true
  await loadAssetTrash()
}

function closeAssetTrashDialog() {
  if (assetTrashActionRunning.value) {
    return
  }

  assetTrashOpen.value = false
  assetTrashMessage.value = ''
}

async function restoreAssetFromTrash(asset) {
  if (!asset?.id) {
    return
  }

  assetTrashActionRunning.value = true
  assetTrashMessage.value = ''

  try {
    const response = await fetch(`${API_BASE}/assets/${asset.id}/restore`, {
      method: 'POST',
    })

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}))
      throw new Error(errorData.detail || `恢复照片失败：HTTP ${response.status}`)
    }

    const restoredAsset = normalizeAssetProjectDisplay(await response.json())
    removeAssetFromTrashLocally(asset.id)
    addAssetOperationRecord({
      type: '恢复照片',
      filename: assetFilename(restoredAsset),
      projectName: assetProjectName(restoredAsset),
      description: `${assetFilename(restoredAsset)} 已从照片回收站恢复到项目“${assetProjectName(restoredAsset)}”。`,
    })
    assetTrashMessage.value = '照片已恢复。'

    await loadProjects()

    const restoredProjectId = Number(restoredAsset.project_id || asset.project_id)
    if (Number(selectedPhotoProjectId.value) === restoredProjectId) {
      await loadAssets(restoredProjectId)
    }

    if (selectedProjectIds.value.has(restoredProjectId)) {
      await loadMapAssets(null, { fit: false })
    }
  } catch (error) {
    assetTrashMessage.value = error.message || '恢复照片失败。'
  } finally {
    assetTrashActionRunning.value = false
  }
}

function openAssetPurgeDialog(asset) {
  assetPurgeTarget.value = asset
  assetPurgeMessage.value = ''
  assetPurgeDialogOpen.value = true
}

function closeAssetPurgeDialog(force = false) {
  if (assetPurgeRunning.value && !force) {
    return
  }

  assetPurgeDialogOpen.value = false
  assetPurgeTarget.value = null
  assetPurgeMessage.value = ''
}

async function purgeAssetFromTrash() {
  if (!assetPurgeTarget.value?.id) {
    return
  }

  const assetId = assetPurgeTarget.value.id
  const targetAsset = assetPurgeTarget.value
  assetPurgeRunning.value = true
  assetPurgeMessage.value = ''

  try {
    const response = await fetch(`${API_BASE}/assets/${assetId}/purge`, {
      method: 'DELETE',
    })

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}))
      throw new Error(errorData.detail || `彻底删除照片记录失败：HTTP ${response.status}`)
    }

    removeAssetFromTrashLocally(assetId)
    addAssetOperationRecord({
      type: '彻底删除照片记录',
      filename: assetFilename(targetAsset),
      projectName: assetTrashProjectName(targetAsset),
      description: `${assetFilename(targetAsset)} 数据库记录已彻底删除，真实照片文件未物理删除。`,
    })
    closeAssetPurgeDialog(true)
    assetTrashMessage.value = '照片数据库记录已彻底删除，真实照片文件未被物理删除。'
  } catch (error) {
    assetPurgeMessage.value = error.message || '彻底删除照片记录失败。'
  } finally {
    assetPurgeRunning.value = false
  }
}

function removeMovedAssetLocally(assetId) {
  const targetId = String(assetId)
  const withoutTarget = (list) => (Array.isArray(list) ? list.filter((item) => String(item?.id) !== targetId) : [])

  assets.value = withoutTarget(assets.value)
  mapAssets.value = withoutTarget(mapAssets.value)
  mapPointGroupAssets.value = withoutTarget(mapPointGroupAssets.value)

  removeAssetIdFromExpanded(assetId)

  if (String(selectedAssetId.value) === targetId) {
    selectAsset(null)
  }

  if (previewAsset.value && String(previewAsset.value.id) === targetId) {
    closePreview()
  }

  if (remarkAsset.value && String(remarkAsset.value.id) === targetId) {
    closeAssetRemarkDialog(true)
  }

  if (manualGpsAsset.value && String(manualGpsAsset.value.id) === targetId) {
    cancelManualGps('照片已移动到其他项目，补点模式已退出。')
  }

  updateMapMarkers(false)
}

function updateProjectPhotoCountsAfterMove(oldProjectId, newProjectId) {
  const oldId = Number(oldProjectId)
  const newId = Number(newProjectId)

  if (!oldId || !newId || oldId === newId) {
    return
  }

  projects.value = projects.value.map((project) => {
    const projectId = Number(project?.id)

    if (projectId === oldId) {
      return {
        ...project,
        photo_count: Math.max(0, Number(project.photo_count || 0) - 1),
      }
    }

    if (projectId === newId) {
      return {
        ...project,
        photo_count: Number(project.photo_count || 0) + 1,
      }
    }

    return project
  })
}

function applyMovedAssetLocally(movedAsset, oldProjectId, newProjectId) {
  if (!movedAsset?.id) {
    return
  }

  const assetId = movedAsset.id
  const targetId = String(assetId)
  const oldId = Number(oldProjectId)
  const newId = Number(newProjectId)
  const currentPhotoProjectId = Number(selectedPhotoProjectId.value)
  const selectedMapProjectIds = selectedProjectIds.value
  const withoutMovedAsset = (list) => (Array.isArray(list)
    ? list.filter((item) => String(item?.id) !== targetId)
    : [])

  if (currentPhotoProjectId === newId) {
    assets.value = replaceAssetById(withoutMovedAsset(assets.value), movedAsset)
  } else {
    assets.value = withoutMovedAsset(assets.value)
  }

  if (selectedMapProjectIds.has(newId) && isValidMapAsset(movedAsset)) {
    mapAssets.value = replaceAssetById(withoutMovedAsset(mapAssets.value), movedAsset)
  } else {
    mapAssets.value = withoutMovedAsset(mapAssets.value)
  }

  closeMapPointGroup()
  updateProjectPhotoCountsAfterMove(oldId, newId)
  removeAssetIdFromExpanded(assetId)

  if (String(selectedAssetId.value) === targetId) {
    selectAsset(null)
  }

  if (previewAsset.value && String(previewAsset.value.id) === targetId) {
    closePreview()
  }

  if (remarkAsset.value && String(remarkAsset.value.id) === targetId) {
    closeAssetRemarkDialog(true)
  }

  if (manualGpsAsset.value && String(manualGpsAsset.value.id) === targetId) {
    cancelManualGps('照片已移动到其他项目，补点模式已退出。')
  }

  updateMapMarkers(false)
}

function openAssetMoveDialog(asset) {
  assetMoveTarget.value = asset
  assetMoveTargetProjectId.value = null
  assetMoveMessage.value = ''
  assetMoveDialogOpen.value = true
}

function closeAssetMoveDialog(force = false) {
  if (assetMoveRunning.value && !force) {
    return
  }

  assetMoveDialogOpen.value = false
  assetMoveTarget.value = null
  assetMoveTargetProjectId.value = null
  assetMoveMessage.value = ''
}

async function moveAssetToProject() {
  if (!assetMoveTarget.value?.id) {
    return
  }

  const assetId = assetMoveTarget.value.id
  const sourceProjectId = Number(assetMoveTarget.value.project_id)
  const targetProjectId = Number(assetMoveTargetProjectId.value)

  if (!targetProjectId) {
    assetMoveMessage.value = '请先选择目标项目。'
    return
  }

  if (targetProjectId === sourceProjectId) {
    assetMoveMessage.value = '目标项目与当前项目相同，无需移动。'
    return
  }

  assetMoveRunning.value = true
  assetMoveMessage.value = ''

  try {
    const response = await fetch(`${API_BASE}/assets/${assetId}/move-project`, {
      method: 'PATCH',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        target_project_id: targetProjectId,
      }),
    })

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}))
      throw new Error(errorData.detail || `移动照片失败：HTTP ${response.status}`)
    }

    const moveResult = await response.json()
    const movedAsset = normalizeAssetProjectDisplay(moveResult.asset || moveResult)
    const oldProjectId = Number(moveResult.old_project_id || sourceProjectId)
    const newProjectId = Number(moveResult.new_project_id || movedAsset.project_id || targetProjectId)
    const oldProjectName = moveResult.old_project_name || projectNameById(oldProjectId, assetProjectName(assetMoveTarget.value))
    const newProjectName = moveResult.new_project_name || projectNameById(newProjectId, assetProjectName(movedAsset))

    applyMovedAssetLocally(movedAsset, oldProjectId, newProjectId)
    addAssetOperationRecord({
      type: '移动照片',
      filename: assetFilename(movedAsset),
      projectName: newProjectName,
      description: `${assetFilename(movedAsset)} 从“${oldProjectName}”移动到“${newProjectName}”。`,
    })
    closeAssetMoveDialog(true)
    uploadMessage.value = `照片已移动到项目“${assetProjectName(movedAsset)}”，真实照片文件未移动。`
  } catch (error) {
    assetMoveMessage.value = error.message || '移动照片失败。'
  } finally {
    assetMoveRunning.value = false
  }
}

function showMapPointGroup(assetList) {
  mapPointGroupAssets.value = Array.isArray(assetList) ? assetList : []
}

function closeMapPointGroup() {
  mapPointGroupAssets.value = []
}

function openMapPointGroupAsset(asset) {
  selectAsset(asset)
  showPreview(asset)
}

async function focusAssetInSidebarFromMap(asset, options = {}) {
  if (!asset) {
    return
  }
  closePreview()

  // 地图点位点击只负责“定位和选择”，不直接弹出大图预览。
  // 大图预览仍然保留在左侧照片卡片的“查看预览”按钮里。
  closePreview()
  if (mapUiPanel.value === 'message') {
    closeMapPanel()
  }
  activeSidebarTab.value = 'photos'
  const projectId = assetProjectId(asset)

  if (projectId) {
    syncHighlightProjectFromPhotoSelection(projectId)
  }

  if (projectId && Number(selectedPhotoProjectId.value) !== Number(projectId)) {
    selectedPhotoProjectId.value = projectId
    await loadAssets(projectId)
  } else if (!assets.value.some((item) => String(item.id) === String(asset.id))) {
    await loadAssets(projectId || selectedPhotoProjectId.value)
  }

  if (!sidebarOpen.value) {
    openSidebar()
  } else {
    refreshMapSizeSoon()
  }

  await nextTick()
  await focusMapOnAsset(asset, {
    scrollList: true,
    keepZoom: options.keepZoom === true,
    forceZoom: options.forceZoom === true,
  })
}

function assetDomId(assetOrId) {
  const id = typeof assetOrId === 'object' ? assetOrId?.id : assetOrId
  return `asset-card-${id}`
}

function isSelectedAsset(asset) {
  return selectedAssetId.value !== null && String(asset?.id) === String(selectedAssetId.value)
}

function refreshMarkerStyles() {
  if (mapMarkerLayer) {
    mapMarkerLayer.changed()
  }
}

watch(markerLabelOptions, () => {
  saveMarkerLabelOptions()
  markerCountStyleCache.clear()
  refreshMarkerLabelAvoidanceLayout()
}, { deep: true })

watch(markerLabelLineOptions, () => {
  saveMarkerLabelLineOptions()
  markerCountStyleCache.clear()
  refreshMarkerLabelAvoidanceLayout()
}, { deep: true })

watch(markerLabelAvoidanceOptions, () => {
  saveMarkerLabelAvoidanceOptions()
  markerCountStyleCache.clear()
  refreshMarkerLabelAvoidanceLayout()
}, { deep: true })

watch(markerLabelManualOptions, () => {
  saveMarkerLabelManualOptions()
}, { deep: true })

watch(markerClusterOptions, () => {
  saveMarkerClusterOptions()
  markerCountStyleCache.clear()
  updateMapMarkers(false)
}, { deep: true })

watch(pointMarkerStyle, (value) => {
  const normalized = pointMarkerStyleOptions.some((option) => option.value === value) ? value : 'pin'
  if (normalized !== value) {
    pointMarkerStyle.value = normalized
    return
  }

  savePointMarkerStyle()
  markerCountStyleCache.clear()
  refreshMarkerLabelAvoidanceLayout()
  if (manualGpsLayer) {
    manualGpsLayer.changed()
  }
})

watch(projects, () => {
  ensureProjectNumberingProject()
}, { immediate: true })

watch(currentProject, () => {
  ensureProjectNumberingProject(true)
})

watch(projectNumberingDraft, () => {
  if (projectNumberingDraft.value.mode !== 'manual' && projectNumberingManualActive.value) {
    stopProjectNumberingManualSession()
  }
  if (projectNumberingDraft.value.mode !== 'road' && projectNumberingRoadEditingActive.value) {
    stopProjectNumberingRoadEditing()
  }
  if (projectNumberingManualActive.value) {
    refreshProjectNumberingMapLabels()
  }
  updateProjectNumberingRoadOverlay()
}, { deep: true })

function selectAsset(asset) {
  selectedAssetId.value = asset?.id ?? null
  refreshMarkerStyles()
}

function clearSelectedAssetIfNotInAssetList(assetList = assets.value) {
  if (!selectedAssetId.value) {
    return
  }

  const stillVisible = (assetList || []).some((asset) => String(asset.id) === String(selectedAssetId.value))
  if (!stillVisible) {
    selectAsset(null)
  }
}

async function selectSidebarAsset(asset) {
  if (!asset) {
    return
  }
  closePreview()

  // 左侧照片卡片点击只负责选择、定位和高亮，不直接弹出大图预览。
  // 大图预览统一保留给“查看预览”按钮。
  closePreview()

  if (isSelectedAsset(asset)) {
    selectAsset(null)
    return
  }

  selectAsset(asset)

  if (isValidMapAsset(asset)) {
    await focusMapOnAsset(asset, { keepZoom: true })
  } else {
    uploadMessage.value = '这张照片没有有效 GPS，已选中照片，但暂时不能定位到地图。'
  }
}

async function scrollAssetIntoView(asset) {
  if (!asset?.id) {
    return
  }

  if (!filteredAssets.value.some((item) => String(item.id) === String(asset.id))) {
    assetFilter.value = 'all'
  }

  await nextTick()

  const element = document.getElementById(assetDomId(asset))
  if (element) {
    element.scrollIntoView({
      behavior: 'smooth',
      block: 'center',
    })
  }
}

async function focusMapOnAsset(asset, options = {}) {
  if (!asset) {
    return
  }

  selectAsset(asset)

  if (!isValidMapAsset(asset)) {
    uploadMessage.value = '这张照片没有有效 GPS，暂时不能定位到地图。'
    return
  }

  const latitude = parseCoordinate(asset.latitude)
  const longitude = parseCoordinate(asset.longitude)
  const coordinate = fromLonLat([longitude, latitude])

  if (mapInstance) {
    const view = mapInstance.getView()
    const mapSize = mapInstance.getSize()
    const inCurrentView = mapSize
      ? containsCoordinate(view.calculateExtent(mapSize), coordinate)
      : false

    if (options.forceZoom) {
      view.animate({
        center: coordinate,
        zoom: SINGLE_ASSET_FOCUS_ZOOM,
        duration: 360,
      })
    } else if (!inCurrentView) {
      view.animate({
        center: coordinate,
        duration: 320,
      })
    }
  }

  if (options.scrollList) {
    await scrollAssetIntoView(asset)
  }
}

async function locateMapPointFromGroup(asset) {
  closeMapPointGroup()
  await focusAssetInSidebarFromMap(asset, { forceZoom: true })
}

function roundGpsCoordinate(value) {
  return Math.round(Number(value) * 1000000) / 1000000
}

function startManualGps(asset) {
  if (!currentProject.value?.id) {
    manualGpsMessage.value = '请先选择当前项目，再给照片补 GPS。'
    return
  }

  manualGpsAsset.value = asset
  manualGpsDraft.value = null
  manualGpsSaving.value = false
  selectedAssetId.value = asset?.id ?? null
  refreshMarkerStyles()
  clearManualGpsDraftMarker()

  activeSidebarTab.value = 'noGps'
  openSidebar()
  closeMapPointGroup()

  manualGpsMessage.value = `正在给 #${asset?.id} ${assetFilename(asset)} 补 GPS：请在地图上点击照片实际位置，或使用“取地图中心”。`
  mapUiMessage.value = '无 GPS 补点模式已开启：请在地图上点击实际位置，橙色临时指针就是待保存坐标。'
  mapUiPanel.value = 'message'
}

function cancelManualGps(message = '已取消补点。') {
  manualGpsAsset.value = null
  manualGpsDraft.value = null
  manualGpsSaving.value = false
  clearManualGpsDraftMarker()
  manualGpsMessage.value = message

  if (mapUiPanel.value === 'message') {
    mapUiMessage.value = message
  }
}

function setManualGpsDraftFromMapCoordinate(coordinate) {
  if (!manualGpsAsset.value || !coordinate) {
    return
  }

  const [longitude, latitude] = toLonLat(coordinate)
  const safeLatitude = roundGpsCoordinate(latitude)
  const safeLongitude = roundGpsCoordinate(longitude)

  if (safeLatitude < -90 || safeLatitude > 90 || safeLongitude < -180 || safeLongitude > 180) {
    manualGpsMessage.value = '所选坐标超出合法经纬度范围，请重新点击地图。'
    return
  }

  manualGpsDraft.value = {
    latitude: safeLatitude,
    longitude: safeLongitude,
  }

  updateManualGpsDraftMarker(fromLonLat([safeLongitude, safeLatitude]))
  manualGpsMessage.value = `已选补点坐标：${safeLatitude.toFixed(6)}, ${safeLongitude.toFixed(6)}。确认无误后点击“保存补点”。`
  mapUiMessage.value = manualGpsMessage.value
}

function useMapCenterForManualGps() {
  if (!manualGpsAsset.value) {
    manualGpsMessage.value = '请先在无 GPS 照片列表里选择一张照片。'
    return
  }

  const center = mapInstance?.getView().getCenter()

  if (!center) {
    manualGpsMessage.value = '地图尚未初始化，不能读取地图中心。'
    return
  }

  setManualGpsDraftFromMapCoordinate(center)
}

function normalizeManualGpsSavedAsset(savedAsset, fallbackAsset, draft) {
  return {
    ...(fallbackAsset || {}),
    ...(savedAsset || {}),
    id: savedAsset?.id || fallbackAsset?.id,
    latitude: savedAsset?.latitude ?? draft?.latitude,
    longitude: savedAsset?.longitude ?? draft?.longitude,
    has_gps: true,
    gps: true,
    gps_source: savedAsset?.gps_source || 'manual',
    gps_status: savedAsset?.gps_status || 'valid',
  }
}

function replaceAssetById(list, targetAsset) {
  if (!targetAsset?.id || !Array.isArray(list)) {
    return list
  }

  const targetId = String(targetAsset.id)
  let replaced = false
  const nextList = list.map((item) => {
    if (String(item?.id) !== targetId) {
      return item
    }

    replaced = true
    return {
      ...item,
      ...targetAsset,
    }
  })

  return replaced ? nextList : [targetAsset, ...nextList]
}

function syncSavedManualGpsAsset(targetAsset) {
  if (!targetAsset?.id) {
    return
  }

  assets.value = replaceAssetById(assets.value, targetAsset)
  mapAssets.value = replaceAssetById(mapAssets.value, targetAsset)
  updateMapMarkers(false)
}

async function saveManualGps() {
  if (!currentProject.value?.id || !manualGpsAsset.value?.id) {
    manualGpsMessage.value = '缺少当前项目或照片信息，不能保存补点。'
    return
  }

  if (!manualGpsDraft.value) {
    manualGpsMessage.value = '请先在地图上点击一个位置，或点击“取地图中心”。'
    return
  }

  manualGpsSaving.value = true

  try {
    const payload = {
      latitude: manualGpsDraft.value.latitude,
      longitude: manualGpsDraft.value.longitude,
      gps_source: 'manual',
      gps_status: 'valid',
    }

    const response = await fetch(`${API_BASE}/projects/${currentProject.value.id}/assets/${manualGpsAsset.value.id}/gps`, {
      method: 'PATCH',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(payload),
    })

    if (!response.ok) {
      const text = await response.text()
      throw new Error(`保存补点失败：HTTP ${response.status} ${text}`)
    }

    const savedAsset = await response.json()
    const normalizedAsset = normalizeManualGpsSavedAsset(savedAsset, manualGpsAsset.value, manualGpsDraft.value)
    const savedAssetId = normalizedAsset.id
    const successMessage = `补点已保存：#${savedAssetId} ${assetFilename(normalizedAsset)}。`

    manualGpsAsset.value = null
    manualGpsDraft.value = null
    clearManualGpsDraftMarker()

    await loadAssets(currentProject.value.id)
    await loadMapAssets(currentProject.value.id, { fit: false })
    syncSavedManualGpsAsset(normalizedAsset)

    const targetAsset = mapAssets.value.find((item) => String(item.id) === String(savedAssetId)) || normalizedAsset
    selectedAssetId.value = savedAssetId
    refreshMarkerStyles()

    if (targetAsset && isValidMapAsset(targetAsset)) {
      await focusMapOnAsset(targetAsset, { keepZoom: false })
    }

    manualGpsMessage.value = `${successMessage} GPS 来源：${gpsSourceText(targetAsset)}。`
    mapUiMessage.value = `${successMessage} 已转为蓝色正式点位，列表和地图点位已刷新。`
    mapUiPanel.value = 'message'
  } catch (error) {
    manualGpsMessage.value = error.message
  } finally {
    manualGpsSaving.value = false
  }
}

async function loadProjects() {
  try {
    const response = await fetch(`${API_BASE}/projects`)

    if (!response.ok) {
      throw new Error(`读取项目失败：HTTP ${response.status}`)
    }

    const data = await response.json()
    projects.value = Array.isArray(data) ? data : []

    const existingIds = new Set(projects.value.map((project) => Number(project.id)))
    const previousSelectedIds = selectedProjectIds.value
    const nextSelectedIds = new Set(
      Array.from(previousSelectedIds)
        .map((id) => Number(id))
        .filter((id) => existingIds.has(id))
    )

    if (!projectSelectionInitialized.value && projects.value.length > 0) {
      for (const project of projects.value) {
        nextSelectedIds.add(Number(project.id))
      }
    }

    projectSelectionInitialized.value = true
    selectedProjectIds.value = nextSelectedIds
    projectMessage.value = `已加载 ${projects.value.length} 个项目。`

    if (!currentProjectInitialized.value && !currentProject.value && projects.value.length > 0) {
      currentProject.value = projects.value[0]
    }

    currentProjectInitialized.value = true

    if (currentProject.value?.id) {
      const updatedCurrent = projects.value.find((item) => Number(item.id) === Number(currentProject.value.id))
      currentProject.value = updatedCurrent || projects.value[0] || null
    }

    syncSelectedPhotoProject()
  } catch (error) {
    projectMessage.value = error.message
  }
}

async function loadProjectTrash() {
  projectTrashLoading.value = true

  try {
    const response = await fetch(`${API_BASE}/projects/trash`)

    if (!response.ok) {
      throw new Error(`读取项目回收站失败：HTTP ${response.status}`)
    }

    const data = await response.json()
    projectTrash.value = Array.isArray(data) ? data : []
  } catch (error) {
    projectMessage.value = error.message
  } finally {
    projectTrashLoading.value = false
  }
}

async function toggleProjectTrash() {
  projectTrashOpen.value = !projectTrashOpen.value

  if (projectTrashOpen.value) {
    await loadProjectTrash()
  }
}

function isProjectSelected(project) {
  return selectedProjectIds.value.has(Number(project?.id))
}

function clearHighlightIfProjectHidden(nextSelectedIds) {
  const highlightedId = Number(currentProject.value?.id)

  if (highlightedId && !nextSelectedIds.has(highlightedId)) {
    currentProject.value = null
    highlightedProjectFlashId.value = null
    refreshMarkerStyles()
    return true
  }

  return false
}

async function setProjectSelected(project, checked) {
  const projectId = Number(project?.id)

  if (!projectId) {
    return
  }

  const nextSelectedIds = new Set(selectedProjectIds.value)

  if (checked) {
    nextSelectedIds.add(projectId)
  } else {
    nextSelectedIds.delete(projectId)
  }

  const clearedHighlight = clearHighlightIfProjectHidden(nextSelectedIds)
  selectedProjectIds.value = nextSelectedIds

  if (clearedHighlight) {
    projectMessage.value = `项目“${project.name}”已取消显示，并已清除高亮。`
  } else {
    projectMessage.value = `显示范围已更新：${nextSelectedIds.size} 个项目。`
  }

  await loadMapAssets(null, { fit: false })
}

async function selectAllProjects() {
  selectedProjectIds.value = new Set(projects.value.map((project) => Number(project.id)))
  projectMessage.value = `已全选 ${selectedProjectIds.value.size} 个项目。`
  await loadMapAssets(null, { fit: false })
}

async function clearProjectSelection() {
  const nextSelectedIds = new Set()
  const clearedHighlight = clearHighlightIfProjectHidden(nextSelectedIds)
  selectedProjectIds.value = nextSelectedIds
  projectMessage.value = clearedHighlight ? '已取消所有项目显示，并已清除高亮。' : '已取消所有项目显示。'
  await loadMapAssets(null, { fit: false })
}

async function invertProjectSelection() {
  const nextSelectedIds = new Set()
  const selectedIds = selectedProjectIds.value

  for (const project of projects.value) {
    const projectId = Number(project.id)
    if (!selectedIds.has(projectId)) {
      nextSelectedIds.add(projectId)
    }
  }

  const clearedHighlight = clearHighlightIfProjectHidden(nextSelectedIds)
  selectedProjectIds.value = nextSelectedIds
  projectMessage.value = clearedHighlight
    ? `已反选项目，当前显示 ${nextSelectedIds.size} 个项目，并已清除高亮。`
    : `已反选项目，当前显示 ${nextSelectedIds.size} 个项目。`
  await loadMapAssets(null, { fit: false })
}

function resetProjectForm() {
  projectForm.value = {
    name: '',
    code: '',
    description: '',
  }
}

function openCreateProjectDialog() {
  resetProjectForm()
  projectCreateMessage.value = ''
  projectLogOpen.value = false
  projectCreateDialogOpen.value = true
}

function closeCreateProjectDialog() {
  if (projectCreating.value) {
    return
  }

  projectCreateDialogOpen.value = false
  projectCreateMessage.value = ''
  resetProjectForm()
}

async function createProject() {
  const name = projectForm.value.name.trim()

  if (!name) {
    projectCreateMessage.value = '请先填写项目名称。'
    return
  }

  projectCreating.value = true
  projectCreateMessage.value = ''

  try {
    const payload = {
      name,
      code: projectForm.value.code.trim(),
      project_code: projectForm.value.code.trim(),
      description: projectForm.value.description.trim(),
    }

    const response = await fetch(`${API_BASE}/projects`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(payload),
    })

    if (!response.ok) {
      const text = await response.text()
      throw new Error(`创建项目失败：HTTP ${response.status} ${text}`)
    }

    const data = await response.json()

    resetProjectForm()
    projectCreateDialogOpen.value = false

    projectMessage.value = `项目创建成功：${data.name || name}`
    addProjectOperationLog('新建项目', `新建项目：${data.name || name}`)

    await loadProjects()

    const createdId = data.id
    const found = projects.value.find((item) => item.id === createdId)

    if (found) {
      currentProject.value = found
      selectedProjectIds.value = new Set([...selectedProjectIds.value, Number(found.id)])
      await loadAssets()
      await loadMapAssets(null, { fit: false })
    }
  } catch (error) {
    projectCreateMessage.value = error.message
  } finally {
    projectCreating.value = false
  }
}

function startEditProject(project) {
  editingProjectId.value = project.id
  editingProjectForm.value = {
    name: project.name || '',
    code: project.code || project.project_code || '',
    description: project.description || '',
  }
  projectMessage.value = `正在编辑项目：${project.name}`
}

function cancelEditProject() {
  editingProjectId.value = null
  editingProjectForm.value = {
    name: '',
    code: '',
    description: '',
  }
}

async function saveProjectEdit(project) {
  const name = editingProjectForm.value.name.trim()

  if (!name) {
    projectMessage.value = '项目名称不能为空。'
    return
  }

  projectEditSaving.value = true

  try {
    const response = await fetch(`${API_BASE}/projects/${project.id}`, {
      method: 'PATCH',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        name,
        code: editingProjectForm.value.code.trim(),
        description: editingProjectForm.value.description.trim(),
      }),
    })

    if (!response.ok) {
      const text = await response.text()
      throw new Error(`保存项目失败：HTTP ${response.status} ${text}`)
    }

    const updatedProject = await response.json()
    await loadProjects()

    if (Number(currentProject.value?.id) === Number(project.id)) {
      currentProject.value = projects.value.find((item) => Number(item.id) === Number(project.id)) || updatedProject
    }

    cancelEditProject()
    projectMessage.value = `项目已保存：${updatedProject.name || name}`
    addProjectOperationLog('编辑项目', `编辑项目：${updatedProject.name || name}`)
  } catch (error) {
    projectMessage.value = error.message
  } finally {
    projectEditSaving.value = false
  }
}

async function deleteProject(project) {
  if (!project?.id || projectDeleteRunning.value) {
    return
  }

  const photoCount = projectPhotoCount(project)
  const taskCount = projectTaskCount(project)
  const confirmed = window.confirm(
    `确定要将项目“${project.name}”移入回收站吗？\n\n该项目下共有 ${photoCount} 张照片、${taskCount} 个任务。\n移入回收站后，普通项目列表、地图和照片列表将不再显示该项目。\n照片文件不会被物理删除，可在回收站中恢复。`
  )

  if (!confirmed) {
    projectMessage.value = '已取消移入回收站。'
    return
  }

  projectDeleteRunning.value = true

  try {
    const response = await fetch(`${API_BASE}/projects/${project.id}`, {
      method: 'DELETE',
    })

    if (!response.ok) {
      const text = await response.text()
      throw new Error(`移入回收站失败：HTTP ${response.status} ${text}`)
    }

    selectedProjectIds.value = new Set(
      Array.from(selectedProjectIds.value).filter((id) => Number(id) !== Number(project.id))
    )

    const deletedCurrentProject = Number(currentProject.value?.id) === Number(project.id)
    await loadProjects()

    if (deletedCurrentProject) {
      currentProject.value = projects.value[0] || null
      if (currentProject.value?.id) {
        selectedProjectIds.value = new Set([...selectedProjectIds.value, Number(currentProject.value.id)])
        projectMessage.value = `项目“${project.name}”已移入回收站，已自动切换高亮项目为“${currentProject.value.name}”。`
      } else {
        projectMessage.value = `项目“${project.name}”已移入回收站。当前没有可用项目，请重新创建或从回收站恢复项目。`
      }
    } else {
      projectMessage.value = `项目“${project.name}”已移入回收站。`
    }

    addProjectOperationLog('删除项目到回收站', `删除项目到回收站：${project.name}`)
    await loadProjectTrash()
    await loadAssets()
    await loadMapAssets(null, { fit: false })
    await refreshAllTaskData()
  } catch (error) {
    projectMessage.value = error.message
  } finally {
    projectDeleteRunning.value = false
  }
}

async function restoreProject(project) {
  if (!project?.id || projectTrashActionRunning.value) {
    return
  }

  projectTrashActionRunning.value = true

  try {
    const response = await fetch(`${API_BASE}/projects/${project.id}/restore`, {
      method: 'POST',
    })

    if (!response.ok) {
      const text = await response.text()
      throw new Error(`恢复项目失败：HTTP ${response.status} ${text}`)
    }

    const restoredProject = await response.json()
    await loadProjects()
    await loadProjectTrash()

    const restored = projects.value.find((item) => Number(item.id) === Number(restoredProject.id)) || restoredProject
    selectedProjectIds.value = new Set([...selectedProjectIds.value, Number(restored.id)])

    if (!currentProject.value?.id) {
      currentProject.value = restored
    }

    projectMessage.value = `项目“${restored.name || project.name}”已从回收站恢复。`
    addProjectOperationLog('从回收站恢复项目', `从回收站恢复项目：${restored.name || project.name}`)
    await loadAssets()
    await loadMapAssets(null, { fit: false })
    await refreshAllTaskData()
  } catch (error) {
    projectMessage.value = error.message
  } finally {
    projectTrashActionRunning.value = false
  }
}

async function hardDeleteProject(project) {
  if (!project?.id || projectTrashActionRunning.value) {
    return
  }

  const confirmed = window.confirm(
    `确定要彻底删除项目“${project.name}”吗？\n\n此操作会删除数据库中的项目记录及关联记录，无法从回收站恢复。\n本版本不会物理删除照片文件，但项目与照片的关联记录将被删除。\n请确认你已经备份重要资料。`
  )

  if (!confirmed) {
    projectMessage.value = '已取消彻底删除。'
    return
  }

  projectTrashActionRunning.value = true

  try {
    const response = await fetch(`${API_BASE}/projects/${project.id}/hard`, {
      method: 'DELETE',
    })

    if (!response.ok) {
      const text = await response.text()
      throw new Error(`彻底删除项目失败：HTTP ${response.status} ${text}`)
    }

    await loadProjects()
    await loadProjectTrash()
    projectMessage.value = `项目“${project.name}”已彻底删除数据库记录，照片文件未被物理删除。`
    addProjectOperationLog('从回收站彻底删除项目', `从回收站彻底删除项目：${project.name}`)
    await loadAssets()
    await loadMapAssets(null, { fit: false })
    await refreshAllTaskData()
  } catch (error) {
    projectMessage.value = error.message
  } finally {
    projectTrashActionRunning.value = false
  }
}

async function setCurrentProject(project) {
  const isCurrentProject = Number(currentProject.value?.id) === Number(project?.id)
  const projectId = Number(project?.id)
  currentProject.value = isCurrentProject ? null : project
  if (!isCurrentProject && projectId) {
    selectedPhotoProjectId.value = projectId
  } else if (isCurrentProject) {
    clearPhotoProjectSelection()
  }
  if (!isCurrentProject) {
    uploadMessage.value = ''
  }
  taskMessage.value = ''
  trackedTaskMessage.value = ''
  trackedTask.value = null
  trackedTaskId.value = null
  selectedAssetId.value = null
  cancelManualGps(isCurrentProject ? '已取消高亮项目，补点模式已退出。' : '已切换高亮项目，补点模式已退出。')

  if (!isCurrentProject && projectId && !selectedProjectIds.value.has(projectId)) {
    selectedProjectIds.value = new Set([...selectedProjectIds.value, projectId])
    await loadMapAssets(null, { fit: false })
  }

  if (!isCurrentProject && projectId && activeSidebarTab.value === 'photos') {
    await loadAssets(projectId)
  }

  refreshMarkerStyles()

  await refreshAllTaskData()
}

async function fetchAssetsForProject(projectId) {
  const response = await fetch(`${API_BASE}/projects/${projectId}/assets`)

  if (!response.ok) {
    throw new Error(`读取照片列表失败：HTTP ${response.status}`)
  }

  const data = await response.json()
  return Array.isArray(data)
    ? data.map((item) => ({
        ...item,
        display_project_id: projectId,
        display_project_name: projects.value.find((project) => Number(project.id) === Number(projectId))?.name || '',
      }))
    : []
}

async function loadAssets(projectId = null) {
  const targetProjectId = Number(projectId || selectedPhotoProjectId.value)

  if (!targetProjectId) {
    assets.value = []
    selectAsset(null)
    uploadMessage.value = photoProjectOptions.value.length > 0
      ? '请先选择项目。'
      : '暂无项目，请先创建项目。'
    return
  }

  try {
    assets.value = await fetchAssetsForProject(targetProjectId)
    clearSelectedAssetIfNotInAssetList(assets.value)
    uploadMessage.value = `已加载 ${assets.value.length} 张照片记录。`
  } catch (error) {
    uploadMessage.value = error.message
  }
}

async function refreshPhotoAssets() {
  if (!selectedPhotoProjectId.value) {
    uploadMessage.value = '请先选择项目。'
    return
  }

  await loadAssets(selectedPhotoProjectId.value)
}

async function handlePhotoProjectChange() {
  if (!selectedPhotoProjectId.value) {
    currentProject.value = null
    await loadAssets(null)
    refreshMarkerStyles()
    return
  }

  syncHighlightProjectFromPhotoSelection(selectedPhotoProjectId.value)
  await loadAssets(selectedPhotoProjectId.value)
}

function handleFileChange(event) {
  selectedFiles.value = Array.from(event.target.files || [])
}

function extractTaskIds(data) {
  const ids = []

  if (!data) {
    return ids
  }

  if (data.task_id) {
    ids.push(data.task_id)
  }

  if (Array.isArray(data.task_ids)) {
    for (const id of data.task_ids) {
      if (id) {
        ids.push(id)
      }
    }
  }

  if (data.task?.id) {
    ids.push(data.task.id)
  }

  if (data.task?.task_id) {
    ids.push(data.task.task_id)
  }

  if (Array.isArray(data.tasks)) {
    for (const task of data.tasks) {
      if (task?.id) {
        ids.push(task.id)
      } else if (task?.task_id) {
        ids.push(task.task_id)
      }
    }
  }

  if (Array.isArray(data.assets)) {
    for (const asset of data.assets) {
      if (asset?.task_id) {
        ids.push(asset.task_id)
      }
    }
  }

  return [...new Set(ids)]
}

async function uploadPhotos() {
  const uploadProjectId = Number(selectedPhotoProjectId.value)

  if (!uploadProjectId) {
    uploadMessage.value = '请先选择上传项目。'
    return
  }

  if (selectedFiles.value.length === 0) {
    uploadMessage.value = '请先选择照片文件。'
    return
  }

  uploading.value = true
  uploadMessage.value = '正在上传照片……'
  const uploadCount = selectedFiles.value.length
  const uploadFilenames = selectedFiles.value.map((file) => file.name).filter(Boolean)
  const uploadProjectName = projectNameById(uploadProjectId, selectedPhotoProjectLabel.value || '未知项目')

  try {
    const formData = new FormData()

    for (const file of selectedFiles.value) {
      formData.append('files', file)
      formData.append('file', file)
    }

    const response = await fetch(`${API_BASE}/projects/${uploadProjectId}/assets/upload`, {
      method: 'POST',
      body: formData,
    })

    if (!response.ok) {
      const text = await response.text()
      throw new Error(`上传失败：HTTP ${response.status} ${text}`)
    }

    const data = await response.json()
    const taskIds = extractTaskIds(data)

    selectedFiles.value = []

    if (fileInputRef.value) {
      fileInputRef.value.value = ''
    }

    uploadMessage.value = `上传完成：成功 ${data.created ?? data.count ?? uploadCount} 张。后台 worker 处理完成后，列表会自动更新。`
    uploadFilenames.forEach((filename) => {
      addAssetOperationRecord({
        type: '上传照片',
        filename,
        projectName: uploadProjectName,
        description: `${filename} 上传到项目“${uploadProjectName}”。`,
      })
    })

    await loadAssets(uploadProjectId)
    await loadProjects()
    await loadMapAssets(null, { fit: false })
    await refreshAllTaskData()
    startSmartPolling('上传完成，已自动启动任务状态智能轮询。')

    if (taskIds.length > 0) {
      const lastTaskId = taskIds[taskIds.length - 1]
      await startTrackedTaskPolling(lastTaskId)
    } else {
      trackedTaskMessage.value = '照片已上传，正在通过任务状态中心自动轮询处理结果。'
    }
  } catch (error) {
    uploadMessage.value = error.message
  } finally {
    uploading.value = false
  }
}

function taskQueryParams() {
  const params = new URLSearchParams()

  if (taskScope.value === 'current' && currentProject.value?.id) {
    params.set('project_id', String(currentProject.value.id))
  }

  if (taskStatusFilter.value !== 'all') {
    params.set('status', taskStatusFilter.value)
  }

  return params.toString()
}

async function refreshTasks() {
  try {
    const query = taskQueryParams()
    const url = query ? `${API_BASE}/tasks?${query}` : `${API_BASE}/tasks`

    const response = await fetch(url)

    if (!response.ok) {
      throw new Error(`读取任务列表失败：HTTP ${response.status}`)
    }

    const data = await response.json()
    tasks.value = Array.isArray(data) ? data : []
    syncTrackedTaskFromTaskList()

    const scopeText = taskScope.value === 'current' ? '当前项目' : '全部项目'
    const filterText = taskStatusFilter.value === 'all' ? '全部状态' : taskStatusName(taskStatusFilter.value)

    taskMessage.value = `已加载 ${tasks.value.length} 条任务记录。范围：${scopeText}；筛选：${filterText}。`
  } catch (error) {
    taskMessage.value = error.message
  }
}

async function refreshTaskSummary() {
  try {
    const params = new URLSearchParams()

    if (taskScope.value === 'current' && currentProject.value?.id) {
      params.set('project_id', String(currentProject.value.id))
    }

    const query = params.toString()
    const url = query ? `${API_BASE}/tasks/summary?${query}` : `${API_BASE}/tasks/summary`

    const response = await fetch(url)

    if (!response.ok) {
      throw new Error(`读取任务汇总失败：HTTP ${response.status}`)
    }

    taskSummary.value = await response.json()
  } catch {
    taskSummary.value = null
  }
}

async function refreshAllTaskData() {
  await refreshTaskSummary()
  await refreshTasks()
}

function syncTrackedTaskFromTaskList() {
  if (!trackedTaskId.value) {
    return
  }

  const found = tasks.value.find((task) => {
    return (
      String(task.id) === String(trackedTaskId.value) ||
      String(task.celery_task_id) === String(trackedTaskId.value)
    )
  })

  if (found) {
    trackedTask.value = found
  }
}

async function refreshAssetsForCurrentProject() {
  if (currentProject.value?.id) {
    await loadAssets(currentProject.value.id)
  }
}

function startSmartPolling(message = '已启动任务状态智能轮询。') {
  smartPollingMessage.value = message
  smartPollingRunning.value = true

  if (smartPollingTimer) {
    return
  }

  runSmartPollingTick(true)

  smartPollingTimer = setInterval(() => {
    runSmartPollingTick(false)
  }, 2500)
}

function stopSmartPolling(message = '智能轮询空闲。') {
  if (smartPollingTimer) {
    clearInterval(smartPollingTimer)
    smartPollingTimer = null
  }

  smartPollingRunning.value = false
  smartPollingMessage.value = message
}

async function runSmartPollingTick(forceRefreshAssets = false) {
  if (smartPollingBusy) {
    return
  }

  smartPollingBusy = true

  try {
    await refreshAllTaskData()

    smartPollingLastRefresh.value = formatDate(new Date().toISOString())
    const activeCount = activeTaskCount.value

    if (forceRefreshAssets || activeCount > 0) {
      await refreshAssetsForCurrentProject()
    }

    if (activeCount > 0) {
      smartPollingRunning.value = true
      smartPollingMessage.value = `智能轮询中：还有 ${activeCount} 个后台任务正在等待或处理中。`
      return
    }

    if (smartPollingTimer) {
      await refreshAssetsForCurrentProject()
      stopSmartPolling('后台任务已全部结束，照片列表已自动刷新，智能轮询已停止。')
    } else {
      smartPollingMessage.value = '当前没有等待中/处理中的任务，智能轮询空闲。'
    }
  } catch (error) {
    smartPollingMessage.value = `智能轮询刷新失败：${error.message}`
  } finally {
    smartPollingBusy = false
  }
}

async function getTaskById(taskId) {
  const response = await fetch(`${API_BASE}/tasks/${taskId}`)

  if (!response.ok) {
    throw new Error(`查询任务失败：HTTP ${response.status}`)
  }

  return await response.json()
}

function stopTrackedTaskPolling() {
  if (trackedTaskTimer.value) {
    clearInterval(trackedTaskTimer.value)
    trackedTaskTimer.value = null
  }

  trackedTaskPolling.value = false
}

async function refreshAfterTaskFinished(task) {
  await refreshAllTaskData()

  if (currentProject.value?.id) {
    await loadAssets(currentProject.value.id)
  }

  if (task.status === 'done') {
    trackedTaskMessage.value = `后台处理完成：任务 #${task.id} 已完成，照片列表已刷新。`
  } else if (task.status === 'failed') {
    trackedTaskMessage.value = `后台处理失败：任务 #${task.id}，原因：${task.error_message || '未返回具体错误'}`
  }
}

async function startTrackedTaskPolling(taskId) {
  if (!taskId) {
    trackedTaskMessage.value = '已上传照片，但后端没有返回 task_id，无法自动追踪任务。'
    return
  }

  stopTrackedTaskPolling()

  trackedTaskId.value = taskId
  trackedTask.value = null
  trackedTaskPolling.value = true
  trackedTaskMessage.value = `已创建后台任务 #${taskId}，正在自动追踪处理状态……`

  const tick = async () => {
    try {
      const task = await getTaskById(taskId)
      trackedTask.value = task

      await refreshAllTaskData()

      if (task.status === 'pending') {
        trackedTaskMessage.value = `任务 #${task.id} 等待处理中……`
      } else if (task.status === 'processing') {
        trackedTaskMessage.value = `任务 #${task.id} 正在处理中，进度 ${task.progress ?? 0}%……`
      } else if (task.status === 'done' || task.status === 'failed') {
        stopTrackedTaskPolling()
        await refreshAfterTaskFinished(task)
      }
    } catch (error) {
      stopTrackedTaskPolling()
      trackedTaskMessage.value = `任务追踪失败：${error.message}`
    }
  }

  await tick()

  if (trackedTaskPolling.value) {
    trackedTaskTimer.value = setInterval(tick, 2000)
  }
}

async function setTaskScope(value) {
  taskScope.value = value
  await refreshAllTaskData()

  if (activeTaskCount.value > 0) {
    startSmartPolling('检测到当前范围内仍有后台任务，已自动保持智能轮询。')
  }
}

async function setTaskStatusFilter(value) {
  taskStatusFilter.value = value
  await refreshAllTaskData()

  if (activeTaskCount.value > 0) {
    startSmartPolling('检测到当前筛选条件下仍有后台任务，已自动保持智能轮询。')
  }
}

function taskStatusName(status) {
  const names = {
    all: '全部',
    pending: '等待中',
    processing: '处理中',
    done: '已完成',
    failed: '失败',
  }

  return names[status] || status || '-'
}

function taskStatusClass(status) {
  if (status === 'done') {
    return 'badge-success'
  }

  if (status === 'failed') {
    return 'badge-danger'
  }

  if (status === 'processing') {
    return 'badge-warning'
  }

  return 'badge-muted'
}

function taskFilename(task) {
  return task?.task_filename || task?.payload_json?.filename || task?.payload_json?.storage_path || '-'
}

function taskProjectId(task) {
  return task?.project_id || task?.payload_json?.project_id || '-'
}

function taskAssetId(task) {
  return task?.asset_id || task?.payload_json?.asset_id || '-'
}

function pickTextFromObject(value, keys) {
  if (!value || typeof value !== 'object') {
    return ''
  }

  for (const key of keys) {
    const item = value[key]

    if (typeof item === 'string' && item.trim()) {
      return item.trim()
    }

    if (item && typeof item === 'object') {
      const nested = pickTextFromObject(item, keys)

      if (nested) {
        return nested
      }
    }
  }

  return ''
}

function taskErrorText(task) {
  if (task?.error_message) {
    return String(task.error_message)
  }

  const resultText = pickTextFromObject(task?.result_json, [
    'error',
    'error_message',
    'message',
    'detail',
    'exception',
  ])

  if (resultText) {
    return resultText
  }

  if (task?.status === 'failed') {
    return '任务状态为 failed，但后端没有返回详细错误信息。'
  }

  return ''
}

function taskFailureAdvice(task) {
  const text = taskErrorText(task).toLowerCase()

  if (text.includes('exif') || text.includes('gps')) {
    return '建议检查照片 EXIF/GPS 信息是否异常，或者尝试换一张照片重新上传。'
  }

  if (text.includes('pillow') || text.includes('image') || text.includes('cannot identify')) {
    return '建议检查图片格式是否损坏，或者先用系统照片查看器打开确认图片可正常显示。'
  }

  if (text.includes('permission') || text.includes('denied')) {
    return '建议检查 data 目录权限，确认容器可以写入原图、预览图和缩略图目录。'
  }

  if (text.includes('redis') || text.includes('celery')) {
    return '建议检查 Redis 和 worker-media 容器是否正常运行。'
  }

  if (text.includes('database') || text.includes('sql') || text.includes('postgres')) {
    return '建议检查数据库连接和 assets/tasks 表记录是否正常。'
  }

  return '建议先展开任务详情，查看 payload_json 和 result_json；必要时再查看 worker-media 日志。'
}

function taskFileDisplay(task) {
  return taskFilename(task) || '-'
}

function shouldShowTaskError(task) {
  return task?.status === 'failed' || Boolean(task?.error_message) || Boolean(taskErrorText(task))
}


function syncRoute() {
  currentRoute.value = window.location.hash || '#/'
}

function navigateTo(path) {
  window.location.hash = path
  syncRoute()

  if (path === '/') {
    restoreHomeMap()
  }
}

function diagnosticStatusName(status) {
  const names = {
    ok: '正常',
    warning: '警告',
    failed: '失败',
    skipped: '跳过',
    running: '检测中',
  }

  return names[status] || status || '-'
}

function diagnosticBadgeClass(status) {
  if (status === 'ok') {
    return 'diagnostic-ok'
  }

  if (status === 'failed') {
    return 'diagnostic-failed'
  }

  if (status === 'warning') {
    return 'diagnostic-warning'
  }

  if (status === 'running') {
    return 'diagnostic-running'
  }

  return 'diagnostic-skipped'
}

function summarizeDiagnosticPayload(data) {
  if (Array.isArray(data)) {
    return `接口返回数组，共 ${data.length} 条记录。`
  }

  if (data && typeof data === 'object') {
    if (data.component === 'worker-redis') {
      const redisStatus = data.redis?.status || '-'
      const workerStatus = data.worker?.status || '-'
      const workerCount = data.worker?.online_count ?? 0
      const mediaTask = data.worker?.media_process_asset_registered ? '已注册' : '未检测到'
      return `redis=${redisStatus}；worker=${workerStatus}；在线 worker=${workerCount}；media.process_asset=${mediaTask}。`
    }

    if (data.status || data.service || data.version) {
      const parts = []

      if (data.status) {
        parts.push(`status=${data.status}`)
      }

      if (data.service) {
        parts.push(`service=${data.service}`)
      }

      if (data.version) {
        parts.push(`version=${data.version}`)
      }

      if (parts.length > 0) {
        return parts.join('；')
      }
    }

    if (typeof data.total !== 'undefined') {
      return `接口返回汇总 total=${data.total}。`
    }

    const keys = Object.keys(data)
    return `接口返回对象，字段：${keys.slice(0, 8).join('、') || '无'}。`
  }

  if (typeof data === 'string') {
    return data.slice(0, 120)
  }

  return '接口有返回内容。'
}

async function runOneDiagnostic(check) {
  if (check.skipped) {
    return {
      ...check,
      status: 'skipped',
      statusText: diagnosticStatusName('skipped'),
      detail: check.skipReason || '本项暂不检测。',
      payload: null,
      durationMs: 0,
    }
  }

  const startedAt = Date.now()
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), 15000)

  try {
    const response = await fetch(apiUrl(check.path), {
      method: check.method || 'GET',
      signal: controller.signal,
    })

    const rawText = await response.text()
    let payload = rawText

    try {
      payload = rawText ? JSON.parse(rawText) : null
    } catch {
      payload = rawText
    }

    if (!response.ok) {
      return {
        ...check,
        status: 'failed',
        statusText: diagnosticStatusName('failed'),
        detail: `HTTP ${response.status} ${response.statusText || ''}`.trim(),
        payload,
        durationMs: Date.now() - startedAt,
      }
    }

    const payloadStatus = String(payload?.status || payload?.detail?.status || '').toLowerCase()

    if (payloadStatus === 'failed' || payloadStatus === 'error') {
      return {
        ...check,
        status: 'failed',
        statusText: diagnosticStatusName('failed'),
        detail: summarizeDiagnosticPayload(payload),
        payload,
        durationMs: Date.now() - startedAt,
      }
    }

    const finalStatus = payloadStatus === 'warning' ? 'warning' : 'ok'

    return {
      ...check,
      status: finalStatus,
      statusText: diagnosticStatusName(finalStatus),
      detail: summarizeDiagnosticPayload(payload),
      payload,
      durationMs: Date.now() - startedAt,
    }
  } catch (error) {
    const isAbort = error?.name === 'AbortError'

    return {
      ...check,
      status: 'failed',
      statusText: diagnosticStatusName('failed'),
      detail: isAbort ? '请求超时：15 秒内没有收到后端响应。' : error.message,
      payload: null,
      durationMs: Date.now() - startedAt,
    }
  } finally {
    clearTimeout(timer)
  }
}

function buildDiagnosticChecks() {
  const checks = [
    {
      id: 'api-health',
      name: 'API 健康检查',
      path: '/api/health',
      description: '确认 FastAPI 后端服务是否在线，版本号和 media 目录配置是否能正常返回。',
    },
    {
      id: 'db-check',
      name: '数据库连接检查',
      path: '/api/db-check',
      description: '确认后端能否连接数据库，并执行最基础的 SELECT 1。',
    },
    {
      id: 'projects',
      name: '项目接口检查',
      path: '/api/projects',
      description: '确认项目列表接口可读，前端项目管理区依赖这个接口。',
    },
    {
      id: 'tasks',
      name: '任务列表接口检查',
      path: '/api/tasks',
      description: '确认任务状态中心可以读取后台任务列表。',
    },
    {
      id: 'tasks-summary',
      name: '任务汇总接口检查',
      path: '/api/tasks/summary',
      description: '确认任务状态中心的全部、等待中、处理中、已完成、失败等统计可用。',
    },
  ]

  if (currentProject.value?.id) {
    checks.push({
      id: 'current-assets',
      name: '当前项目照片接口检查',
      path: `/api/projects/${currentProject.value.id}/assets`,
      description: `确认当前项目“${currentProject.value.name}”的照片列表接口可读。`,
    })
  } else {
    checks.push({
      id: 'current-assets',
      name: '当前项目照片接口检查',
      path: '-',
      description: '需要先有当前项目，才能检测项目照片列表接口。',
      skipped: true,
      skipReason: '尚未选择当前项目，已跳过。',
    })
  }

  checks.push({
    id: 'worker-redis',
    name: 'Worker / Redis 深度检测',
    path: '/api/diagnostics/worker',
    description: '真实检测 Redis broker、worker-media 在线状态和 media.process_asset 核心照片处理任务是否注册。',
  })

  return checks
}

async function runDiagnostics() {
  diagnosticsRunning.value = true
  diagnosticsMessage.value = '正在执行系统检测……'
  diagnosticsLastRun.value = formatDate(new Date().toISOString())
  diagnosticsResults.value = buildDiagnosticChecks().map((check) => ({
    ...check,
    status: 'running',
    statusText: diagnosticStatusName('running'),
    detail: '等待检测结果……',
    payload: null,
    durationMs: 0,
  }))

  const checks = buildDiagnosticChecks()
  const results = []

  for (const check of checks) {
    const result = await runOneDiagnostic(check)
    results.push(result)
    diagnosticsResults.value = [
      ...results,
      ...checks.slice(results.length).map((item) => ({
        ...item,
        status: 'running',
        statusText: diagnosticStatusName('running'),
        detail: '等待检测结果……',
        payload: null,
        durationMs: 0,
      })),
    ]
  }

  diagnosticsResults.value = results

  const failedCount = results.filter((item) => item.status === 'failed').length
  const warningCount = results.filter((item) => item.status === 'warning').length
  const skippedCount = results.filter((item) => item.status === 'skipped').length
  const okCount = results.filter((item) => item.status === 'ok').length

  diagnosticsMessage.value = `检测完成：正常 ${okCount} 项，警告 ${warningCount} 项，失败 ${failedCount} 项，跳过 ${skippedCount} 项。`
  diagnosticsRunning.value = false
}

watch(isDiagnosticsPage, async (isDiagnostic) => {
  if (isDiagnostic) {
    detachMap()
    return
  }

  await restoreHomeMap()
})

watch(currentProject, async (project) => {
  refreshMarkerStyles()

  await nextTick()
  await refreshAllTaskData()

  if (project?.id && activeTaskCount.value > 0) {
    startSmartPolling('当前项目存在等待中或处理中的后台任务，已自动启动智能轮询。')
  }
})

watch(() => printMapOptions.value.renderScale, (value) => {
  savePrintMapScale(value)
})

watch(currentProjectId, (projectId) => {
  if (!printMapPreview.value.open) {
    printMapProjectId.value = Number(projectId || projects.value[0]?.id || 0) || null
  }
})

watch(projects, () => {
  ensurePrintMapProjectSelection()
})

watch(
  () => [
    printMapProjectId.value,
    printMapOptions.value.paperSize,
    printMapOptions.value.orientation,
    printMapOptions.value.renderScale,
    printMapOptions.value.range,
    printMapOptions.value.showTitle,
    printMapOptions.value.showScale,
    printMapOptions.value.showNorth,
    printMapOptions.value.showPointNumber,
  ],
  () => {
    printMapOptions.value.range = normalizePrintMapRange(printMapOptions.value.range)
    schedulePrintMapPreviewRefresh()
  },
)

watch(
  () => [
    printPhotoPreview.value.open,
    printPhotoOptions.value.paperSize,
    printPhotoOptions.value.orientation,
    printPhotoOptions.value.layout,
    printPhotoVisibleAssets.value.length,
  ],
  () => {
    refreshPrintPhotoImageMetrics()
  },
)

onMounted(async () => {
  loadAssetOperationRecords()
  syncRoute()
  window.addEventListener('hashchange', syncRoute)
  window.addEventListener('resize', handleWindowResize)
  document.addEventListener('visibilitychange', handlePageVisibilityChange)
  window.addEventListener('focus', handlePageFocus)
  window.addEventListener('pageshow', handlePageShow)
  handleWindowResize()
  initMap()
  await loadProjects()
  await loadAssets()
  await loadMapAssets(null, { fit: false })
  await loadProjectTrash()
  await loadAssetTrash()
  await refreshAllTaskData()

  if (activeTaskCount.value > 0) {
    startSmartPolling('检测到已有等待中或处理中的后台任务，已自动启动智能轮询。')
  }
})

onBeforeUnmount(() => {
  window.removeEventListener('hashchange', syncRoute)
  window.removeEventListener('resize', handleWindowResize)
  document.removeEventListener('visibilitychange', handlePageVisibilityChange)
  window.removeEventListener('focus', handlePageFocus)
  window.removeEventListener('pageshow', handlePageShow)
  stopSidebarResize()
  stopRemarkDialogDrag()
  stopMarkerLabelDrag({ save: false })
  stopTrackedTaskPolling()
  stopSmartPolling()
  if (printMapPreviewRefreshTimer) {
    window.clearTimeout(printMapPreviewRefreshTimer)
    printMapPreviewRefreshTimer = null
  }
  printMapPreviewRefreshPending = false

  if (mapMarkerSource) {
    mapMarkerSource.clear()
  }

  if (manualGpsSource) {
    manualGpsSource.clear()
  }

  if (projectNumberingRoadSource) {
    projectNumberingRoadSource.clear()
  }

  if (markerLabelViewportDblClickHandler && mapInstance?.getViewport?.()) {
    mapInstance.getViewport().removeEventListener('dblclick', markerLabelViewportDblClickHandler, true)
    markerLabelViewportDblClickHandler = null
  }
  removeMarkerLabelViewportPressHandlers()

  if (mapClusterSource) {
    mapClusterSource.clear()
  }

  destroyMaplibreBasemap()

  if (mapInstance) {
    mapInstance.setTarget(null)
    mapInstance = null
  }
})
</script>

<template>
  <div :class="['app-shell', { 'sidebar-is-resizing': sidebarResizing, 'print-clean-mode': printCleanMode }]">
    <header class="app-header">
      <div class="brand-block">
        <div class="brand-row">
          <h1>工程照片地图管理系统</h1>
          <button class="sidebar-toggle-btn" @click="toggleSidebar">
            {{ sidebarOpen ? '隐藏侧边栏' : '侧边栏' }}
          </button>
        </div>
      </div>

      <div v-if="!isDiagnosticsPage" class="header-search-box" role="search">
        <span class="header-search-icon" aria-hidden="true">⌕</span>
        <input
          v-model="mapSearchKeyword"
          type="text"
          placeholder="搜索照片、项目、道路或标识"
          @keyup.enter="runMapSearch"
        />
        <button class="header-search-btn" @click="runMapSearch">搜索</button>
      </div>

      <nav class="top-nav">
        <button :class="!isDiagnosticsPage ? 'nav-btn active' : 'nav-btn'" @click="navigateTo('/')">首页</button>
        <button :class="isDiagnosticsPage ? 'nav-btn active' : 'nav-btn'" @click="navigateTo('/diagnostics')">系统检测</button>
      </nav>

      <div class="header-actions">
        <button class="header-mini-btn" @click="headerPlaceholder('语言')">语言</button>
        <button class="header-mini-btn" @click="headerPlaceholder('登录')">登录</button>
        <button class="header-mini-btn" @click="headerPlaceholder('注册')">注册</button>
      </div>
    </header>

    <main v-if="!isDiagnosticsPage" class="app-main">
      <section
        v-show="sidebarOpen"
        :class="['left-panel', { 'left-panel-resizing': sidebarResizing }]"
        :style="sidebarStyle"
      >
        <div class="sidebar-close-row">
          <div class="sidebar-window-actions">
            <button
              class="sidebar-size-btn"
              type="button"
              :title="sidebarMaximized ? '还原侧边栏' : '最大化侧边栏'"
              :aria-label="sidebarMaximized ? '还原侧边栏' : '最大化侧边栏'"
              @click="toggleSidebarMaximize"
            >
              <span class="sidebar-maximize-icon" aria-hidden="true"></span>
            </button>
            <button
              class="sidebar-close-btn"
              type="button"
              title="关闭侧边栏"
              aria-label="关闭侧边栏"
              @click="closeSidebar"
            >
              ×
            </button>
          </div>
        </div>

        <div class="sidebar-tab-row" role="tablist" aria-label="工作侧边栏标签">
          <button
            v-for="tab in sidebarTabs"
            :key="tab.key"
            type="button"
            :class="['sidebar-tab-button', { active: activeSidebarTab === tab.key }]"
            :title="tab.tooltip"
            :aria-label="tab.tooltip"
            @click="setSidebarTab(tab.key)"
          >
            <span class="sidebar-tab-icon" aria-hidden="true">
              <svg v-if="tab.key === 'project'" viewBox="0 0 24 24" class="tab-tool-icon">
                <path d="M4 19.2V8.8L12 4.4l8 4.4v10.4H4Z" fill="#dbeafe" stroke="#2563eb" />
                <path d="M7.2 19.2v-6.4h9.6v6.4" fill="#f8fafc" stroke="#2563eb" />
                <path d="M8.4 10.2h2.2M13.4 10.2h2.2" stroke="#0f766e" />
                <path d="M5.8 18h12.4" stroke="#f59e0b" />
              </svg>
              <svg v-else-if="tab.key === 'photos'" viewBox="0 0 24 24" class="tab-tool-icon">
                <rect x="4.2" y="5" width="15.6" height="14" rx="2" fill="#eff6ff" stroke="#2563eb" />
                <path d="M6.2 17.2l4.2-4.1 3 2.8 1.8-1.7 2.6 3H6.2Z" fill="#34d399" stroke="#059669" />
                <circle cx="9" cy="9.8" r="1.7" fill="#fbbf24" stroke="#d97706" />
                <path d="M5.8 7.3h12.4" stroke="#93c5fd" />
              </svg>
              <svg v-else-if="tab.key === 'noGps'" viewBox="0 0 24 24" class="tab-tool-icon">
                <path d="M12 21s5.8-5.1 5.8-10.8a5.8 5.8 0 0 0-11.6 0C6.2 15.9 12 21 12 21Z" fill="#fb7185" stroke="#be123c" />
                <circle cx="12" cy="10.1" r="2.2" fill="#fee2e2" stroke="#be123c" />
                <path d="M5 4.8 19 19.2" stroke="#334155" />
                <path d="M4.4 5.4 5.6 4.2M18.4 19.8l1.2-1.2" stroke="#334155" />
              </svg>
              <svg v-else-if="tab.key === 'points'" viewBox="0 0 24 24" class="tab-tool-icon">
                <circle cx="12" cy="12" r="7.1" fill="#dbeafe" stroke="#2563eb" />
                <circle cx="12" cy="12" r="4.2" fill="#bfdbfe" stroke="#2563eb" />
                <circle cx="12" cy="12" r="2" fill="#22c55e" stroke="#15803d" />
                <path d="M12 2.8v3M12 18.2v3M2.8 12h3M18.2 12h3" stroke="#334155" />
              </svg>
              <svg v-else-if="tab.key === 'tasks'" viewBox="0 0 24 24" class="tab-tool-icon">
                <rect x="5.2" y="4.6" width="13.6" height="15.4" rx="2" fill="#f8fafc" stroke="#475569" />
                <path d="M9 3.9h6l.8 2.4H8.2L9 3.9Z" fill="#bfdbfe" stroke="#2563eb" />
                <path d="M8.2 10h6.8M8.2 13.4h5" stroke="#64748b" />
                <path d="m14.3 17 1.5 1.5 3-3.2" stroke="#16a34a" />
                <path d="M8.2 16.8h3.4" stroke="#64748b" />
              </svg>
              <svg v-else viewBox="0 0 24 24" class="tab-tool-icon">
                <path d="M6 16.8h12v2.6H6v-2.6Z" fill="#ccfbf1" stroke="#0f766e" />
                <path d="M8 13.6h8l1.5 3.2h-11L8 13.6Z" fill="#f8fafc" stroke="#0f766e" />
                <path d="M12 4.4v9.1" stroke="#2563eb" />
                <path d="m8.7 10.3 3.3 3.3 3.3-3.3" fill="#dbeafe" stroke="#2563eb" />
                <path d="M7 19.4h10" stroke="#14b8a6" />
              </svg>
            </span>
            <span v-if="activeSidebarTab === tab.key" class="sidebar-tab-label">{{ tab.name }}</span>
          </button>
        </div>

        <div class="sidebar-tab-content">
          <template v-if="activeSidebarTab === 'project'">
            <div class="card project-card-shell">
              <div v-if="projectCreateDialogOpen" class="project-dialog-backdrop" @click.self="closeCreateProjectDialog">
                <section class="project-dialog" role="dialog" aria-modal="true" aria-label="创建项目">
                  <div class="project-dialog-header">
                    <h3>创建项目</h3>
                    <button type="button" class="project-dialog-close" aria-label="取消创建项目" @click="closeCreateProjectDialog">×</button>
                  </div>

                  <div class="form-group">
                    <label>项目名称</label>
                    <input v-model="projectForm.name" type="text" placeholder="例如：新华路道路维修工程" />
                  </div>

                  <div class="form-group">
                    <label>项目编号</label>
                    <input v-model="projectForm.code" type="text" placeholder="例如：XHL-2026-001" />
                  </div>

                  <div class="form-group">
                    <label>项目说明 / 备注</label>
                    <textarea v-model="projectForm.description" placeholder="可填写项目说明，也可以暂时不填"></textarea>
                  </div>

                  <div v-if="projectCreateMessage" class="project-dialog-message">{{ projectCreateMessage }}</div>

                  <div class="project-dialog-actions">
                    <button class="secondary-btn small-btn" type="button" :disabled="projectCreating" @click="closeCreateProjectDialog">取消</button>
                    <button class="primary-btn small-btn" type="button" :disabled="projectCreating" @click="createProject">
                      {{ projectCreating ? '创建中…' : '创建' }}
                    </button>
                  </div>
                </section>
              </div>

              <div v-if="projectLogOpen" class="project-dialog-backdrop" @click.self="closeProjectLogDialog">
                <section class="project-dialog project-log-dialog" role="dialog" aria-modal="true" aria-label="操作记录">
                  <div class="project-dialog-header">
                    <h3>操作记录</h3>
                    <button type="button" class="project-dialog-close" aria-label="关闭操作记录" @click="closeProjectLogDialog">×</button>
                  </div>

                  <div v-if="projectOperationLogs.length === 0" class="empty-box">暂无操作记录。</div>
                  <div v-else class="project-log-list">
                    <article v-for="record in projectOperationLogs" :key="record.id" class="project-log-item">
                      <time>{{ formatDate(record.time) }}</time>
                      <strong>{{ record.type }}</strong>
                      <p>{{ record.message }}</p>
                    </article>
                  </div>

                  <div class="project-dialog-actions">
                    <button class="light-btn small-btn" type="button" @click="clearProjectOperationLogs">清空记录</button>
                    <button class="secondary-btn small-btn" type="button" @click="closeProjectLogDialog">关闭</button>
                  </div>
                </section>
              </div>

              <div class="project-list-header">
                <div class="project-list-control-box">
                  <div class="project-list-meta-row">
                    <span class="project-scope-chip">显示范围：{{ selectedProjectCount }} / {{ projects.length }}</span>
                    <label class="project-sort-control">
                      <span>排序</span>
                      <select v-model="projectSortMode">
                        <option value="created_desc">创建时间：新到旧</option>
                        <option value="created_asc">创建时间：旧到新</option>
                        <option value="name_asc">项目名称：升序</option>
                        <option value="name_desc">项目名称：降序</option>
                        <option value="photo_desc">照片数量：多到少</option>
                        <option value="photo_asc">照片数量：少到多</option>
                      </select>
                    </label>
                  </div>
                  <div class="project-page-actions">
                    <button class="project-create-btn" type="button" @click="openCreateProjectDialog">创建项目</button>
                    <button
                      type="button"
                      class="project-map-fit-btn"
                      title="缩放到所有已勾选项目点位范围"
                      aria-label="缩放到所有已勾选项目点位范围"
                      @click="zoomToSelectedProjectPoints"
                    >
                      缩放
                    </button>
                    <button
                      type="button"
                      class="project-trash-toggle"
                      title="打开项目回收站：查看、恢复或彻底删除已移入回收站的项目。"
                      @click="toggleProjectTrash"
                    >
                      回收站 {{ projectTrash.length }}
                    </button>
                    <button
                      type="button"
                      class="project-log-toggle"
                      title="查看本次页面打开后的项目操作记录。"
                      @click="openProjectLogDialog"
                    >
                      操作记录
                    </button>
                  </div>
                  <p v-if="currentProjectHidden" class="project-inline-note">
                    高亮项目已不在显示范围内，请重新勾选或取消高亮。
                  </p>
                </div>
              </div>

              <div v-if="projectTrashOpen" class="project-trash-panel">
                <div class="project-trash-header">
                  <strong>项目回收站</strong>
                  <button
                    type="button"
                    class="project-trash-refresh"
                    title="刷新回收站项目列表"
                    @click="loadProjectTrash"
                  >
                    ⟳
                  </button>
                </div>
                <div v-if="projectTrashLoading" class="empty-box">正在读取回收站……</div>
                <div v-else-if="projectTrash.length === 0" class="empty-box">回收站为空</div>
                <div v-else class="project-trash-list">
                  <article v-for="trashProject in projectTrash" :key="trashProject.id" class="project-trash-item">
                    <strong>{{ trashProject.name }}</strong>
                    <p>编号：{{ trashProject.code || trashProject.project_code || '-' }}</p>
                    <p>删除时间：{{ formatDate(trashProject.deleted_at) }}</p>
                    <p>照片：{{ projectPhotoCount(trashProject) }} 张；任务：{{ projectTaskCount(trashProject) }} 个</p>
                    <div class="project-card-actions">
                      <button class="light-btn small-btn" :disabled="projectTrashActionRunning" @click="restoreProject(trashProject)">恢复</button>
                      <button class="danger-btn small-btn" :disabled="projectTrashActionRunning" @click="hardDeleteProject(trashProject)">彻底删除</button>
                    </div>
                  </article>
                </div>
              </div>

              <div class="project-selection-toolbar">
                <button type="button" class="light-btn small-btn" @click="selectAllProjects">全选</button>
                <button type="button" class="light-btn small-btn" @click="clearProjectSelection">全不选</button>
                <button type="button" class="light-btn small-btn" @click="invertProjectSelection">反选</button>
                <button
                  type="button"
                  class="light-btn small-btn project-highlight-locate-btn"
                  :disabled="!currentProject?.id"
                  title="滚动到当前高亮项目。"
                  @click="scrollToHighlightedProject"
                >
                  定位高亮
                </button>
              </div>

              <div v-if="projects.length === 0" class="empty-box">暂无项目</div>
              <div v-else-if="selectedProjectCount === 0" class="empty-box">
                当前未选择任何项目，请勾选需要在地图、照片和点位列表中显示的项目。
              </div>

              <div
                v-for="project in sortedProjects"
                :key="project.id"
                class="project-item"
                :data-project-id="project.id"
                :class="{
                  'project-item-selected': isProjectSelected(project),
                  'project-item-current': Number(project.id) === Number(currentProject?.id),
                  'project-item-flash': Number(project.id) === Number(highlightedProjectFlashId),
                }"
              >
                <label class="project-select-line">
                  <input
                    type="checkbox"
                    :checked="isProjectSelected(project)"
                    @change="setProjectSelected(project, $event.target.checked)"
                  />
                  <span>{{ project.name }}</span>
                  <em v-if="Number(project.id) === Number(currentProject?.id)" class="project-highlight-chip">高亮项目</em>
                </label>

                <div v-if="editingProjectId === project.id" class="project-edit-form">
                  <label>
                    项目名称
                    <input v-model="editingProjectForm.name" type="text" />
                  </label>
                  <label>
                    项目编号
                    <input v-model="editingProjectForm.code" type="text" />
                  </label>
                  <label>
                    项目说明
                    <textarea v-model="editingProjectForm.description"></textarea>
                  </label>
                  <div class="project-card-actions">
                    <button class="primary-btn small-btn" :disabled="projectEditSaving" @click="saveProjectEdit(project)">
                      {{ projectEditSaving ? '保存中…' : '保存' }}
                    </button>
                    <button class="secondary-btn small-btn" :disabled="projectEditSaving" @click="cancelEditProject">取消</button>
                  </div>
                </div>

                <template v-else>
                  <div class="project-card-main">
                    <p>编号：{{ project.code || project.project_code || '-' }}</p>
                    <p>照片：{{ projectPhotoCount(project) }} 张 ｜ 任务：{{ projectTaskCount(project) }} 个</p>
                    <p>创建时间：{{ formatDate(project.created_at) }}</p>
                    <p v-if="project.description">说明：{{ project.description }}</p>
                  </div>

                  <div class="project-card-actions">
                    <button
                      :class="project.id === currentProject?.id ? 'secondary-btn small-btn' : 'primary-btn small-btn'"
                      @click="setCurrentProject(project)"
                    >
                      {{ project.id === currentProject?.id ? '取消高亮' : '设为高亮' }}
                    </button>
                    <button class="secondary-btn small-btn" title="编辑项目名称、编号和说明" @click="startEditProject(project)">
                      编辑
                    </button>
                    <button class="light-btn small-btn" title="缩放到本项目全部点位范围" @click="zoomToProjectPoints(project)">
                      定位
                    </button>
                    <button class="danger-btn small-btn" :disabled="projectDeleteRunning" title="删除项目到回收站" @click="deleteProject(project)">
                      删除
                    </button>
                  </div>
                </template>
              </div>
            </div>
          </template>

          <template v-else-if="activeSidebarTab === 'photos'">
            <div class="card">
              <div class="upload-box photo-upload-panel">
                <div class="photo-upload-project-row">
                  <select
                    v-model="selectedPhotoProjectId"
                    class="photo-project-select-control"
                    :disabled="photoProjectOptions.length === 0"
                    :title="selectedPhotoProjectLabel"
                    @change="handlePhotoProjectChange"
                  >
                    <option v-if="photoProjectOptions.length === 0" :value="null">暂无项目，请先创建项目</option>
                    <option v-for="project in photoProjectOptions" :key="project.id" :value="project.id" :title="photoProjectOptionLabel(project)">
                      {{ photoProjectOptionLabel(project) }}
                    </option>
                  </select>
                </div>

                <div class="photo-upload-action-row">
                  <input ref="fileInputRef" type="file" multiple accept="image/*" @change="handleFileChange" />
                  <button class="photo-upload-btn" :disabled="uploading || !selectedPhotoProjectId" @click="uploadPhotos">
                    {{ uploading ? '上传中……' : '上传照片' }}
                  </button>
                </div>
              </div>

              <div class="filter-row photo-filter-row">
                <button :class="assetFilter === 'all' ? 'photo-filter-chip active' : 'photo-filter-chip'" @click="setAssetFilter('all')">
                  全部 {{ assetStats.total }}
                </button>
                <button :class="assetFilter === 'gps' ? 'photo-filter-chip active' : 'photo-filter-chip'" @click="setAssetFilter('gps')">
                  有 GPS {{ assetStats.gps }}
                </button>
                <button :class="assetFilter === 'no_gps' ? 'photo-filter-chip active' : 'photo-filter-chip'" @click="setAssetFilter('no_gps')">
                  无 GPS {{ assetStats.noGps }}
                </button>
                <button :class="assetFilter === 'processed' ? 'photo-filter-chip active' : 'photo-filter-chip'" @click="setAssetFilter('processed')">
                  已处理 {{ assetStats.processed }}
                </button>
                <button :class="assetFilter === 'pending' ? 'photo-filter-chip active' : 'photo-filter-chip'" @click="setAssetFilter('pending')">
                  未处理 {{ assetStats.pending }}
                </button>
                <label class="photo-sort-control">
                  <span>排序</span>
                  <select v-model="assetSortMode" title="照片排序">
                    <option value="shot_asc">拍摄时间：旧到新</option>
                    <option value="shot_desc">拍摄时间：新到旧</option>
                    <option value="upload_desc">上传时间：新到旧</option>
                    <option value="upload_asc">上传时间：旧到新</option>
                    <option value="filename_asc">文件名：升序</option>
                    <option value="filename_desc">文件名：降序</option>
                    <option value="gps_first">GPS：有 GPS 优先</option>
                    <option value="no_gps_first">GPS：无 GPS 优先</option>
                  </select>
                </label>
                <button class="photo-trash-toggle" type="button" title="打开照片回收站" @click="openAssetTrashDialog">
                  回收站 {{ assetTrash.length }}
                </button>
                <button class="photo-record-toggle" type="button" title="查看照片操作记录" @click="openAssetOperationLogDialog">
                  记录
                </button>
              </div>

              <div v-if="photoProjectOptions.length === 0" class="empty-box">暂无项目，请先创建项目。</div>
              <div v-else-if="!selectedPhotoProjectId" class="empty-box">请先选择项目。</div>
              <div v-else-if="filteredAssets.length === 0" class="empty-box">当前项目暂无照片。</div>

              <div v-if="selectedPhotoProjectId" class="photo-print-selection-row">
                <span>显示/打印：{{ currentPhotoPrintSelectionSummary.selected }} / {{ currentPhotoPrintSelectionSummary.total }} 张</span>
                <button class="light-btn small-btn" :disabled="currentPhotoPrintSelectionSummary.total < 1" @click="selectAllCurrentProjectPrintAssets">恢复全选</button>
              </div>

              <div
                v-for="asset in filteredAssets"
                :id="assetDomId(asset)"
                :key="asset.id"
                :class="[
                  'photo-card',
                  {
                    'photo-card-selected': isSelectedAsset(asset),
                    'photo-card-print-unselected': !isAssetPrintSelected(asset, selectedPhotoProjectId || assetProjectId(asset)),
                  },
                ]"
                :title="assetFilename(asset)"
                @click="selectSidebarAsset(asset)"
              >
                <button class="photo-thumb-button" @click.stop="selectSidebarAsset(asset)">
                  <img v-if="assetThumbUrl(asset)" :src="assetThumbUrl(asset)" :alt="assetFilename(asset)" />
                  <span v-else>无图</span>
                </button>

                <div class="photo-info">
                  <div class="photo-core-meta">
                    <span><strong>日期：</strong>{{ assetDisplayDate(asset) }}</span>
                    <span><strong>GPS：</strong>{{ gpsBriefText(asset) }}</span>
                    <span class="photo-remark-line" :title="assetRemarkText(asset)"><strong>备注：</strong>{{ assetRemarkText(asset) }}</span>
                  </div>

                  <div class="photo-card-actions">
                    <button class="primary-btn small-btn" title="查看照片预览" @click.stop="showPreview(asset)">预览</button>
                    <button class="light-btn small-btn" title="打开原始照片" @click.stop="openMedia(assetOriginalUrl(asset))">原图</button>
                    <button class="light-btn small-btn" title="在地图中定位这张照片" @click.stop="focusMapOnAsset(asset, { forceZoom: true })">定位</button>
                    <button class="light-btn small-btn" title="编辑照片备注" @click.stop="openAssetRemarkDialog(asset)">备注</button>
                    <button class="light-btn small-btn" title="移动照片到其他项目" @click.stop="openAssetMoveDialog(asset)">移动</button>
                    <button class="dark-btn small-btn" :title="isAssetExpanded(asset.id) ? '收起照片详细信息' : '查看照片详细信息'" @click.stop="toggleAssetDetail(asset.id)">
                      {{ isAssetExpanded(asset.id) ? '收起' : '详情' }}
                    </button>
                    <button class="danger-btn small-btn" title="删除照片到回收站" @click.stop="openAssetDeleteDialog(asset)">删除</button>
                    <label class="photo-print-select-toggle" title="显示/打印" @click.stop>
                      <input
                        type="checkbox"
                        :checked="isAssetPrintSelected(asset, selectedPhotoProjectId || assetProjectId(asset))"
                        @change.stop="toggleCurrentAssetPrintSelected(asset)"
                      />
                    </label>
                  </div>
                </div>

                <div v-if="isAssetExpanded(asset.id)" class="detail-box" @click.stop>
                  <p><strong>文件名：</strong>{{ assetFilename(asset) }}</p>
                  <p><strong>asset id：</strong>{{ asset.id }}</p>
                  <p><strong>项目：</strong>{{ assetProjectName(asset) }}</p>
                  <p><strong>project id：</strong>{{ asset.project_id }}</p>
                  <p class="remark-full-text"><strong>备注：</strong>{{ assetRemarkText(asset) }}</p>
                  <p><strong>拍摄时间：</strong>{{ formatDate(asset.shot_at) }}</p>
                  <p><strong>创建时间：</strong>{{ formatDate(asset.created_at) }}</p>
                  <p><strong>GPS：</strong>{{ gpsBriefText(asset) }}</p>
                  <p><strong>latitude：</strong>{{ asset.latitude ?? '-' }}</p>
                  <p><strong>longitude：</strong>{{ asset.longitude ?? '-' }}</p>
                  <p><strong>GPS 坐标：</strong>{{ assetCoordinateText(asset) }}</p>
                  <p><strong>GPS 来源：</strong>{{ gpsSourceText(asset) }}</p>
                  <p><strong>GPS 状态：</strong>{{ gpsStatusText(asset) }}</p>
                  <p><strong>gps_source：</strong>{{ asset.gps_source || '-' }}</p>
                  <p><strong>gps_status：</strong>{{ asset.gps_status || '-' }}</p>
                  <p><strong>storage_path：</strong>{{ asset.storage_path || '-' }}</p>
                  <p><strong>thumb_path：</strong>{{ asset.thumb_path || '-' }}</p>
                  <p><strong>preview_path：</strong>{{ asset.preview_path || '-' }}</p>
                  <p><strong>original_url：</strong>{{ asset.original_url || '-' }}</p>
                  <p><strong>thumb_url：</strong>{{ asset.thumb_url || '-' }}</p>
                  <p><strong>preview_url：</strong>{{ asset.preview_url || '-' }}</p>
                  <p><strong>updated_at：</strong>{{ formatDate(asset.updated_at) }}</p>
                </div>
              </div>
            </div>
          </template>

          <template v-else-if="activeSidebarTab === 'noGps'">
            <div class="card">
              <h2>无 GPS 照片</h2>
              <p class="stats-line">
                所选项目共 {{ assetStats.noGps }} 张无 GPS 照片。先选照片，再在地图上点击位置，确认后保存到数据库。
              </p>

              <div class="button-row">
                <button class="primary-btn small-btn" @click="setSidebarTab('photos'); setAssetFilter('no_gps')">在照片页筛选无 GPS</button>
                <button class="secondary-btn small-btn" :disabled="!selectedPhotoProjectId" @click="refreshPhotoAssets">刷新照片</button>
              </div>

              <div v-if="manualGpsAsset" class="manual-gps-panel">
                <div class="manual-gps-panel-header">
                  <div>
                    <h3>正在补点</h3>
                    <p>#{{ manualGpsAsset.id }} {{ assetFilename(manualGpsAsset) }}</p>
                  </div>
                  <button class="light-btn small-btn" @click="cancelManualGps()">取消</button>
                </div>

                <div class="manual-gps-body">
                  <button class="manual-gps-thumb" @click="showPreview(manualGpsAsset)">
                    <img v-if="assetThumbUrl(manualGpsAsset)" :src="assetThumbUrl(manualGpsAsset)" :alt="assetFilename(manualGpsAsset)" />
                    <span v-else>暂无缩略图</span>
                  </button>
                  <div class="manual-gps-text">
                    <p>1. 在地图上点击照片实际位置。</p>
                    <p>2. 橙色临时指针出现后，点击“保存补点”。</p>
                    <p>3. 保存后这张照片会从无 GPS 列表移到地图点位。</p>
                  </div>
                </div>

                <div class="manual-gps-coordinate-grid">
                  <div>
                    <span>纬度 latitude</span>
                    <strong>{{ manualGpsDraft ? manualGpsDraft.latitude.toFixed(6) : '-' }}</strong>
                  </div>
                  <div>
                    <span>经度 longitude</span>
                    <strong>{{ manualGpsDraft ? manualGpsDraft.longitude.toFixed(6) : '-' }}</strong>
                  </div>
                </div>

                <div class="button-row">
                  <button class="light-btn small-btn" @click="useMapCenterForManualGps">取地图中心</button>
                  <button class="primary-btn small-btn" :disabled="manualGpsSaving || !manualGpsDraft" @click="saveManualGps">
                    {{ manualGpsSaving ? '保存中……' : '保存补点' }}
                  </button>
                </div>

                <div class="message-box">{{ manualGpsMessage }}</div>
              </div>

              <div v-if="photoProjectOptions.length === 0" class="empty-box">暂无项目，请先创建项目。</div>
              <div v-else-if="!selectedPhotoProjectId" class="empty-box">请先在照片页选择项目。</div>
              <div v-else-if="noGpsAssets.length === 0" class="empty-box">当前项目没有无 GPS 照片。</div>

              <div v-for="asset in noGpsAssets" :key="`nogps-${asset.id}`" class="sidebar-mini-photo">
                <button class="sidebar-mini-thumb" @click="showPreview(asset)">
                  <img v-if="assetThumbUrl(asset)" :src="assetThumbUrl(asset)" :alt="assetFilename(asset)" />
                  <span v-else>暂无缩略图</span>
                </button>
                <div class="sidebar-mini-info">
                  <strong>#{{ asset.id }} {{ assetFilename(asset) }}</strong>
                  <span>拍摄：{{ formatDate(asset.shot_at) }}</span>
                  <span>状态：{{ assetStatusText(asset) }}</span>
                  <div class="button-row sidebar-mini-actions">
                    <button class="primary-btn small-btn" @click="showPreview(asset)">预览</button>
                    <button :class="manualGpsAsset?.id === asset.id ? 'primary-btn small-btn' : 'light-btn small-btn'" @click="startManualGps(asset)">{{ manualGpsAsset?.id === asset.id ? '正在补点' : '补点' }}</button>
                  </div>
                </div>
              </div>
            </div>
          </template>

          <template v-else-if="activeSidebarTab === 'points'">
            <div class="card">
              <h2>地图点位</h2>
              <div class="sidebar-stat-grid">
                <div class="sidebar-stat-card">
                  <span>有效 GPS</span>
                  <strong>{{ mapPointStats.valid }}</strong>
                </div>
                <div class="sidebar-stat-card">
                  <span>无效/缺失</span>
                  <strong>{{ mapPointStats.invalid }}</strong>
                </div>
                <div class="sidebar-stat-card">
                  <span>聚合组</span>
                  <strong>{{ visibleClusterStats.clusterGroups }}</strong>
                </div>
                <div class="sidebar-stat-card">
                  <span>重合组</span>
                  <strong>{{ mapGroupStats.overlapGroups }}</strong>
                </div>
              </div>

              <div class="message-box">{{ mapAssetsMessage }}</div>

              <div class="button-row">
                <button class="primary-btn small-btn" :disabled="mapAssetsLoading || selectedProjectCount === 0" @click="loadMapAssets(null, { fit: true })">
                  {{ mapAssetsLoading ? '刷新中……' : '刷新并缩放到点位' }}
                </button>
                <button class="light-btn small-btn" :disabled="gpsAssets.length === 0" @click="setSidebarTab('photos'); setAssetFilter('gps')">查看 GPS 照片</button>
              </div>

              <p class="sidebar-help-text">
                地图上继续使用右侧工具栏和动态聚合点位；这个标签只做点位统计和快速入口。
              </p>
            </div>
          </template>

          <template v-else-if="activeSidebarTab === 'tasks'">
            <div class="card">
              <div class="section-title-row">
                <div>
                  <h2>任务状态中心</h2>
                  <p>查看照片上传后的 worker 后台处理任务，便于确认缩略图、预览图、EXIF/GPS 是否处理完成。</p>
                </div>

                <button class="light-btn small-btn" @click="refreshAllTaskData">手动刷新</button>
              </div>

              <div class="task-summary-grid">
                <button class="summary-card" @click="setTaskStatusFilter('all')">
                  <span>全部</span>
                  <strong>{{ taskStats.total }}</strong>
                </button>
                <button class="summary-card" @click="setTaskStatusFilter('pending')">
                  <span>等待中</span>
                  <strong>{{ taskStats.pending }}</strong>
                </button>
                <button class="summary-card warning" @click="setTaskStatusFilter('processing')">
                  <span>处理中</span>
                  <strong>{{ taskStats.processing }}</strong>
                </button>
                <button class="summary-card success" @click="setTaskStatusFilter('done')">
                  <span>已完成</span>
                  <strong>{{ taskStats.done }}</strong>
                </button>
                <button class="summary-card danger" @click="setTaskStatusFilter('failed')">
                  <span>失败</span>
                  <strong>{{ taskStats.failed }}</strong>
                </button>
              </div>

              <div class="filter-row">
                <button :class="taskScope === 'current' ? 'active-filter' : 'filter-btn'" @click="setTaskScope('current')">
                  当前项目
                </button>
                <button :class="taskScope === 'all' ? 'active-filter' : 'filter-btn'" @click="setTaskScope('all')">
                  全部项目
                </button>
              </div>

              <div class="filter-row">
                <button :class="taskStatusFilter === 'all' ? 'active-filter' : 'filter-btn'" @click="setTaskStatusFilter('all')">
                  全部
                </button>
                <button :class="taskStatusFilter === 'pending' ? 'active-filter' : 'filter-btn'" @click="setTaskStatusFilter('pending')">
                  等待中
                </button>
                <button :class="taskStatusFilter === 'processing' ? 'active-filter' : 'filter-btn'" @click="setTaskStatusFilter('processing')">
                  处理中
                </button>
                <button :class="taskStatusFilter === 'done' ? 'active-filter' : 'filter-btn'" @click="setTaskStatusFilter('done')">
                  已完成
                </button>
                <button :class="taskStatusFilter === 'failed' ? 'active-filter' : 'filter-btn'" @click="setTaskStatusFilter('failed')">
                  失败
                </button>
              </div>

              <div class="button-row">
                <button class="primary-btn" @click="refreshAllTaskData">刷新任务状态</button>
              </div>

              <div class="message-box">{{ taskMessage }}</div>

              <div class="task-tracking-message">
                <strong>智能轮询：</strong>{{ smartPollingRunning ? '运行中' : '空闲' }}
                <span v-if="smartPollingLastRefresh">；最近刷新：{{ smartPollingLastRefresh }}</span>
                <br />
                {{ smartPollingMessage }}
              </div>

              <div v-if="trackedTaskMessage" class="task-tracking-message">
                {{ trackedTaskMessage }}
              </div>

              <div v-if="trackedTask" class="task-tracking-box">
                <div>
                  <strong>当前追踪任务：</strong>
                  #{{ trackedTask.id }} / {{ taskStatusName(trackedTask.status) }} / {{ trackedTask.progress ?? 0 }}%
                </div>

                <div v-if="taskFilename(trackedTask)">
                  <strong>文件：</strong>
                  {{ taskFilename(trackedTask) }}
                </div>

                <div v-if="shouldShowTaskError(trackedTask)" class="task-error-message">
                  <strong>错误：</strong>
                  {{ taskErrorText(trackedTask) }}
                </div>
              </div>

              <div v-if="failedTasks.length > 0" class="failed-task-summary">
                <h3>发现失败任务：{{ failedTasks.length }} 条</h3>
                <p>以下任务需要优先排查。可以点击“失败”筛选按钮，只查看失败任务。</p>
                <ul>
                  <li v-for="task in failedTasks" :key="`failed-${task.id}`">
                    <strong>#{{ task.id }}</strong>
                    {{ taskFileDisplay(task) }}：{{ taskErrorText(task) }}
                  </li>
                </ul>
              </div>

              <div v-if="taskScope === 'current' && !currentProject" class="empty-box">
                当前范围为“当前项目”，请先选择一个项目；或者切换到“全部项目”。
              </div>

              <div
                v-for="task in tasks"
                :key="task.id"
                class="task-card"
                :class="{ 'task-card-failed': shouldShowTaskError(task) }"
              >
                <div class="task-card-header">
                  <h3>#{{ task.id }} {{ taskFilename(task) }}</h3>
                  <span :class="['badge', taskStatusClass(task.status)]">
                    {{ taskStatusName(task.status) }}
                  </span>
                </div>

                <div class="progress-row">
                  <div class="progress-bar">
                    <div class="progress-fill" :style="{ width: `${task.progress ?? 0}%` }"></div>
                  </div>
                  <span>{{ task.progress ?? 0 }}%</span>
                </div>

                <div class="task-meta-grid">
                  <p><strong>类型：</strong>{{ task.type || '-' }}</p>
                  <p><strong>项目 ID：</strong>{{ taskProjectId(task) }}</p>
                  <p><strong>照片 ID：</strong>{{ taskAssetId(task) }}</p>
                  <p><strong>创建时间：</strong>{{ formatDate(task.created_at) }}</p>
                  <p><strong>完成时间：</strong>{{ formatDate(task.finished_at) }}</p>
                  <p><strong>celery_task_id：</strong>{{ task.celery_task_id || '-' }}</p>
                </div>

                <div v-if="shouldShowTaskError(task)" class="task-error-panel">
                  <div class="task-error-title">
                    <strong>任务失败 / 异常信息</strong>
                  </div>
                  <p><strong>文件：</strong>{{ taskFileDisplay(task) }}</p>
                  <p><strong>项目 ID：</strong>{{ taskProjectId(task) }}</p>
                  <p><strong>照片 ID：</strong>{{ taskAssetId(task) }}</p>
                  <p><strong>错误原因：</strong>{{ taskErrorText(task) }}</p>
                  <p><strong>建议处理：</strong>{{ taskFailureAdvice(task) }}</p>
                </div>

                <button class="dark-btn small-btn" @click="toggleAssetDetail(`task-${task.id}`)">
                  {{ isAssetExpanded(`task-${task.id}`) ? '收起详情' : '展开详情' }}
                </button>

                <div v-if="isAssetExpanded(`task-${task.id}`)" class="detail-box">
                  <p><strong>payload_json：</strong></p>
                  <pre>{{ safeJson(task.payload_json) }}</pre>

                  <p><strong>result_json：</strong></p>
                  <pre>{{ safeJson(task.result_json) }}</pre>
                </div>
              </div>
            </div>
          </template>

          <template v-else-if="activeSidebarTab === 'export'">
            <div class="card">
              <div class="print-panel-card">
                <div class="export-quick-actions">
                  <button class="primary-btn" :disabled="printMapPreviewLoading" @click="openPrintMapPreview">{{ printMapPreviewLoading ? '生成中...' : '打印底图' }}</button>
                  <button class="light-btn" @click="openPrintPhotoListPreview">打印照片</button>
                </div>

                <div class="print-options-box">
                  <h4>地图打印参数</h4>
                  <div class="print-options-grid">
                    <label class="print-option-row">
                      <span>纸张大小</span>
                      <select v-model="printMapOptions.paperSize">
                        <option value="A4">A4</option>
                        <option value="A3">A3</option>
                      </select>
                    </label>
                    <label class="print-option-row">
                      <span>打印方向</span>
                      <select v-model="printMapOptions.orientation">
                        <option value="landscape">横向</option>
                        <option value="portrait">纵向</option>
                      </select>
                    </label>
                    <label class="print-option-row">
                      <span>地图清晰度</span>
                      <select v-model.number="printMapOptions.renderScale">
                        <option v-for="option in printMapScaleOptions" :key="option.value" :value="option.value">
                          {{ option.name }}
                        </option>
                      </select>
                    </label>
                    <label class="print-option-row">
                      <span>打印范围</span>
                      <select v-model="printMapOptions.range">
                        <option v-for="option in printMapRangeOptions" :key="option.value" :value="option.value">
                          {{ option.name }}
                        </option>
                      </select>
                    </label>
                  </div>
                  <div class="print-checkbox-grid">
                    <label><input v-model="printMapOptions.showTitle" type="checkbox"> 显示标题</label>
                    <label><input v-model="printMapOptions.showScale" type="checkbox"> 显示比例尺</label>
                    <label><input v-model="printMapOptions.showNorth" type="checkbox"> 显示指北针</label>
                    <label><input v-model="printMapOptions.showPointNumber" type="checkbox"> 显示点位编号</label>
                  </div>
                  <p class="print-option-summary">当前设置：{{ printMapCompactOptionText }}</p>
                </div>

                <div class="print-options-box compact">
                  <h4>照片清单参数</h4>
                  <div class="print-options-grid">
                    <label class="print-option-row">
                      <span>纸张大小</span>
                      <select v-model="printPhotoOptions.paperSize">
                        <option value="A4">A4</option>
                        <option value="A3">A3</option>
                      </select>
                    </label>
                    <label class="print-option-row">
                      <span>打印方向</span>
                      <select v-model="printPhotoOptions.orientation">
                        <option value="landscape">横向</option>
                        <option value="portrait">纵向</option>
                      </select>
                    </label>
                    <label class="print-option-row">
                      <span>照片版式</span>
                      <select v-model="printPhotoOptions.layout">
                        <option v-for="option in printPhotoLayoutOptions" :key="option.value" :value="option.value">{{ option.name }}</option>
                      </select>
                    </label>
                  </div>
                  <div class="print-checkbox-grid two-col">
                    <label><input v-model="printPhotoOptions.includeInfo" type="checkbox"> 显示照片信息</label>
                    <label><input v-model="printPhotoOptions.includePageNo" type="checkbox"> 显示页码</label>
                  </div>
                  <p class="print-option-summary">当前照片参数：{{ printPhotoOptionText }}</p>
                </div>
              </div>

              <div class="sidebar-action-list">
                <button class="primary-btn" @click="navigateTo('/diagnostics')">打开系统检测</button>
              </div>

              <div class="export-panel-section">
                <h3>QGIS 数据导出</h3>
                <div class="sidebar-action-list">
                  <button class="light-btn" :disabled="!currentProjectId || exportRunning || mapPointStats.valid < 1" @click="downloadCurrentProjectCsv">{{ exportRunning ? '导出中……' : '导出 CSV 点位表' }}</button>
                  <button class="light-btn" :disabled="!currentProjectId || exportRunning || mapPointStats.valid < 1" @click="downloadCurrentProjectGeoJson">{{ exportRunning ? '导出中……' : '导出 GeoJSON / QGIS 图层' }}</button>
                  <button class="light-btn" :disabled="!currentProjectId || exportRunning" @click="downloadCurrentProjectQgisStyle">{{ exportRunning ? '导出中……' : '导出 QGIS 样式 QML' }}</button>
                  <button class="light-btn" :disabled="!currentProjectId || exportRunning" @click="downloadCurrentProjectQgisReadme">{{ exportRunning ? '导出中……' : '导出 QGIS 使用说明 TXT' }}</button>
                  <button class="primary-btn" :disabled="!currentProjectId || exportRunning || mapPointStats.valid < 1" @click="downloadCurrentProjectQgisPackage">{{ exportRunning ? '打包中……' : '一键导出 QGIS 资料包 ZIP' }}</button>
                </div>
              </div>
            </div>
          </template>
        </div>

        <div
          class="sidebar-resize-handle"
          role="separator"
          aria-label="拖动调整侧边栏宽度"
          aria-orientation="vertical"
          @pointerdown="startSidebarResize"
        ></div>
      </section>

      <section class="right-panel" :style="rightPanelStyle">
        <div class="map-card">
          <div class="map-shell">
            <div class="osm-map-toolbar" aria-label="地图工具栏">
              <button aria-label="放大" data-tooltip="放大" @click="zoomMapIn">＋</button>
              <button aria-label="缩小" data-tooltip="缩小" @click="zoomMapOut">－</button>
              <button aria-label="我的位置" data-tooltip="我的位置" @click="locateCurrentPosition">⌖</button>
              <button aria-label="刷新点位" data-tooltip="刷新点位" :disabled="mapAssetsLoading || selectedProjectCount === 0" @click="loadMapAssets(null, { fit: true })">
                {{ mapAssetsLoading ? '…' : '↻' }}
              </button>
              <button aria-label="图层" data-tooltip="图层" @click="toggleMapPanel('layers')">▰</button>
              <button aria-label="图例" data-tooltip="图例" @click="toggleMapPanel('legend')">i</button>
              <button aria-label="分享" data-tooltip="分享" @click="toggleMapPanel('share')">↗</button>
              <button aria-label="现场注记" data-tooltip="现场注记" @click="toggleMapPanel('note')">☰</button>
              <button aria-label="地图帮助" data-tooltip="地图帮助" @click="toggleMapPanel('help')">?</button>
            </div>

            <div v-if="mapUiPanel" class="osm-side-drawer">
              <div class="osm-side-drawer-header">
                <h3 v-if="mapUiPanel === 'layers'">地图图层</h3>
                <h3 v-else-if="mapUiPanel === 'legend'">图例</h3>
                <h3 v-else-if="mapUiPanel === 'share'">分享</h3>
                <h3 v-else-if="mapUiPanel === 'note'">现场注记</h3>
                <h3 v-else-if="mapUiPanel === 'help'">地图帮助</h3>
                <h3 v-else>提示</h3>
                <button @click="closeMapPanel">×</button>
              </div>

              <div v-if="mapUiPanel === 'layers'" class="osm-panel-body">
                <p v-if="maplibreErrorMessage" class="maplibre-layer-error">
                  {{ maplibreErrorMessage }}
                </p>
                <button
                  v-for="item in basemapOptions"
                  :key="item.key"
                  :class="['osm-layer-option', { active: activeBasemap === item.key }]"
                  :title="item.note"
                  @click="setBasemap(item.key)"
                >
                  <strong>
                    {{ item.name }}
                    <em v-if="activeBasemap === item.key">当前使用</em>
                  </strong>
                  <span>{{ item.note }}</span>
                </button>
              </div>

              <div v-else-if="mapUiPanel === 'legend'" class="osm-panel-body legend-list">
                <section class="map-marker-label-settings" aria-label="点位标签设置">
                  <div class="map-marker-label-heading">
                    <strong>点位标签</strong>
                    <span>控制地图点位旁边显示的文字</span>
                  </div>
                  <label class="map-marker-label-toggle">
                    <input v-model="markerLabelOptions.enabled" type="checkbox" />
                    <span>显示点位标签</span>
                  </label>
                  <label class="map-marker-label-row">
                    <span>标签内容</span>
                    <select v-model="markerLabelOptions.mode">
                      <option
                        v-for="option in markerLabelModeOptions"
                        :key="option.value"
                        :value="option.value"
                      >
                        {{ option.label }}
                      </option>
                    </select>
                  </label>
                  <label class="map-marker-label-row">
                    <span>标签位置</span>
                    <select v-model="markerLabelOptions.position">
                      <option
                        v-for="option in markerLabelPositionOptions"
                        :key="option.value"
                        :value="option.value"
                      >
                        {{ option.label }}
                      </option>
                    </select>
                  </label>
                  <label class="map-marker-label-row">
                    <span>标签大小</span>
                    <select v-model="markerLabelOptions.size">
                      <option
                        v-for="option in markerLabelSizeOptions"
                        :key="option.value"
                        :value="option.value"
                      >
                        {{ option.label }}
                      </option>
                    </select>
                  </label>
                  <label class="map-marker-label-toggle">
                    <input v-model="markerLabelOptions.background" type="checkbox" />
                    <span>显示浅色背景</span>
                  </label>
                </section>
                <section class="map-marker-cluster-settings" aria-label="点位聚合设置">
                  <div class="map-marker-label-heading">
                    <strong>点位聚合</strong>
                    <span>按实际距离自动合并接近的照片点位</span>
                  </div>
                  <label class="map-marker-label-toggle">
                    <input v-model="markerClusterOptions.enabled" type="checkbox" />
                    <span>{{ markerClusterOptions.enabled ? '开启自动聚合' : '关闭自动聚合' }}</span>
                  </label>
                  <label class="map-marker-label-row">
                    <span>聚合距离</span>
                    <select v-model.number="markerClusterOptions.radiusMeters" :disabled="!markerClusterOptions.enabled">
                      <option
                        v-for="option in markerClusterRadiusOptions"
                        :key="option.value"
                        :value="option.value"
                      >
                        {{ option.label }}
                      </option>
                    </select>
                  </label>
                  <p class="panel-muted">当前聚合：{{ markerClusterStatusText }}</p>
                </section>
                <section class="map-marker-line-settings" aria-label="点位标签连线设置">
                  <div class="map-marker-label-heading">
                    <strong>点位标签连线</strong>
                    <span>连接照片点位和旁边的文字标签</span>
                  </div>
                  <label class="map-marker-label-toggle">
                    <input v-model="markerLabelLineOptions.enabled" type="checkbox" />
                    <span>显示标签连接线</span>
                  </label>
                  <label class="map-marker-label-row">
                    <span>线段长度</span>
                    <select v-model.number="markerLabelLineOptions.lengthPx">
                      <option
                        v-for="option in markerLabelLineLengthOptions"
                        :key="option.value"
                        :value="option.value"
                      >
                        {{ option.label }}
                      </option>
                    </select>
                  </label>
                  <label class="map-marker-label-row">
                    <span>线段粗细</span>
                    <select v-model.number="markerLabelLineOptions.widthPx">
                      <option
                        v-for="option in markerLabelLineWidthOptions"
                        :key="option.value"
                        :value="option.value"
                      >
                        {{ option.label }}
                      </option>
                    </select>
                  </label>
                  <label class="map-marker-label-row">
                    <span>线段形状</span>
                    <select v-model="markerLabelLineOptions.shape">
                      <option
                        v-for="option in markerLabelLineShapeOptions"
                        :key="option.value"
                        :value="option.value"
                      >
                        {{ option.label }}
                      </option>
                    </select>
                  </label>
                  <label class="map-marker-label-row">
                    <span>线段样式</span>
                    <select v-model="markerLabelLineOptions.strokeStyle">
                      <option
                        v-for="option in markerLabelLineStrokeOptions"
                        :key="option.value"
                        :value="option.value"
                      >
                        {{ option.label }}
                      </option>
                    </select>
                  </label>
                  <p class="panel-muted">当前连线：{{ markerLabelLineStatusText }}</p>
                </section>
                <section class="map-marker-avoidance-settings" aria-label="点位标签自动避让设置">
                  <div class="map-marker-label-heading">
                    <strong>标签自动避让</strong>
                    <span>点位密集时自动错开文字标签，减少重叠。</span>
                  </div>
                  <label class="map-marker-label-toggle">
                    <input v-model="markerLabelAvoidanceOptions.enabled" type="checkbox" />
                    <span>开启标签自动避让</span>
                  </label>
                  <label class="map-marker-label-row">
                    <span>避让模式</span>
                    <select v-model="markerLabelAvoidanceOptions.mode" :disabled="!markerLabelAvoidanceOptions.enabled">
                      <option
                        v-for="option in markerLabelAvoidanceModeOptions"
                        :key="option.value"
                        :value="option.value"
                      >
                        {{ option.label }}
                      </option>
                    </select>
                  </label>
                  <label class="map-marker-label-row">
                    <span>避让强度</span>
                    <select v-model="markerLabelAvoidanceOptions.strength" :disabled="!markerLabelAvoidanceOptions.enabled">
                      <option
                        v-for="option in markerLabelAvoidanceStrengthOptions"
                        :key="option.value"
                        :value="option.value"
                      >
                        {{ option.label }}
                      </option>
                    </select>
                  </label>
                  <label class="map-marker-label-row">
                    <span>标签间距</span>
                    <select v-model.number="markerLabelAvoidanceOptions.spacingPx" :disabled="!markerLabelAvoidanceOptions.enabled">
                      <option
                        v-for="option in markerLabelAvoidanceSpacingOptions"
                        :key="option.value"
                        :value="option.value"
                      >
                        {{ option.label }}
                      </option>
                    </select>
                  </label>
                  <label class="map-marker-label-row">
                    <span>最大偏移</span>
                    <select v-model.number="markerLabelAvoidanceOptions.maxOffsetPx" :disabled="!markerLabelAvoidanceOptions.enabled">
                      <option
                        v-for="option in markerLabelAvoidanceMaxOffsetOptions"
                        :key="option.value"
                        :value="option.value"
                      >
                        {{ option.label }}
                      </option>
                    </select>
                  </label>
                  <p class="panel-muted">当前避让：{{ markerLabelAvoidanceStatusText }}</p>
                </section>
                <section class="map-marker-manual-settings" aria-label="标签手动调整设置">
                  <div class="map-marker-label-heading">
                    <strong>标签手动调整</strong>
                    <span>拖动单个文字标签后，将相对点位的偏移保存到本机浏览器。</span>
                  </div>
                  <label class="map-marker-label-toggle">
                    <input v-model="markerLabelManualOptions.enabled" type="checkbox" />
                    <span>启用标签拖拽调整</span>
                  </label>
                  <div class="map-marker-manual-actions">
                    <button type="button" class="light-btn small-btn" @click="clearVisibleMarkerLabelManualOffsets">
                      恢复当前视图标签自动位置
                    </button>
                    <button type="button" class="light-btn danger-text-btn small-btn" @click="clearAllMarkerLabelManualOffsets">
                      恢复全部标签自动位置
                    </button>
                  </div>
                  <p class="panel-muted">{{ markerLabelManualStatusText }}</p>
                </section>
                <section class="map-marker-style-settings" aria-label="点位样式设置">
                  <div class="map-marker-label-heading">
                    <strong>点位样式</strong>
                    <span>控制地图上照片点位的显示形态</span>
                  </div>
                  <label class="map-marker-label-row">
                    <span>显示形态</span>
                    <select v-model="pointMarkerStyle">
                      <option
                        v-for="option in pointMarkerStyleOptions"
                        :key="option.value"
                        :value="option.value"
                      >
                        {{ option.label }}
                      </option>
                    </select>
                  </label>
                  <p class="panel-muted">当前样式：{{ pointMarkerStyleText }}</p>
                </section>
                <p class="panel-muted">后续版本可继续增加道路、管网、井盖、施工范围等图层图例。</p>
                <section class="map-point-numbering-settings" aria-label="点位编号设置">
                  <div class="map-marker-label-heading">
                    <strong>点位编号设置</strong>
                    <span>方向自动编号会保存到本机浏览器，并用于地图标签显示。</span>
                  </div>

                  <label class="map-marker-label-row">
                    <span>当前项目</span>
                    <select
                      :value="projectNumberingSelectedProjectId || ''"
                      :disabled="projectNumberingProjectOptions.length === 0"
                      @change="changeProjectNumberingProject($event.target.value)"
                    >
                      <option v-if="projectNumberingProjectOptions.length === 0" value="">暂无项目</option>
                      <option
                        v-for="project in projectNumberingProjectOptions"
                        :key="project.id"
                        :value="project.id"
                      >
                        {{ photoProjectOptionLabel(project) }}
                      </option>
                    </select>
                  </label>

                  <div class="map-point-numbering-status">
                    <p><strong>照片数量：</strong>{{ projectNumberingPhotoCountText }}</p>
                    <p><strong>有 GPS：</strong>{{ projectNumberingGpsCountText }}</p>
                    <p><strong>当前编号模式：</strong>{{ projectNumberingCurrentModeText }}</p>
                  </div>

                  <div class="map-point-numbering-mode-list">
                    <label
                      v-for="option in projectNumberingModeOptions"
                      :key="option.value"
                    >
                      <input
                        v-model="projectNumberingDraft.mode"
                        type="radio"
                        :value="option.value"
                        :disabled="!projectNumberingProject"
                      />
                      <span>{{ option.label }}</span>
                    </label>
                  </div>

                  <p v-if="projectNumberingDraft.mode === 'keep'" class="panel-muted">保持当前编号：不重新排序，沿用当前系统已有编号。</p>
                  <p v-else-if="projectNumberingDraft.mode === 'direction'" class="panel-muted">方向自动编号：按当前项目有 GPS 的照片坐标排序，应用后更新地图标签编号。</p>
                  <p v-else-if="projectNumberingDraft.mode === 'manual'" class="panel-muted">手工点击编号：进入后按顺序点击当前项目点位，应用后保存为本机显示编号。</p>
                  <p v-else class="panel-muted">沿道路方向编号：选择起点和终点后，按起点到终点的直线方向投影排序编号。</p>

                  <label class="map-marker-label-row">
                    <span>排序方向</span>
                    <select
                      v-model="projectNumberingDraft.direction"
                      :disabled="!projectNumberingProject || projectNumberingDraft.mode !== 'direction'"
                    >
                      <option
                        v-for="option in projectNumberingDirectionOptions"
                        :key="option.value"
                        :value="option.value"
                      >
                        {{ option.label }}
                      </option>
                    </select>
                  </label>

                  <div class="map-point-numbering-format">
                    <label class="map-marker-label-row">
                      <span>起始编号</span>
                      <input
                        v-model.number="projectNumberingDraft.startNumber"
                        type="number"
                        min="1"
                        step="1"
                        :disabled="!projectNumberingProject"
                      />
                    </label>
                    <label class="map-marker-label-row">
                      <span>编号位数</span>
                      <select v-model.number="projectNumberingDraft.digits" :disabled="!projectNumberingProject">
                        <option
                          v-for="digits in projectNumberingDigitOptions"
                          :key="digits"
                          :value="digits"
                        >
                          {{ digits }} 位
                        </option>
                      </select>
                    </label>
                    <p class="map-point-numbering-example">编号示例：{{ projectNumberingExampleNumbers }}</p>
                  </div>

                  <div v-if="projectNumberingDraft.mode === 'manual'" class="map-point-numbering-placeholder">
                    <p>手工点击编号：按想要的顺序点击当前项目地图点位，生成 {{ projectNumberingExampleNumbers }}。</p>
                    <p class="map-point-numbering-manual-status">
                      {{ projectNumberingManualProgressText }}
                      <span v-if="projectNumberingManualActive"> / 手工编号中</span>
                    </p>
                    <div class="map-point-numbering-actions">
                      <button
                        type="button"
                        class="primary-btn small-btn"
                        :disabled="!projectNumberingProject || projectNumberingManualActive"
                        @click="startProjectNumberingManualSession"
                      >
                        开始手工编号
                      </button>
                      <button
                        type="button"
                        class="light-btn small-btn"
                        :disabled="!projectNumberingManualActive || projectNumberingManualOrder.length === 0"
                        @click="undoLastProjectNumberingManualPoint"
                      >
                        撤销上一个
                      </button>
                      <button
                        type="button"
                        class="light-btn danger-text-btn small-btn"
                        :disabled="!projectNumberingManualActive || projectNumberingManualOrder.length === 0"
                        @click="clearProjectNumberingManualSessionOrder"
                      >
                        全部清空
                      </button>
                      <button
                        type="button"
                        class="light-btn small-btn"
                        :disabled="!projectNumberingManualActive"
                        @click="exitProjectNumberingManualSession"
                      >
                        退出手工编号
                      </button>
                    </div>
                  </div>

                  <div v-if="projectNumberingDraft.mode === 'road'" class="map-point-numbering-placeholder">
                    <p>沿道路方向编号：选择当前项目中的起点和终点，系统按起点到终点方向对 GPS 点位排序。</p>
                    <p class="map-point-numbering-road-status">{{ projectNumberingRoadStatusText }}</p>
                    <div class="map-point-numbering-road-points">
                      <span><strong>起点：</strong>{{ projectNumberingRoadStartText }}</span>
                      <span><strong>拐点：</strong>{{ projectNumberingRoadWaypointCountText }}</span>
                      <span><strong>终点：</strong>{{ projectNumberingRoadEndText }}</span>
                      <span class="map-point-numbering-road-path" :title="projectNumberingRoadPathText">
                        <strong>当前路径：</strong>{{ projectNumberingRoadPathText }}
                      </span>
                    </div>
                    <div class="map-point-numbering-actions">
                      <button
                        type="button"
                        class="light-btn small-btn"
                        :disabled="!projectNumberingProject"
                        @click="startProjectNumberingRoadPick('start')"
                      >
                        {{ projectNumberingRoadPickMode === 'start' ? '正在选择起点' : '选择起点' }}
                      </button>
                      <button
                        type="button"
                        class="light-btn small-btn"
                        :disabled="!projectNumberingProject"
                        @click="startProjectNumberingRoadPick('waypoint')"
                      >
                        {{ projectNumberingRoadPickMode === 'waypoint' ? '正在添加拐点' : '添加拐点' }}
                      </button>
                      <button
                        type="button"
                        class="light-btn small-btn"
                        :disabled="!projectNumberingProject || normalizeProjectNumberingWaypoints(projectNumberingDraft.roadWaypoints).length === 0"
                        @click="undoProjectNumberingRoadWaypoint"
                      >
                        撤销拐点
                      </button>
                      <button
                        type="button"
                        class="light-btn small-btn"
                        :disabled="!projectNumberingProject"
                        @click="startProjectNumberingRoadPick('end')"
                      >
                        {{ projectNumberingRoadPickMode === 'end' ? '正在选择终点' : '选择终点' }}
                      </button>
                      <button
                        type="button"
                        class="light-btn small-btn"
                        :disabled="!projectNumberingProject || (!projectNumberingDraft.roadStartId && !projectNumberingDraft.roadEndId && normalizeProjectNumberingWaypoints(projectNumberingDraft.roadWaypoints).length === 0)"
                        @click="clearProjectNumberingRoadSelection"
                      >
                        清除路径
                      </button>
                    </div>
                  </div>

                  <div class="map-point-numbering-actions">
                    <button
                      type="button"
                      class="primary-btn small-btn"
                      :disabled="!projectNumberingProject"
                      @click="saveProjectNumberingDraft"
                    >
                      应用编号
                    </button>
                    <button
                      type="button"
                      class="light-btn danger-text-btn small-btn"
                      :disabled="!projectNumberingProject"
                      @click="resetCurrentProjectNumberingDraft"
                    >
                      恢复当前项目原始编号
                    </button>
                  </div>
                  <div v-if="projectNumberingManualConfirmPending" class="map-point-numbering-confirm">
                    <p>{{ projectNumberingMessage }}</p>
                    <div class="map-point-numbering-actions">
                      <button type="button" class="primary-btn small-btn" @click="confirmPartialManualProjectNumbering">
                        继续应用
                      </button>
                      <button type="button" class="light-btn small-btn" @click="returnToProjectNumberingManualSession">
                        返回继续编号
                      </button>
                    </div>
                  </div>
                  <p v-if="projectNumberingMessage" class="map-point-numbering-message">{{ projectNumberingMessage }}</p>
                </section>
              </div>

              <div v-else-if="mapUiPanel === 'share'" class="osm-panel-body">
                <p>分享入口暂未接入。</p>
                <input class="osm-share-input" :value="currentPageUrl" readonly />
                <p class="panel-muted">后续版本可生成项目地图链接、图片导出、PDF 打印入口。</p>
              </div>

              <div v-else-if="mapUiPanel === 'note'" class="osm-panel-body">
                <p>现场注记入口暂未接入。</p>
                <textarea class="osm-note-input" placeholder="后续版本可在这里记录地图问题、照片说明或现场备注。"></textarea>
                <button class="primary-btn small-btn" @click="showPlaceholderMessage('注记保存功能将在后续版本接入数据库。')">添加注记</button>
              </div>

              <div v-else-if="mapUiPanel === 'help'" class="osm-panel-body">
                <p>地图对象查询暂未接入。</p>
                <p class="panel-muted">后续版本点击地图对象时，可显示照片、道路、井盖、施工范围等属性。</p>
              </div>

              <div v-else class="osm-panel-body">
                <p>{{ mapUiMessage }}</p>
              </div>
            </div>

            <div
              ref="maplibreTarget"
              :class="['maplibre-basemap', { active: isVectorBasemapActive }]"
              aria-hidden="true"
            ></div>
            <div
              ref="mapTarget"
              :class="['map-container', { 'vector-basemap-active': isVectorBasemapActive }]"
            ></div>
          </div>
        </div>
      </section>
    </main>

    <main v-else class="diagnostics-main">
      <section class="diagnostics-card">
        <div class="diagnostics-header">
          <div>
            <p class="diagnostics-kicker">V0.3.20 打印地图预览窗口版</p>
            <h2>系统检测中心</h2>
            <p>
              这里专门用于开发和部署排错，集中检测 API、数据库、项目、任务、照片接口等基础连通性。
            </p>
          </div>

          <div class="diagnostics-actions">
            <button class="primary-btn" :disabled="diagnosticsRunning" @click="runDiagnostics">
              {{ diagnosticsRunning ? '检测中……' : '一键检测' }}
            </button>
            <button class="secondary-btn" @click="navigateTo('/')">返回首页</button>
          </div>
        </div>

        <div class="diagnostics-info-row">
          <div class="diagnostics-message">
            <strong>检测结果：</strong>{{ diagnosticsMessage }}
          </div>
          <div v-if="diagnosticsLastRun" class="diagnostics-time">
            最近检测：{{ diagnosticsLastRun }}
          </div>
        </div>

        <div v-if="diagnosticsResults.length === 0" class="empty-box">
          尚未执行检测。点击“一键检测”后，会依次检查后端 API 和关键业务接口。
        </div>

        <div v-else class="diagnostics-list">
          <div
            v-for="item in diagnosticsResults"
            :key="item.id"
            class="diagnostic-item"
            :class="diagnosticBadgeClass(item.status)"
          >
            <div class="diagnostic-main">
              <div>
                <h3>{{ item.name }}</h3>
                <p>{{ item.description }}</p>
              </div>
              <span class="diagnostic-badge">{{ item.statusText }}</span>
            </div>

            <div class="diagnostic-meta">
              <span><strong>接口：</strong>{{ item.path }}</span>
              <span><strong>耗时：</strong>{{ item.durationMs }} ms</span>
            </div>

            <div class="diagnostic-detail">
              {{ item.detail }}
            </div>

            <details v-if="item.payload" class="diagnostic-payload">
              <summary>查看返回内容</summary>
              <pre>{{ safeJson(item.payload) }}</pre>
            </details>
          </div>
        </div>

        <div class="diagnostics-note">
          <h3>说明</h3>
          <p>
            这一版用于开发阶段的前端接口检测；主界面已经完成项目、照片、GPS、导出和打印等本机闭环能力。
          </p>
          <p>
            当前检测页采用 Hash 路由，访问地址是 <code>http://localhost:5173/#/diagnostics</code>，这样不会影响后续版本 Docker 部署。
          </p>
        </div>
      </section>
    </main>

    <div v-if="printMapPreview.open" class="preview-mask" @click.self="closePrintMapPreview">
      <div class="print-preview-modal">
        <div class="preview-header">
          <div class="print-map-compact-toolbar">
            <label class="print-map-tool-field print-map-project-field">
              <span>项目</span>
              <select v-model.number="printMapProjectId" @change="handlePrintMapProjectChange">
                <option v-if="projects.length === 0" :value="null">暂无项目</option>
                <option v-for="project in projects" :key="project.id" :value="Number(project.id)">
                  {{ project.name }}
                </option>
              </select>
            </label>
            <label class="print-map-tool-field print-map-paper-field">
              <span>纸张</span>
              <select v-model="printMapOptions.paperSize">
                <option value="A4">A4</option>
                <option value="A3">A3</option>
              </select>
            </label>
            <label class="print-map-tool-field print-map-orientation-field">
              <span>方向</span>
              <select v-model="printMapOptions.orientation">
                <option value="landscape">横向</option>
                <option value="portrait">纵向</option>
              </select>
            </label>
            <label class="print-map-tool-field print-map-scale-field">
              <span>清晰度</span>
              <select v-model.number="printMapOptions.renderScale">
                <option v-for="option in printMapScaleOptions" :key="option.value" :value="option.value">
                  {{ option.name }}
                </option>
              </select>
            </label>
            <label class="print-map-tool-field print-map-range-field">
              <span>范围</span>
              <select v-model="printMapOptions.range">
                <option v-for="option in printMapRangeOptions" :key="option.value" :value="option.value">
                  {{ option.name }}
                </option>
              </select>
            </label>
            <label class="print-map-tool-check"><input v-model="printMapOptions.showTitle" type="checkbox" /> 标题</label>
            <label class="print-map-tool-check"><input v-model="printMapOptions.showScale" type="checkbox" /> 比例尺</label>
            <label class="print-map-tool-check"><input v-model="printMapOptions.showNorth" type="checkbox" /> 指北针</label>
            <label class="print-map-tool-check"><input v-model="printMapOptions.showPointNumber" type="checkbox" /> 点位编号</label>
            <button class="small-btn light-btn print-map-print-btn" :disabled="printMapPreviewLoading" @click="printMapPreviewByBrowser">打印</button>
          </div>

          <button class="close-btn" @click="closePrintMapPreview">×</button>
        </div>

        <div class="print-preview-body">
          <div :class="printMapPreviewPaperClass">
            <div v-if="printMapOptions.showTitle" class="print-preview-subtitle print-map-header-meta">
              <span>项目名称：{{ printMapPreview.projectName || printMapProjectName }}</span>
              <span>点位数量：{{ printMapPreview.pointCount }} 个</span>
              <span>生成时间：{{ printMapPreview.createdAt }}</span>
              <span>纸张：{{ printMapPreview.paperSize }} {{ printMapPreview.orientation === 'landscape' ? '横向' : '纵向' }}</span>
            </div>
            <div class="print-preview-map-frame">
              <img :src="printMapPreview.imageUrl" alt="地图打印预览" />
              <div class="print-map-preview-zoom-controls" aria-label="底图预览缩放">
                <button type="button" title="放大预览" @click.stop="adjustPrintMapPreviewZoom(1)">+</button>
                <button type="button" title="缩小预览" @click.stop="adjustPrintMapPreviewZoom(-1)">−</button>
              </div>
              <div v-if="printMapOptions.showNorth" class="print-preview-north">
                <span>↑</span>
                <strong>N</strong>
              </div>
              <div v-if="printMapOptions.showScale" class="print-preview-scale">
                <div class="print-preview-scale-line" :style="{ width: `${printMapPreview.scaleBarWidth || 120}px` }"></div>
                <span>{{ printMapPreview.scaleText }}</span>
              </div>
            </div>
            <div class="print-preview-legend">
              <span><strong>图例：</strong>蓝色编号点为当前项目照片 GPS 点位，编号对应照片清单。</span>
              <span>显示元素：{{ printMapElementText }}</span>
            </div>
            <div class="print-preview-meta">
              <span>工程照片地图管理系统 V{{ APP_VERSION }}</span>
              <span>{{ printMapPreview.optionsText }}</span>
            </div>
          </div>
        </div>

      </div>
    </div>

    <div v-if="printPhotoPreview.open" class="preview-mask" @click.self="closePrintPhotoPreview">
      <div class="print-photo-preview-modal">
        <div class="preview-header">
          <div>
            <h2>照片清单预览</h2>
            <p>{{ printPhotoProjectName }} · 已选 {{ printPhotoSelectedCount }} / {{ printPhotoAssets.length }} 张 · {{ printPhotoPreview.createdAt }}</p>
          </div>

          <div class="print-photo-compact-toolbar">
            <label class="print-photo-tool-field print-photo-project-picker">
              <span>项目</span>
              <select :value="printPhotoProjectId || ''" @change="handlePrintPhotoProjectChange($event.target.value)">
                <option value="">请选择项目</option>
                <option v-for="project in photoProjectOptions" :key="project.id" :value="project.id">
                  {{ project.name }}
                </option>
              </select>
            </label>
            <label class="print-photo-tool-field print-photo-paper-field">
              <span>纸张</span>
              <select v-model="printPhotoOptions.paperSize">
                <option value="A4">A4</option>
                <option value="A3">A3</option>
              </select>
            </label>
            <label class="print-photo-tool-field print-photo-orientation-field">
              <span>方向</span>
              <select v-model="printPhotoOptions.orientation">
                <option value="landscape">横向</option>
                <option value="portrait">纵向</option>
              </select>
            </label>
            <label class="print-photo-tool-field print-photo-layout-field">
              <span>版式</span>
              <select v-model="printPhotoOptions.layout">
                <option v-for="option in printPhotoLayoutOptions" :key="option.value" :value="option.value">
                  {{ option.name }}
                </option>
              </select>
            </label>
            <button class="small-btn light-btn" :disabled="!printPhotoProjectId || printPhotoAssets.length < 1" @click="selectAllPrintPhotos">全选</button>
            <button class="small-btn light-btn" :disabled="!printPhotoProjectId || printPhotoAssets.length < 1" @click="clearAllPrintPhotos">全不选</button>
            <button class="small-btn light-btn" :disabled="!printPhotoProjectId || printPhotoAssets.length < 1" @click="invertPrintPhotos">反选</button>
            <button class="small-btn light-btn" :class="{ active: printPhotoViewMode === 'all' }" @click="setPrintPhotoViewMode('all')">显示全部</button>
            <button class="small-btn light-btn" :class="{ active: printPhotoViewMode === 'selected' }" @click="setPrintPhotoViewMode('selected')">只看已选</button>
            <button class="small-btn light-btn" :class="{ active: printPhotoViewMode === 'unselected' }" @click="setPrintPhotoViewMode('unselected')">只看未选</button>
            <label class="print-photo-tool-check"><input v-model="printPhotoOptions.includeInfo" type="checkbox" /> 信息</label>
            <label class="print-photo-tool-check"><input v-model="printPhotoOptions.includePageNo" type="checkbox" /> 页码</label>
            <label class="print-photo-tool-check"><input v-model="printPhotoOptions.includeBorder" type="checkbox" /> 边框</label>
            <label class="print-photo-tool-check"><input v-model="printPhotoOptions.includeHeader" type="checkbox" /> 页眉</label>
            <button class="small-btn light-btn print-photo-print-btn" @click="printPhotoPreviewByBrowser">打印</button>
          </div>

          <button class="close-btn" @click="closePrintPhotoPreview">×</button>
        </div>

        <div class="print-photo-toolbar">
          <label class="print-photo-project-picker">
            <span>项目</span>
            <select :value="printPhotoProjectId || ''" @change="handlePrintPhotoProjectChange($event.target.value)">
              <option value="">请选择项目</option>
              <option v-for="project in photoProjectOptions" :key="project.id" :value="project.id">
                {{ project.name }}
              </option>
            </select>
          </label>

          <div class="print-photo-selection-actions">
            <button class="small-btn light-btn" :disabled="!printPhotoProjectId || printPhotoAssets.length < 1" @click="selectAllPrintPhotos">全选</button>
            <button class="small-btn light-btn" :disabled="!printPhotoProjectId || printPhotoAssets.length < 1" @click="clearAllPrintPhotos">全不选</button>
            <button class="small-btn light-btn" :disabled="!printPhotoProjectId || printPhotoAssets.length < 1" @click="invertPrintPhotos">反选</button>
          </div>

          <div class="print-photo-view-actions">
            <button class="small-btn light-btn" :class="{ active: printPhotoViewMode === 'all' }" @click="setPrintPhotoViewMode('all')">显示全部</button>
            <button class="small-btn light-btn" :class="{ active: printPhotoViewMode === 'selected' }" @click="setPrintPhotoViewMode('selected')">只看已选</button>
            <button class="small-btn light-btn" :class="{ active: printPhotoViewMode === 'unselected' }" @click="setPrintPhotoViewMode('unselected')">只看未选</button>
          </div>
        </div>

        <div class="print-photo-preview-body">
          <div v-if="printPhotoAssetsLoading" class="print-photo-preview-empty">照片加载中...</div>
          <div v-else-if="printPhotoPreviewEmptyText" class="print-photo-preview-empty">{{ printPhotoPreviewEmptyText }}</div>
          <template v-else>
            <div
              v-for="(page, pageIndex) in printPhotoPreviewPages"
              :key="`print-photo-page-${pageIndex}`"
              :class="printPhotoPreviewPaperClass"
            >
              <div
                class="print-preview-subtitle print-photo-header-meta"
                :class="{ 'print-photo-header-meta-hidden': !printPhotoOptions.includeHeader }"
              >
                <span>项目名称：{{ printPhotoProjectName }}</span>
                <span>照片总数：{{ printPhotoVisibleCount }} 张</span>
                <span>生成时间：{{ printPhotoPreview.createdAt }}</span>
                <span>版式：{{ printPhotoOptions.paperSize }} · {{ printPhotoOptions.orientation === 'landscape' ? '横向' : '纵向' }} · {{ printPhotoOptions.layout }}</span>
              </div>

              <div :class="printPhotoGridClass(printPhotoOptions.layout)" :style="printPhotoGridStyle(printPhotoOptions.layout)">
                <article
                  v-for="(asset, itemIndex) in page"
                  :key="printPhotoAssetKey(asset)"
                  :class="[
                    'print-photo-card',
                    {
                      'print-photo-card-unselected': !isPrintPhotoAssetSelected(asset),
                      'print-photo-card-borderless': !printPhotoOptions.includeBorder,
                    },
                  ]"
                >
                  <div class="print-photo-rotate-tools" @click.stop>
                    <button type="button" title="顺时针旋转90°" @click.stop="rotateAssetPrintClockwise(asset)">↻</button>
                  </div>
                  <label class="print-photo-select-box" title="选择是否打印这张照片" @click.stop>
                    <input
                      type="checkbox"
                      :checked="isPrintPhotoAssetSelected(asset)"
                      @click.stop
                      @change.stop="togglePrintPhotoAssetSelection(asset)"
                    />
                  </label>
                  <div class="print-photo-image">
                    <img
                      v-if="assetPreviewUrl(asset)"
                      :src="assetPreviewUrl(asset)"
                      :alt="assetFilename(asset)"
                      :data-print-photo-asset-key="printPhotoAssetKey(asset)"
                      :data-print-photo-rotation="getAssetPrintRotation(asset)"
                      :style="printPhotoRotationStyle(asset)"
                      @load="updatePrintPhotoImageMetrics(asset, $event)"
                    />
                    <div v-else class="print-photo-empty">暂无图片</div>
                  </div>
                  <div v-if="printPhotoOptions.includeInfo" class="print-photo-meta">
                    <p class="print-photo-meta-line">
                      <strong>标识：</strong>{{ assetPrintNo(asset, pageIndex * printPhotoPerPage(printPhotoOptions.layout) + itemIndex) }}
                      <span></span>
                      <strong>时间：</strong>{{ formatPrintDate(asset.shot_at) }}
                    </p>
                  </div>
                </article>
              </div>

              <div v-if="printPhotoOptions.includePageNo" class="print-photo-page-no">
                第 {{ pageIndex + 1 }} 页 / 共 {{ printPhotoPreviewPages.length }} 页
              </div>
            </div>
          </template>
        </div>

        <div class="print-photo-preview-footer">
          <div class="print-photo-footer-controls">
            <label>
              <span>纸张</span>
              <select v-model="printPhotoOptions.paperSize">
                <option value="A4">A4</option>
                <option value="A3">A3</option>
              </select>
            </label>
            <label>
              <span>方向</span>
              <select v-model="printPhotoOptions.orientation">
                <option value="landscape">横向</option>
                <option value="portrait">纵向</option>
              </select>
            </label>
            <label>
              <span>版式</span>
              <select v-model="printPhotoOptions.layout">
                <option v-for="option in printPhotoLayoutOptions" :key="option.value" :value="option.value">
                  {{ option.name }}
                </option>
              </select>
            </label>
            <label class="print-photo-footer-check"><input v-model="printPhotoOptions.includeInfo" type="checkbox" /> 信息</label>
            <label class="print-photo-footer-check"><input v-model="printPhotoOptions.includePageNo" type="checkbox" /> 页码</label>
          </div>

          <button class="light-btn" @click="printPhotoPreviewByBrowser">调用浏览器打印</button>
        </div>
      </div>
    </div>

    <div v-if="false && printPhotoPreview.open" class="preview-mask" @click.self="closePrintPhotoPreview">
      <div class="print-photo-preview-modal">
        <div class="preview-header">
          <div>
            <h2>照片清单预览</h2>
            <p>{{ printPhotoPreview.title }} · {{ printPhotoPreview.createdAt }}</p>
          </div>

          <button class="close-btn" @click="closePrintPhotoPreview">×</button>
        </div>

        <div class="print-photo-preview-body">
          <div
            v-for="(page, pageIndex) in printPhotoPreview.pages"
            :key="`print-photo-page-${pageIndex}`"
            :class="printPhotoPreviewPaperClass"
          >
            <div class="print-preview-subtitle print-photo-header-meta">
              <span>项目名称：{{ currentProjectName }}</span>
              <span>照片总数：{{ printPhotoPreview.totalCount }} 张</span>
              <span>生成时间：{{ printPhotoPreview.createdAt }}</span>
              <span>版式：{{ printPhotoPreview.paperSize }} · {{ printPhotoPreview.orientation === 'landscape' ? '横向' : '纵向' }} · {{ printPhotoPreview.layout }}</span>
            </div>

            <div :class="printPhotoGridClass(printPhotoPreview.layout)" :style="printPhotoGridStyle(printPhotoPreview.layout)">
              <article v-for="(asset, itemIndex) in page" :key="asset.id" class="print-photo-card">
                <div class="print-photo-image">
                  <img v-if="assetPreviewUrl(asset)" :src="assetPreviewUrl(asset)" :alt="assetFilename(asset)" />
                  <div v-else class="print-photo-empty">暂无图片</div>
                </div>
                <div v-if="printPhotoPreview.includeInfo" class="print-photo-meta">
                  <p class="print-photo-meta-line">
                    <strong>标识：</strong>{{ assetPrintNo(asset, pageIndex * printPhotoPerPage(printPhotoPreview.layout) + itemIndex) }}
                    <span></span>
                    <strong>时间：</strong>{{ formatPrintDate(asset.shot_at) }}
                  </p>
                </div>
              </article>
            </div>

            <div v-if="printPhotoPreview.includePageNo" class="print-photo-page-no">
              第 {{ pageIndex + 1 }} 页 / 共 {{ printPhotoPreview.pages.length }} 页
            </div>
          </div>
        </div>

        <div class="preview-info">
          <p><strong>当前参数：</strong>{{ printPhotoPreview.optionsText }} / {{ printPhotoPreview.totalCount }} 张</p>
        </div>

        <div class="preview-footer">
          <button class="light-btn" @click="printPhotoPreviewByBrowser">调用浏览器打印</button>
          <button class="dark-btn" @click="closePrintPhotoPreview">关闭</button>
        </div>
      </div>
    </div>

    <div v-if="mapPointGroupAssets.length > 1" class="preview-mask" @click.self="closeMapPointGroup">
      <div class="map-point-group-modal">
        <div class="preview-header">
          <div>
            <h2>重合点位照片</h2>
            <p>{{ mapPointGroupSummaryText }}</p>
          </div>

          <button class="close-btn" @click="closeMapPointGroup">×</button>
        </div>

        <div class="map-point-group-summary">
          <p>此处显示的是当前地图范围内所有已显示项目的重合照片，不只包含左侧当前照片项目。</p>
          <div class="map-point-group-stat-list">
            <span
              v-for="group in mapPointGroupProjectGroups"
              :key="group.key"
              :class="['map-point-group-stat', { 'map-point-group-stat-current': group.isCurrent }]"
              :title="group.projectName"
            >
              {{ mapPointGroupStatText(group) }}
            </span>
          </div>
        </div>

        <div class="map-point-group-list">
          <section
            v-for="group in mapPointGroupProjectGroups"
            :key="group.key"
            class="map-point-project-group"
          >
            <div class="map-point-project-group-header">
              <strong :title="group.projectName">{{ group.projectName }}</strong>
              <span>{{ group.assets.length }} 张</span>
              <em :class="group.isCurrent ? 'group-current-tag' : 'group-other-tag'">
                {{ group.isCurrent ? '当前项目' : '其他项目' }}
              </em>
            </div>

            <div class="map-point-project-group-list">
              <div
                v-for="asset in group.assets"
                :key="asset.id"
                :class="['map-point-group-item', { 'map-point-group-item-selected': isSelectedAsset(asset) }]"
              >
                <img v-if="assetThumbUrl(asset)" :src="assetThumbUrl(asset)" :alt="assetFilename(asset)" />
                <div v-else class="map-point-group-thumb-empty">暂无缩略图</div>
                <div class="map-point-group-info">
                  <strong class="map-point-photo-name" :title="assetFilename(asset)">{{ assetFilename(asset) }}</strong>
                  <span class="map-point-project-line" :title="assetProjectName(asset)">
                    <span class="map-point-project-name">项目：{{ assetProjectName(asset) }}</span>
                    <em v-if="assetBelongsToCurrentProject(asset)" class="inline-current-tag">当前项目</em>
                  </span>
                  <span class="map-point-time-line">时间：{{ assetDisplayDate(asset) }}</span>
                  <div class="map-point-group-actions">
                    <button class="primary-btn small-btn" title="查看照片预览" @click="openMapPointGroupAsset(asset)">预览</button>
                    <button class="light-btn small-btn" title="在地图中定位这张照片" @click="locateMapPointFromGroup(asset)">定位</button>
                  </div>
                </div>
              </div>
            </div>
          </section>
        </div>

        <div class="preview-footer">
          <button class="dark-btn" @click="closeMapPointGroup">关闭</button>
        </div>
      </div>
    </div>

    <div v-if="assetMoveDialogOpen" class="project-dialog-backdrop asset-move-backdrop" @click.self="closeAssetMoveDialog">
      <section class="project-dialog asset-move-dialog" role="dialog" aria-modal="true" aria-label="移动照片">
        <div class="project-dialog-header">
          <div>
            <h3>移动照片</h3>
            <p class="asset-delete-meta">{{ assetFilename(assetMoveTarget) }}</p>
          </div>
          <button type="button" class="project-dialog-close" aria-label="取消移动照片" @click="closeAssetMoveDialog">×</button>
        </div>

        <div class="asset-move-body">
          <p><strong>照片：</strong>{{ assetFilename(assetMoveTarget) }}</p>
          <p><strong>当前项目：</strong>{{ assetMoveCurrentProjectName }}</p>
          <label class="asset-move-field">
            <span>目标项目</span>
            <select v-model.number="assetMoveTargetProjectId" :disabled="assetMoveRunning || assetMoveTargetProjectOptions.length === 0">
              <option :value="null">请选择目标项目</option>
              <option
                v-for="project in assetMoveTargetProjectOptions"
                :key="project.id"
                :value="project.id"
                :disabled="Number(project.id) === Number(assetMoveTarget?.project_id)"
                :title="photoProjectOptionLabel(project)"
              >
                {{ photoProjectOptionLabel(project) }}{{ Number(project.id) === Number(assetMoveTarget?.project_id) ? '（当前项目）' : '' }}
              </option>
            </select>
          </label>
        </div>

        <div v-if="assetMoveMessage" class="project-dialog-message">{{ assetMoveMessage }}</div>

        <div class="project-dialog-actions">
          <button class="secondary-btn small-btn" type="button" :disabled="assetMoveRunning" @click="closeAssetMoveDialog">取消</button>
          <button
            class="primary-btn small-btn"
            type="button"
            :disabled="assetMoveRunning || !assetMoveTargetProjectId || Number(assetMoveTargetProjectId) === Number(assetMoveTarget?.project_id)"
            @click="moveAssetToProject"
          >
            {{ assetMoveRunning ? '移动中...' : '确认移动' }}
          </button>
        </div>
      </section>
    </div>

    <div v-if="assetDeleteDialogOpen" class="project-dialog-backdrop asset-delete-backdrop" @click.self="closeAssetDeleteDialog">
      <section class="project-dialog asset-delete-dialog" role="dialog" aria-modal="true" aria-label="删除照片确认">
        <div class="project-dialog-header">
          <div>
            <h3>删除照片</h3>
            <p class="asset-delete-meta">{{ assetFilename(assetDeleteTarget) }}</p>
          </div>
          <button type="button" class="project-dialog-close" aria-label="取消删除照片" @click="closeAssetDeleteDialog">×</button>
        </div>

        <div class="asset-delete-warning">
          <p>确定将这张照片移入回收站吗？</p>
          <p>照片文件不会立即物理删除，后续可在照片回收站中恢复。</p>
        </div>

        <div v-if="assetDeleteMessage" class="project-dialog-message">{{ assetDeleteMessage }}</div>

        <div class="project-dialog-actions">
          <button class="secondary-btn small-btn" type="button" :disabled="assetDeleteRunning" @click="closeAssetDeleteDialog">取消</button>
          <button class="danger-btn small-btn" type="button" :disabled="assetDeleteRunning" @click="softDeleteAsset">
            {{ assetDeleteRunning ? '删除中...' : '删除' }}
          </button>
        </div>
      </section>
    </div>

    <div v-if="assetTrashOpen" class="project-dialog-backdrop asset-trash-backdrop" @click.self="closeAssetTrashDialog">
      <section class="project-dialog asset-trash-dialog" role="dialog" aria-modal="true" aria-label="照片回收站">
        <div class="project-dialog-header">
          <div>
            <h3>照片回收站</h3>
            <p class="asset-delete-meta">共 {{ assetTrash.length }} 张已删除照片</p>
          </div>
          <button type="button" class="project-dialog-close" aria-label="关闭照片回收站" @click="closeAssetTrashDialog">×</button>
        </div>

        <div v-if="assetTrashMessage" class="project-dialog-message">{{ assetTrashMessage }}</div>
        <div v-if="assetTrashLoading" class="empty-box">正在加载照片回收站...</div>
        <div v-else-if="assetTrash.length === 0" class="empty-box">暂无已删除照片。</div>
        <div v-else class="asset-trash-list">
          <article v-for="asset in assetTrash" :key="asset.id" class="asset-trash-item">
            <button class="asset-trash-thumb" type="button" @click="showPreview(asset)">
              <img v-if="assetThumbUrl(asset)" :src="assetThumbUrl(asset)" :alt="assetFilename(asset)" />
              <span v-else>无图</span>
            </button>

            <div class="asset-trash-info">
              <strong :title="assetFilename(asset)">{{ assetFilename(asset) }}</strong>
              <p>项目：{{ assetTrashProjectName(asset) }}</p>
              <p>拍摄：{{ formatDate(asset.shot_at) }}</p>
              <p>删除：{{ formatDate(asset.deleted_at) }}</p>
              <p>GPS：{{ gpsBriefText(asset) }}</p>
              <p class="asset-trash-remark" :title="assetRemarkText(asset)">备注：{{ assetRemarkText(asset) }}</p>
            </div>

            <div class="asset-trash-actions">
              <button class="light-btn small-btn" type="button" title="从照片回收站恢复" :disabled="assetTrashActionRunning" @click="restoreAssetFromTrash(asset)">恢复</button>
              <button class="danger-btn small-btn" type="button" title="彻底删除照片数据库记录" :disabled="assetTrashActionRunning" @click="openAssetPurgeDialog(asset)">彻底删除</button>
            </div>
          </article>
        </div>

        <div class="project-dialog-actions">
          <button class="dark-btn small-btn" type="button" :disabled="assetTrashActionRunning" @click="closeAssetTrashDialog">关闭</button>
        </div>
      </section>
    </div>

    <div v-if="assetOperationLogOpen" class="project-dialog-backdrop asset-operation-backdrop" @click.self="closeAssetOperationLogDialog">
      <section class="project-dialog asset-operation-dialog" role="dialog" aria-modal="true" aria-label="照片操作记录">
        <div class="project-dialog-header">
          <div>
            <h3>照片操作记录</h3>
            <p class="asset-delete-meta">共 {{ assetOperationRecords.length }} 条记录，最新操作在最上方。</p>
          </div>
          <button type="button" class="project-dialog-close" aria-label="关闭照片操作记录" @click="closeAssetOperationLogDialog">×</button>
        </div>

        <div v-if="assetOperationRecords.length === 0" class="empty-box">暂无照片操作记录。</div>
        <div v-else class="asset-operation-list">
          <article v-for="record in assetOperationRecords" :key="record.id" class="asset-operation-item">
            <div class="asset-operation-item-head">
              <time>{{ formatDate(record.time) }}</time>
              <span>{{ record.type }}</span>
            </div>
            <strong :title="record.filename">{{ record.filename || '-' }}</strong>
            <p v-if="record.projectName">项目：{{ record.projectName }}</p>
            <p>{{ record.description }}</p>
            <p v-if="record.extra">{{ record.extra }}</p>
          </article>
        </div>

        <div class="project-dialog-actions">
          <button class="light-btn danger-text-btn small-btn" type="button" :disabled="assetOperationRecords.length === 0" @click="openAssetOperationClearDialog">清空记录</button>
          <button class="dark-btn small-btn" type="button" @click="closeAssetOperationLogDialog">关闭</button>
        </div>
      </section>
    </div>

    <div v-if="assetOperationClearDialogOpen" class="project-dialog-backdrop asset-operation-clear-backdrop" @click.self="closeAssetOperationClearDialog">
      <section class="project-dialog asset-operation-clear-dialog" role="dialog" aria-modal="true" aria-label="清空照片操作记录确认">
        <div class="project-dialog-header">
          <h3>清空照片操作记录</h3>
          <button type="button" class="project-dialog-close" aria-label="关闭清空记录确认" @click="closeAssetOperationClearDialog">×</button>
        </div>
        <div class="asset-delete-warning">
          <p>确定清空照片操作记录吗？</p>
          <p>这只会清空本机浏览器保存的操作记录，不会影响照片和项目数据。</p>
        </div>
        <div class="project-dialog-actions">
          <button class="secondary-btn small-btn" type="button" @click="closeAssetOperationClearDialog">取消</button>
          <button class="danger-btn small-btn" type="button" @click="clearAssetOperationRecords">清空记录</button>
        </div>
      </section>
    </div>

    <div v-if="assetPurgeDialogOpen" class="project-dialog-backdrop asset-purge-backdrop" @click.self="closeAssetPurgeDialog">
      <section class="project-dialog asset-purge-dialog" role="dialog" aria-modal="true" aria-label="彻底删除照片记录确认">
        <div class="project-dialog-header">
          <div>
            <h3>彻底删除照片记录</h3>
            <p class="asset-delete-meta">{{ assetFilename(assetPurgeTarget) }}</p>
          </div>
          <button type="button" class="project-dialog-close" aria-label="取消彻底删除照片记录" @click="closeAssetPurgeDialog">×</button>
        </div>

        <div class="asset-delete-warning">
          <p>确定彻底删除这条照片记录吗？</p>
          <p>本操作只删除数据库记录，不会物理删除硬盘上的照片文件。</p>
          <p>彻底删除后，将不能再从系统回收站恢复。</p>
        </div>

        <div v-if="assetPurgeMessage" class="project-dialog-message">{{ assetPurgeMessage }}</div>

        <div class="project-dialog-actions">
          <button class="secondary-btn small-btn" type="button" :disabled="assetPurgeRunning" @click="closeAssetPurgeDialog">取消</button>
          <button class="danger-btn small-btn" type="button" :disabled="assetPurgeRunning" @click="purgeAssetFromTrash">
            {{ assetPurgeRunning ? '删除中...' : '彻底删除' }}
          </button>
        </div>
      </section>
    </div>

    <div v-if="remarkDialogOpen" class="project-dialog-backdrop asset-remark-backdrop" @click.self="closeAssetRemarkDialog">
      <section
        ref="assetRemarkDialogRef"
        :class="['project-dialog', 'asset-remark-dialog', { 'asset-remark-dialog-dragging': remarkDialogDragging }]"
        :style="assetRemarkDialogStyle"
        role="dialog"
        aria-modal="true"
        aria-label="编辑照片备注"
      >
        <div class="project-dialog-header asset-remark-drag-handle" @pointerdown="startRemarkDialogDrag">
          <div>
            <h3>编辑照片备注</h3>
            <p class="asset-remark-meta">{{ assetFilename(remarkAsset) }}</p>
          </div>
          <button type="button" class="project-dialog-close" aria-label="关闭照片备注编辑" @pointerdown.stop @click="closeAssetRemarkDialog">×</button>
        </div>

        <div class="asset-remark-meta-grid">
          <p><strong>项目：</strong>{{ assetProjectName(remarkAsset) }}</p>
          <p><strong>拍摄时间：</strong>{{ formatDate(remarkAsset?.shot_at) }}</p>
        </div>

        <label class="asset-remark-editor">
          <span>备注</span>
          <textarea v-model="remarkDraft" placeholder="可填写现场说明、修复前后、复核意见等备注"></textarea>
        </label>

        <div v-if="remarkMessage" class="project-dialog-message">{{ remarkMessage }}</div>

        <div class="project-dialog-actions">
          <button class="secondary-btn small-btn" type="button" :disabled="remarkSaving" @pointerdown.stop @click="closeAssetRemarkDialog">取消</button>
          <button class="primary-btn small-btn" type="button" :disabled="remarkSaving" @pointerdown.stop @click="saveAssetRemark">
            {{ remarkSaving ? '保存中...' : '保存' }}
          </button>
        </div>
      </section>
    </div>

    <div v-if="previewAsset" class="preview-mask" @click.self="closePreview">
      <div class="preview-modal">
        <div class="preview-header">
          <div class="preview-title-block">
            <h2 :title="assetFilename(previewAsset)">{{ assetFilename(previewAsset) }}</h2>
            <p>#{{ previewAsset.id }} · {{ assetProjectName(previewAsset) }}</p>
          </div>

          <button class="close-btn" title="关闭预览" @click="closePreview">×</button>
        </div>

        <div class="preview-body" @wheel="handlePreviewWheel">
          <button
            class="preview-nav preview-nav-prev"
            type="button"
            title="上一张照片"
            :disabled="!canPreviewPrevious"
            @click="showAdjacentPreviewAsset(-1)"
          >
            ‹
          </button>
          <div class="preview-image-stage">
            <img v-if="assetPreviewUrl(previewAsset)" :src="assetPreviewUrl(previewAsset)" :alt="assetFilename(previewAsset)" />
            <div v-else class="empty-box">暂无预览图</div>
          </div>
          <button
            class="preview-nav preview-nav-next"
            type="button"
            title="下一张照片"
            :disabled="!canPreviewNext"
            @click="showAdjacentPreviewAsset(1)"
          >
            ›
          </button>
        </div>

        <div class="preview-info">
          <div>
            <p><strong>拍摄时间：</strong>{{ formatDate(previewAsset.shot_at) }}</p>
            <p><strong>是否有 GPS：</strong>{{ gpsText(previewAsset) }}</p>
            <p><strong>GPS 来源：</strong>{{ gpsSourceText(previewAsset) }}</p>
            <p><strong>GPS 状态：</strong>{{ gpsStatusText(previewAsset) }}</p>
          </div>
          <div>
            <p><strong>GPS 坐标：</strong>{{ assetCoordinateText(previewAsset) }}</p>
            <p><strong>处理状态：</strong>{{ assetStatusText(previewAsset) }}</p>
            <p><strong>项目：</strong>{{ assetProjectName(previewAsset) }}</p>
            <p class="preview-remark"><strong>备注：</strong>{{ assetRemarkText(previewAsset) }}</p>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
