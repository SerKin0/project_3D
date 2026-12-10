import { useCallback, useEffect, useRef, useState } from 'react'
import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import type { ModelFile } from '../../types'
import { filesApi } from '../../api/client'
import { formatDimensions, formatFileSize, plural } from '../../data/labels'
import {
  AlertIcon,
  CubeIcon,
  DownloadIcon,
  DropperIcon,
  ExpandIcon,
  RotateIcon,
  WireframeIcon,
} from '../ui/icons'
import { loadModelObject } from './loadModel'

const MAX_PREVIEW_BYTES = 60 * 1024 * 1024
const MAX_PREVIEW_TRIANGLES = 1_500_000
const EMPTY_COLOR_MAP: Record<string, string> = {}

interface LoadedScene {
  renderer: THREE.WebGLRenderer
  scene: THREE.Scene
  camera: THREE.PerspectiveCamera
  controls: OrbitControls
  frame: number
  observer: ResizeObserver
  homePosition: THREE.Vector3
  homeTarget: THREE.Vector3
}

interface MeshInfo {
  sourceHex: string | null
  vertexColors: boolean
  baseColors?: Float32Array
}

interface PaletteEntry {
  hex: string
  color: THREE.Color
}

interface Props {
  file: ModelFile
  colorHex?: string
  colorMap?: Record<string, string>
  showFileColors?: boolean
  pickMode?: boolean
  activeColor?: string | null
  onPickColor?: (hex: string) => void
  onTogglePickMode?: () => void
  hiddenParts?: number[]
  className?: string
  compact?: boolean
  showHint?: boolean
}

async function fetchModel(file: ModelFile): Promise<ArrayBuffer> {
  const response = await fetch(filesApi.contentUrl(file.id), { credentials: 'include' })
  if (!response.ok) throw new Error('Не удалось скачать файл модели')
  const buffer = await response.arrayBuffer()
  if (buffer.byteLength === 0) throw new Error('Файл пустой')
  return buffer
}

function previewColor(hex: string): THREE.Color {
  const color = new THREE.Color(hex)
  const hsl = { h: 0, s: 0, l: 0 }
  color.getHSL(hsl)
  // Совсем чёрные детали иначе сливаются с тёмным фоном сцены.
  if (hsl.l < 0.06) color.setHSL(hsl.h, Math.max(hsl.s, 0.08), 0.18)
  return color
}

function buildPalette(file: ModelFile): PaletteEntry[] {
  return (file.colors ?? []).map((item) => ({
    hex: item.hex.toLowerCase(),
    color: new THREE.Color(item.hex),
  }))
}

function nearestPaletteIndex(palette: PaletteEntry[], value: THREE.Color): number {
  let best = -1
  let bestDistance = Infinity
  for (let index = 0; index < palette.length; index += 1) {
    const candidate = palette[index].color
    const dr = candidate.r - value.r
    const dg = candidate.g - value.g
    const db = candidate.b - value.b
    const distance = dr * dr + dg * dg + db * db
    if (distance < bestDistance) {
      bestDistance = distance
      best = index
    }
  }
  return best
}

function recolorVertexMesh(
  mesh: THREE.Mesh,
  info: MeshInfo,
  palette: PaletteEntry[],
  colorMap: Record<string, string>,
): void {
  const attribute = mesh.geometry.getAttribute('color') as THREE.BufferAttribute | undefined
  const base = info.baseColors
  if (!attribute || !base) return

  const array = attribute.array as Float32Array
  const cache = new Map<number, THREE.Color>()
  const source = new THREE.Color()
  for (let vertex = 0; vertex < attribute.count; vertex += 1) {
    const r = base[vertex * 3]
    const g = base[vertex * 3 + 1]
    const b = base[vertex * 3 + 2]
    const key = (Math.round(r * 255) << 16) | (Math.round(g * 255) << 8) | Math.round(b * 255)
    let target = cache.get(key)
    if (!target) {
      source.setRGB(r, g, b)
      const paletteIndex = nearestPaletteIndex(palette, source)
      const hex = paletteIndex >= 0 ? palette[paletteIndex].hex : '#8b929e'
      target = previewColor(colorMap[hex] ?? hex)
      cache.set(key, target)
    }
    array[vertex * 3] = target.r
    array[vertex * 3 + 1] = target.g
    array[vertex * 3 + 2] = target.b
  }
  attribute.needsUpdate = true
}

function applyMeshColor(
  mesh: THREE.Mesh,
  info: MeshInfo,
  palette: PaletteEntry[],
  colorMap: Record<string, string>,
  fallback: THREE.Color,
  uniform = false,
): void {
  const material = mesh.material
  if (uniform) {
    if (!(material instanceof THREE.MeshStandardMaterial)) return
    material.vertexColors = false
    material.color.copy(fallback)
    material.needsUpdate = true
    return
  }
  if (info.vertexColors) {
    if (material instanceof THREE.MeshStandardMaterial && !material.vertexColors) {
      material.vertexColors = true
      material.needsUpdate = true
    }
    recolorVertexMesh(mesh, info, palette, colorMap)
    return
  }
  if (!(material instanceof THREE.MeshStandardMaterial)) return
  const source = info.sourceHex
  material.color.copy(source ? previewColor(colorMap[source] ?? source) : fallback)
  material.needsUpdate = true
}

function applyPartColors(
  object: THREE.Object3D,
  file: ModelFile,
  colorMap: Record<string, string>,
): void {
  const byIndex = new Map<number, string>()
  for (const part of file.parts) {
    if (part.color) byIndex.set(part.index, part.color)
  }
  if (!byIndex.size) return

  object.children.forEach((child, index) => {
    const source = byIndex.get(index)
    if (!source) return
    const target = previewColor(colorMap[source] ?? source)
    child.traverse((node) => {
      if (!(node instanceof THREE.Mesh)) return
      const material = node.material
      if (!(material instanceof THREE.MeshStandardMaterial)) return
      if (material.vertexColors) return
      material.color.copy(target)
      material.needsUpdate = true
    })
  })
}

export function ModelViewer({
  file,
  colorHex = '#8b929e',
  colorMap = EMPTY_COLOR_MAP,
  showFileColors = true,
  pickMode = false,
  activeColor = null,
  onPickColor,
  onTogglePickMode,
  hiddenParts = [],
  className = '',
  compact = false,
  showHint = true,
}: Props) {
  const frameRef = useRef<HTMLDivElement>(null)
  const stageRef = useRef<HTMLDivElement>(null)
  const sceneRef = useRef<LoadedScene | null>(null)
  const meshesRef = useRef<THREE.Mesh[]>([])
  const meshInfoRef = useRef<Map<THREE.Mesh, MeshInfo>>(new Map())
  const rootObjectRef = useRef<THREE.Object3D | null>(null)
  const hiddenPartsRef = useRef(hiddenParts)
  hiddenPartsRef.current = hiddenParts
  const showFileColorsRef = useRef(showFileColors)
  showFileColorsRef.current = showFileColors
  const colorRef = useRef(colorHex)
  const colorMapRef = useRef(colorMap)
  const pickRef = useRef<{ mode: boolean; onPick?: (hex: string) => void }>({ mode: false })
  const [status, setStatus] = useState<'loading' | 'ready' | 'error' | 'too-big'>('loading')
  const [error, setError] = useState('')
  const [wireframe, setWireframe] = useState(false)
  const [autoRotate, setAutoRotate] = useState(
    () => !window.matchMedia('(prefers-reduced-motion: reduce)').matches,
  )
  const [attempt, setAttempt] = useState(0)

  colorRef.current = colorHex
  colorMapRef.current = colorMap
  pickRef.current = { mode: pickMode, onPick: onPickColor }

  const tooBig =
    file.size_bytes > MAX_PREVIEW_BYTES || (file.triangles ?? 0) > MAX_PREVIEW_TRIANGLES

  useEffect(() => {
    if (tooBig) {
      setStatus('too-big')
      return
    }
    const container = stageRef.current
    if (!container) return

    let disposed = false
    let renderer: THREE.WebGLRenderer
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'high-performance' })
    } catch {
      setError('WebGL недоступен в этом браузере')
      setStatus('error')
      return
    }

    setStatus('loading')
    setError('')
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
    renderer.setSize(container.clientWidth || 640, container.clientHeight || 360, false)
    renderer.outputColorSpace = THREE.SRGBColorSpace
    renderer.toneMapping = THREE.ACESFilmicToneMapping
    renderer.toneMappingExposure = 1.12
    renderer.domElement.className = 'viewer-canvas'
    container.appendChild(renderer.domElement)

    const scene = new THREE.Scene()
    const camera = new THREE.PerspectiveCamera(38, 1, 0.1, 10_000)
    camera.position.set(80, 60, 90)

    const controls = new OrbitControls(camera, renderer.domElement)
    controls.enableDamping = true
    controls.dampingFactor = 0.08
    controls.autoRotate = autoRotate
    controls.autoRotateSpeed = 0.9
    controls.minDistance = 0.5

    scene.add(new THREE.AmbientLight(0xffffff, 0.85))
    scene.add(new THREE.HemisphereLight(0xdfe7ff, 0x1a1f2b, 1.9))
    const keyLight = new THREE.DirectionalLight(0xffffff, 2.8)
    keyLight.position.set(70, 120, 90)
    scene.add(keyLight)
    const rimLight = new THREE.DirectionalLight(0x88a2ff, 1.5)
    rimLight.position.set(-90, 40, -70)
    scene.add(rimLight)
    const fillLight = new THREE.DirectionalLight(0xffffff, 0.8)
    fillLight.position.set(20, 30, -80)
    scene.add(fillLight)

    const homePosition = camera.position.clone()
    const homeTarget = controls.target.clone()

    const local: LoadedScene = {
      renderer,
      scene,
      camera,
      controls,
      frame: 0,
      observer: new ResizeObserver(() => undefined),
      homePosition,
      homeTarget,
    }
    sceneRef.current = local

    const resize = () => {
      const width = container.clientWidth
      const height = container.clientHeight
      if (!width || !height) return
      renderer.setSize(width, height, false)
      camera.aspect = width / height
      camera.updateProjectionMatrix()
    }
    local.observer.disconnect()
    local.observer = new ResizeObserver(resize)
    local.observer.observe(container)
    resize()

    const animate = () => {
      if (disposed) return
      local.frame = requestAnimationFrame(animate)
      controls.update()
      renderer.render(scene, camera)
    }
    animate()

    const addGrid = (size: number) => {
      const grid = new THREE.GridHelper(size, 24, 0x48536b, 0x2b3242)
      grid.position.y = 0
      scene.add(grid)
    }

    const palette = buildPalette(file)
    const raycaster = new THREE.Raycaster()
    const pointer = new THREE.Vector2()
    let downX = 0
    let downY = 0

    const onPointerDown = (event: PointerEvent) => {
      downX = event.clientX
      downY = event.clientY
    }

    const onPointerUp = (event: PointerEvent) => {
      if (!pickRef.current.mode || event.button !== 0) return
      if (Math.hypot(event.clientX - downX, event.clientY - downY) > 6) return
      const rect = renderer.domElement.getBoundingClientRect()
      if (!rect.width || !rect.height) return
      pointer.set(
        ((event.clientX - rect.left) / rect.width) * 2 - 1,
        -((event.clientY - rect.top) / rect.height) * 2 + 1,
      )
      raycaster.setFromCamera(pointer, camera)
      const hits = raycaster.intersectObjects(meshesRef.current, false)
      if (!hits.length) return

      const hit = hits[0]
      const mesh = hit.object as THREE.Mesh
      const info = meshInfoRef.current.get(mesh)
      if (!info) return

      let hex = info.sourceHex
      if (!hex && info.vertexColors && info.baseColors && typeof hit.faceIndex === 'number') {
        const index = hit.faceIndex * 3
        const base = info.baseColors
        const source = new THREE.Color().setRGB(base[index], base[index + 1], base[index + 2])
        const paletteIndex = nearestPaletteIndex(palette, source)
        if (paletteIndex >= 0) hex = palette[paletteIndex].hex
      }
      if (hex) pickRef.current.onPick?.(hex)
    }

    renderer.domElement.addEventListener('pointerdown', onPointerDown)
    renderer.domElement.addEventListener('pointerup', onPointerUp)

    void fetchModel(file)
      .then((buffer) => loadModelObject(buffer, file.ext))
      .then((object) => {
        if (disposed) {
          object.traverse((child) => {
            if (child instanceof THREE.Mesh) {
              child.geometry.dispose()
              const materials = Array.isArray(child.material) ? child.material : [child.material]
              materials.forEach((material) => material.dispose())
            }
          })
          return
        }

        const box = new THREE.Box3().setFromObject(object)
        const center = box.getCenter(new THREE.Vector3())
        object.position.x -= center.x
        object.position.z -= center.z
        object.position.y -= box.min.y

        const fitted = new THREE.Box3().setFromObject(object)
        const size = fitted.getSize(new THREE.Vector3())
        const maxDim = Math.max(size.x, size.y, size.z, 1)

        const multicolor = palette.length > 1
        const fallback = previewColor(colorRef.current)
        const infoMap = new Map<THREE.Mesh, MeshInfo>()
        const meshes: THREE.Mesh[] = []

        object.traverse((child) => {
          if (!(child instanceof THREE.Mesh)) return
          const oldMaterials = Array.isArray(child.material) ? child.material : [child.material]
          const previous = oldMaterials[0] as THREE.MeshPhongMaterial | undefined
          const hasVertexColors = Boolean(
            previous?.vertexColors && child.geometry.getAttribute('color'),
          )
          let sourceHex: string | null = null
          if (multicolor && !hasVertexColors && previous?.color instanceof THREE.Color) {
            const index = nearestPaletteIndex(palette, previous.color)
            if (index >= 0) sourceHex = palette[index].hex
          }

          const material = new THREE.MeshStandardMaterial({
            color: fallback.clone(),
            roughness: 0.52,
            metalness: 0.03,
            wireframe,
          })
          if (hasVertexColors) {
            material.vertexColors = true
            material.color.set(0xffffff)
          }

          const colorAttribute = child.geometry.getAttribute('color') as THREE.BufferAttribute | undefined
          const info: MeshInfo = {
            sourceHex,
            vertexColors: hasVertexColors,
            baseColors:
              hasVertexColors && colorAttribute
                ? Float32Array.from(colorAttribute.array as ArrayLike<number>)
                : undefined,
          }

          oldMaterials.forEach((oldMaterial) => oldMaterial.dispose())
          child.material = material
          infoMap.set(child, info)
          meshes.push(child)
        })

        meshesRef.current = meshes
        meshInfoRef.current = infoMap
        meshes.forEach((mesh) => {
          const info = infoMap.get(mesh)
          if (info)
            applyMeshColor(
              mesh,
              info,
              palette,
              colorMapRef.current,
              fallback,
              !showFileColorsRef.current,
            )
        })
        if (showFileColorsRef.current) {
          applyPartColors(object, file, colorMapRef.current)
        }

        scene.add(object)
        rootObjectRef.current = object
        const hidden = new Set(hiddenPartsRef.current)
        object.children.forEach((child, index) => {
          child.visible = !hidden.has(index)
        })
        addGrid(maxDim * 3.2)

        camera.near = Math.max(0.05, maxDim / 2000)
        camera.far = Math.max(2000, maxDim * 80)
        camera.position.set(maxDim * 1.75, maxDim * 1.3, maxDim * 2.05)
        camera.updateProjectionMatrix()

        controls.target.set(0, Math.max(size.y / 2, maxDim * 0.15), 0)
        controls.minDistance = Math.max(0.4, maxDim * 0.35)
        controls.maxDistance = maxDim * 12
        controls.update()

        local.homePosition.copy(camera.position)
        local.homeTarget.copy(controls.target)
        setStatus('ready')
      })
      .catch((loadError: unknown) => {
        if (disposed) return
        setError(loadError instanceof Error ? loadError.message : 'Не удалось загрузить модель')
        setStatus('error')
      })

    return () => {
      disposed = true
      cancelAnimationFrame(local.frame)
      local.observer.disconnect()
      renderer.domElement.removeEventListener('pointerdown', onPointerDown)
      renderer.domElement.removeEventListener('pointerup', onPointerUp)
      controls.dispose()
      scene.traverse((child) => {
        if (child instanceof THREE.Mesh) {
          child.geometry.dispose()
          const materials = Array.isArray(child.material) ? child.material : [child.material]
          materials.forEach((material) => material.dispose())
        }
      })
      renderer.dispose()
      renderer.forceContextLoss()
      renderer.domElement.remove()
      sceneRef.current = null
      rootObjectRef.current = null
      meshesRef.current = []
      meshInfoRef.current = new Map()
    }
    // wireframe участвует только в первичной сборке; дальше обновляется отдельным эффектом
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [file.id, attempt, tooBig])

  useEffect(() => {
    if (status !== 'ready') return
    const palette = buildPalette(file)
    const fallback = previewColor(colorHex)
    meshesRef.current.forEach((mesh) => {
      const info = meshInfoRef.current.get(mesh)
      if (info)
        applyMeshColor(mesh, info, palette, colorMap, fallback, !showFileColors)
    })
  }, [colorHex, colorMap, showFileColors, status, file])

  useEffect(() => {
    const object = rootObjectRef.current
    if (!object || status !== 'ready') return
    if (showFileColors) applyPartColors(object, file, colorMap)
  }, [colorMap, showFileColors, status, file])

  useEffect(() => {
    if (status !== 'ready') return
    meshesRef.current.forEach((mesh) => {
      const info = meshInfoRef.current.get(mesh)
      const material = mesh.material
      if (!info || !(material instanceof THREE.MeshStandardMaterial)) return
      if (activeColor && info.sourceHex === activeColor.toLowerCase()) {
        material.emissive.copy(material.color).multiplyScalar(0.45)
      } else {
        material.emissive.setRGB(0, 0, 0)
      }
    })
  }, [activeColor, colorMap, status])

  useEffect(() => {
    const object = rootObjectRef.current
    if (!object || status !== 'ready') return
    const hidden = new Set(hiddenParts)
    object.children.forEach((child, index) => {
      child.visible = !hidden.has(index)
    })
  }, [hiddenParts, status])

  useEffect(() => {
    meshesRef.current.forEach((mesh) => {
      const materials = Array.isArray(mesh.material) ? mesh.material : [mesh.material]
      materials.forEach((material) => {
        if ('wireframe' in material) {
          ;(material as THREE.MeshStandardMaterial).wireframe = wireframe
          material.needsUpdate = true
        }
      })
    })
  }, [wireframe, status])

  useEffect(() => {
    const controls = sceneRef.current?.controls
    if (controls) controls.autoRotate = autoRotate
  }, [autoRotate, status])

  useEffect(() => {
    const renderer = sceneRef.current?.renderer
    if (!renderer) return
    renderer.domElement.style.cursor = pickMode ? 'crosshair' : ''
    return () => {
      renderer.domElement.style.cursor = ''
    }
  }, [pickMode, status])

  const resetView = useCallback(() => {
    const bundle = sceneRef.current
    if (!bundle) return
    bundle.camera.position.copy(bundle.homePosition)
    bundle.controls.target.copy(bundle.homeTarget)
    bundle.controls.update()
  }, [])

  const toggleFullscreen = useCallback(() => {
    const element = frameRef.current
    if (!element) return
    if (document.fullscreenElement) {
      void document.exitFullscreen()
    } else {
      void element.requestFullscreen?.()
    }
  }, [])

  const colorCount = file.colors?.length ?? 0

  return (
    <div ref={frameRef} className={`viewer-frame ${compact ? 'viewer-compact' : ''} ${className}`}>
      <div ref={stageRef} className="viewer-stage">
        {status === 'loading' ? (
          <div className="viewer-overlay">
            <span className="spinner" />
            <span>Загружаем модель…</span>
          </div>
        ) : null}

        {status === 'too-big' ? (
          <div className="viewer-overlay viewer-message">
            <CubeIcon size={30} />
            <strong>Модель большая для онлайн-просмотра</strong>
            <span>
              {formatFileSize(file.size_bytes)} · {file.triangles ?? 'нет'} треугольников. Скачайте файл, его
              проверит оператор.
            </span>
            <a className="btn btn-soft btn-sm" href={filesApi.contentUrl(file.id)} download>
              <DownloadIcon size={16} /> Скачать файл
            </a>
          </div>
        ) : null}

        {status === 'error' ? (
          <div className="viewer-overlay viewer-message">
            <AlertIcon size={28} />
            <strong>Предпросмотр недоступен</strong>
            <span>{error}</span>
            <button type="button" className="btn btn-soft btn-sm" onClick={() => setAttempt((value) => value + 1)}>
              Попробовать снова
            </button>
          </div>
        ) : null}

        {status === 'ready' ? (
          <>
            <div className="viewer-meta">
              <span className="viewer-file">{file.orig_filename}</span>
              <span className="viewer-dim">{formatDimensions(file.bbox)}</span>
            </div>
            <div className="viewer-toolbar">
              {onPickColor && onTogglePickMode ? (
                <button
                  type="button"
                  className={`viewer-tool${pickMode ? ' is-active' : ''}`}
                  onClick={onTogglePickMode}
                  title={pickMode ? 'Выключить выбор цвета' : 'Выбрать цвет на модели'}
                  aria-label={pickMode ? 'Выключить выбор цвета' : 'Выбрать цвет на модели'}
                  aria-pressed={pickMode}
                >
                  <DropperIcon size={17} />
                </button>
              ) : null}
              <button
                type="button"
                className={`viewer-tool${autoRotate ? ' is-active' : ''}`}
                onClick={() => setAutoRotate((value) => !value)}
                title="Автовращение"
                aria-label="Автовращение"
                aria-pressed={autoRotate}
              >
                <RotateIcon size={17} />
              </button>
              <button
                type="button"
                className={`viewer-tool${wireframe ? ' is-active' : ''}`}
                onClick={() => setWireframe((value) => !value)}
                title="Каркас"
                aria-label="Каркас"
                aria-pressed={wireframe}
              >
                <WireframeIcon size={17} />
              </button>
              <button type="button" className="viewer-tool" onClick={resetView} title="Сбросить вид" aria-label="Сбросить вид">
                <CubeIcon size={17} />
              </button>
              <button type="button" className="viewer-tool" onClick={toggleFullscreen} title="На весь экран" aria-label="На весь экран">
                <ExpandIcon size={17} />
              </button>
            </div>
            {!compact && showHint ? (
              <div className="viewer-hint">
                {pickMode
                  ? 'Клик по детали: выбрать цвет'
                  : 'ЛКМ: вращать · колесо: масштаб · ПКМ: сдвиг'}
              </div>
            ) : null}
          </>
        ) : null}
      </div>
      {!compact ? (
        <div className="viewer-foot">
          <span>
            {formatFileSize(file.size_bytes)}
            {file.triangles ? ` · ${file.triangles.toLocaleString('ru-RU')} треуг.` : ''}
            {file.volume_mm3 ? ` · ${(file.volume_mm3 / 1000).toFixed(1)} см³` : ''}
            {colorCount > 1
              ? ` · ${colorCount} ${plural(colorCount, 'цвет', 'цвета', 'цветов')}`
              : ''}
          </span>
          {file.watertight === false ? <span className="viewer-warn">меш не замкнут</span> : null}
        </div>
      ) : null}
    </div>
  )
}
