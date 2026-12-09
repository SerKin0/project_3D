import * as THREE from 'three'
import { disposeObject, loadModelObject } from './loadModel'
import { THUMBNAIL_HEIGHT, THUMBNAIL_WIDTH } from './thumbnailLimits'

/** Превью должно оставаться лёгким: 200 КБ — верхняя граница для PNG. */
const MAX_PNG_BYTES = 200 * 1024

/**
 * Рендерит PNG-скриншот модели из стартовой позиции просмотрщика.
 * Возвращает null, если WebGL недоступен или модель пустая.
 */
export async function renderModelThumbnail(
  buffer: ArrayBuffer,
  ext: string,
): Promise<Blob | null> {
  if (buffer.byteLength === 0) return null

  let object: THREE.Object3D | null = null
  let renderer: THREE.WebGLRenderer | null = null

  try {
    const model = await loadModelObject(buffer, ext)
    object = model

    const canvas = document.createElement('canvas')
    canvas.width = THUMBNAIL_WIDTH
    canvas.height = THUMBNAIL_HEIGHT

    renderer = new THREE.WebGLRenderer({
      antialias: true,
      alpha: true,
      preserveDrawingBuffer: true,
      powerPreference: 'low-power',
    })
    renderer.setPixelRatio(1)
    renderer.setSize(THUMBNAIL_WIDTH, THUMBNAIL_HEIGHT, false)
    renderer.outputColorSpace = THREE.SRGBColorSpace
    renderer.toneMapping = THREE.ACESFilmicToneMapping
    renderer.toneMappingExposure = 1.12
    renderer.setClearColor(0x000000, 0)

    const scene = new THREE.Scene()
    scene.add(new THREE.AmbientLight(0xffffff, 1.1))
    scene.add(new THREE.HemisphereLight(0xdfe7ff, 0x1a1f2b, 1.9))

    const keyLight = new THREE.DirectionalLight(0xffffff, 2.8)
    keyLight.position.set(70, 120, 90)
    scene.add(keyLight)

    const rimLight = new THREE.DirectionalLight(0x88a2ff, 1.5)
    rimLight.position.set(-90, 40, -70)
    scene.add(rimLight)

    // Те же стартовые преобразования, что и у ModelViewer.
    const sourceBox = new THREE.Box3().setFromObject(model)
    const center = sourceBox.getCenter(new THREE.Vector3())
    model.position.x -= center.x
    model.position.z -= center.z
    model.position.y -= sourceBox.min.y

    // Цветной 3MF сохраняет палитру и в миниатюре, одноцветные модели остаются нейтральными.
    const seen = new Set<string>()
    model.traverse((child) => {
      if (!(child instanceof THREE.Mesh)) return
      const material = Array.isArray(child.material) ? child.material[0] : child.material
      if (!material) return
      if ('vertexColors' in material && material.vertexColors) {
        seen.add('vertex')
      } else if ('color' in material && material.color instanceof THREE.Color) {
        seen.add(material.color.getHexString())
      }
    })
    const multicolor = seen.size > 1 || seen.has('vertex')

    model.traverse((child) => {
      if (!(child instanceof THREE.Mesh)) return
      const oldMaterials = Array.isArray(child.material) ? child.material : [child.material]
      const previous = oldMaterials[0] as THREE.MeshPhongMaterial | undefined
      const vertexColors = Boolean(previous?.vertexColors && child.geometry.getAttribute('color'))
      const baseColor = previous?.color instanceof THREE.Color ? previous.color.clone() : new THREE.Color(0x8b929e)
      oldMaterials.forEach((material) => material.dispose())
      child.material = new THREE.MeshStandardMaterial({
        color: vertexColors ? 0xffffff : multicolor ? baseColor : new THREE.Color(0x8b929e),
        vertexColors,
        roughness: 0.55,
        metalness: 0.02,
      })
    })

    scene.add(model)

    const box = new THREE.Box3().setFromObject(model)
    const size = box.getSize(new THREE.Vector3())
    const maxDim = Math.max(size.x, size.y, size.z, 1)

    const camera = new THREE.PerspectiveCamera(
      38,
      THUMBNAIL_WIDTH / THUMBNAIL_HEIGHT,
      Math.max(0.05, maxDim / 2000),
      Math.max(2000, maxDim * 80),
    )
    camera.position.set(maxDim * 1.75, maxDim * 1.3, maxDim * 2.05)
    camera.lookAt(0, Math.max(size.y / 2, maxDim * 0.15), 0)
    camera.updateProjectionMatrix()

    renderer.render(scene, camera)

    const context = canvas.getContext('2d')
    if (!context) return null
    context.clearRect(0, 0, THUMBNAIL_WIDTH, THUMBNAIL_HEIGHT)
    context.drawImage(renderer.domElement, 0, 0, THUMBNAIL_WIDTH, THUMBNAIL_HEIGHT)

    const png = await new Promise<Blob | null>((resolve) => {
      canvas.toBlob(resolve, 'image/png')
    })
    if (!png || png.size === 0 || png.size > MAX_PNG_BYTES) return null
    return png
  } catch {
    return null
  } finally {
    if (object) disposeObject(object)
    if (renderer) {
      renderer.dispose()
      renderer.forceContextLoss()
    }
  }
}
