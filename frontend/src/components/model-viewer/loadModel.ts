import * as THREE from 'three'

/** Освободить геометрию и материалы дерева объектов. */
export function disposeObject(object: THREE.Object3D): void {
  object.traverse((child) => {
    if (!(child instanceof THREE.Mesh)) return
    child.geometry.dispose()
    const materials = Array.isArray(child.material) ? child.material : [child.material]
    materials.forEach((material) => material.dispose())
  })
}

interface ThreeMfArchive {
  unzipSync: (data: Uint8Array) => Record<string, Uint8Array>
  zipSync: (data: Record<string, Uint8Array>) => Uint8Array
}

/**
 * Часть экспортёров пишет 3MF без `_rels/.rels`, хотя геометрия корректна.
 * ThreeMFLoader без этого файла отказывается открывать архив.
 */
async function ensure3mfRelationships(buffer: ArrayBuffer): Promise<ArrayBuffer> {
  let fflate: ThreeMfArchive
  try {
    fflate = (await import('three/addons/libs/fflate.module.js')) as ThreeMfArchive
  } catch {
    return buffer
  }

  let files: Record<string, Uint8Array>
  try {
    files = fflate.unzipSync(new Uint8Array(buffer))
  } catch {
    return buffer
  }

  const names = Object.keys(files)
  if (names.some((name) => /(^|\/)_rels\/\.rels$/i.test(name))) return buffer

  const modelPart =
    names.find((name) => /^3D\/[^/]+\.model$/i.test(name)) ??
    names.find((name) => name.toLowerCase().endsWith('.model'))
  if (!modelPart) return buffer

  const rels = [
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">',
    `<Relationship Target="/${modelPart}" Id="rel0" `,
    'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>',
    '</Relationships>',
  ].join('')
  files['_rels/.rels'] = new TextEncoder().encode(rels)

  try {
    const zipped = fflate.zipSync(files)
    return zipped.buffer.slice(zipped.byteOffset, zipped.byteOffset + zipped.byteLength) as ArrayBuffer
  } catch {
    return buffer
  }
}

/** Разобрать STL/OBJ/3MF из буфера в объект Three.js. */
export async function loadModelObject(buffer: ArrayBuffer, ext: string): Promise<THREE.Object3D> {
  const extension = ext.toLowerCase()
  if (extension === '.stl') {
    const { STLLoader } = await import('three/addons/loaders/STLLoader.js')
    const geometry = new STLLoader().parse(buffer)
    geometry.computeVertexNormals()
    return new THREE.Mesh(geometry)
  }
  if (extension === '.obj') {
    const { OBJLoader } = await import('three/addons/loaders/OBJLoader.js')
    const text = new TextDecoder().decode(buffer)
    return new OBJLoader().parse(text)
  }
  if (extension === '.3mf') {
    const { ThreeMFLoader } = await import('three/addons/loaders/3MFLoader.js')
    const prepared = await ensure3mfRelationships(buffer)
    return new ThreeMFLoader().parse(prepared)
  }
  throw new Error(`Предпросмотр для формата ${extension || 'неизвестного'} не поддерживается`)
}
