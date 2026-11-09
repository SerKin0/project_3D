import { useCallback, useEffect, useRef, useState } from 'react'
import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import type { ModelFile } from '../../types'
import { filesApi } from '../../api/client'
import { formatDimensions, formatFileSize } from '../../data/labels'
import { AlertIcon, CubeIcon, DownloadIcon, ExpandIcon, RotateIcon, WireframeIcon } from '../ui/icons'

const MAX_PREVIEW_BYTES = 60 * 1024 * 1024
const MAX_PREVIEW_TRIANGLES = 1_500_000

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

interface Props {
  file: ModelFile
  colorHex?: string
  className?: string
  compact?: boolean
}

async function loadObject(file: ModelFile): Promise<THREE.Object3D> {  const response = await fetch(filesApi.contentUrl(file.id), { credentials: 'include' })
  if (!response.ok) throw new Error('Не удалось скачать файл модели')
  const buffer = await response.arrayBuffer()
  if (buffer.byteLength === 0) throw new Error('Файл пустой')

  const ext = file.ext.toLowerCase()
  if (ext === '.stl') {
    const { STLLoader } = await import('three/addons/loaders/STLLoader.js')
    const geometry = new STLLoader().parse(buffer)
    geometry.computeVertexNormals()
    return new THREE.Mesh(geometry)
  }
  if (ext === '.obj') {
    const { OBJLoader } = await import('three/addons/loaders/OBJLoader.js')
    const text = new TextDecoder().decode(buffer)
    return new OBJLoader().parse(text)
  }
  if (ext === '.3mf') {
    const { ThreeMFLoader } = await import('three/addons/loaders/3MFLoader.js')
    return new ThreeMFLoader().parse(buffer)
  }
  throw new Error(`Предпросмотр для формата ${ext || '—'} не поддерживается`)
}

export function ModelViewer({ file, colorHex = '#8b929e', className = '', compact = false }: Props) {
  const frameRef = useRef<HTMLDivElement>(null)
  const stageRef = useRef<HTMLDivElement>(null)
  const sceneRef = useRef<LoadedScene | null>(null)
  const meshesRef = useRef<THREE.Mesh[]>([])
  const colorRef = useRef(colorHex)
  const [status, setStatus] = useState<'loading' | 'ready' | 'error' | 'too-big'>('loading')
  const [error, setError] = useState('')
  const [wireframe, setWireframe] = useState(false)
  const [autoRotate, setAutoRotate] = useState(true)
  const [attempt, setAttempt] = useState(0)

  colorRef.current = colorHex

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
    controls.autoRotate = true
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

    void loadObject(file)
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

        const meshes: THREE.Mesh[] = []
        const previewColor = new THREE.Color(colorRef.current)
        const hsl = { h: 0, s: 0, l: 0 }
        previewColor.getHSL(hsl)
        if (hsl.l < 0.2) {
          previewColor.setHSL(hsl.h, Math.max(hsl.s, 0.04), 0.34)
        }
        object.traverse((child) => {
          if (child instanceof THREE.Mesh) {
            const oldMaterials = Array.isArray(child.material) ? child.material : [child.material]
            oldMaterials.forEach((material) => material.dispose())
            child.material = new THREE.MeshStandardMaterial({
              color: previewColor,
              roughness: 0.52,
              metalness: 0.03,
              wireframe,
            })
            meshes.push(child)
          }
        })
        meshesRef.current = meshes

        scene.add(object)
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
      meshesRef.current = []
    }
    // wireframe участвует только в первичной сборке; дальше обновляется отдельным эффектом
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [file.id, attempt, tooBig])

  useEffect(() => {
    meshesRef.current.forEach((mesh) => {
      const material = mesh.material as THREE.MeshStandardMaterial
      const nextColor = new THREE.Color(colorHex)
      const hsl = { h: 0, s: 0, l: 0 }
      nextColor.getHSL(hsl)
      if (hsl.l < 0.2) nextColor.setHSL(hsl.h, Math.max(hsl.s, 0.04), 0.34)
      material.color.copy(nextColor)
      material.needsUpdate = true
    })
  }, [colorHex])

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
              {formatFileSize(file.size_bytes)} · {file.triangles ?? '—'} треугольников. Скачайте файл — его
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
              <button
                type="button"
                className={`viewer-tool${autoRotate ? ' is-active' : ''}`}
                onClick={() => setAutoRotate((value) => !value)}
                title="Автовращение"
              >
                <RotateIcon size={17} />
              </button>
              <button
                type="button"
                className={`viewer-tool${wireframe ? ' is-active' : ''}`}
                onClick={() => setWireframe((value) => !value)}
                title="Каркас"
              >
                <WireframeIcon size={17} />
              </button>
              <button type="button" className="viewer-tool" onClick={resetView} title="Сбросить вид">
                <CubeIcon size={17} />
              </button>
              <button type="button" className="viewer-tool" onClick={toggleFullscreen} title="На весь экран">
                <ExpandIcon size={17} />
              </button>
            </div>
            {!compact ? (
              <div className="viewer-hint">ЛКМ — вращать · колесо — масштаб · ПКМ — сдвиг</div>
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
          </span>
          {file.watertight === false ? <span className="viewer-warn">меш не замкнут</span> : null}
        </div>
      ) : null}
    </div>
  )
}
