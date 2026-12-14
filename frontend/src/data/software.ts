export type SoftwareCategoryCode =
  | 'cad'
  | 'modeling'
  | 'bim'
  | 'rendering'
  | 'engines'
  | 'printing'
  | 'design'

export interface SoftwareCategory {
  code: SoftwareCategoryCode
  label: string
}

export const SOFTWARE_CATEGORIES: SoftwareCategory[] = [
  { code: 'cad', label: 'CAD и инженерия' },
  { code: 'modeling', label: '3D-моделирование и скульптинг' },
  { code: 'bim', label: 'Архитектура и BIM' },
  { code: 'rendering', label: 'Рендеринг и визуализация' },
  { code: 'engines', label: 'Игровые движки' },
  { code: 'printing', label: '3D-печать и слайсеры' },
  { code: 'design', label: 'Текстурирование и дизайн' },
]

export interface Software {
  slug: string
  name: string
  category: SoftwareCategoryCode
  /** Slug файла логотипа в assets/software, если отличается от slug. */
  logo?: string
  aliases?: string[]
}

/**
 * Каталог программ для выбора специализаций моделиста.
 * Логотипы лежат локально в assets/software и взяты из каталога theSVG.
 */
export const SOFTWARE_CATALOG: Software[] = [
  // CAD и инженерное проектирование
  { slug: 'fusion-360', name: 'Autodesk Fusion 360', category: 'cad', aliases: ['Fusion 360', 'Fusion'] },
  { slug: 'autodesk-inventor', name: 'Autodesk Inventor', category: 'cad', aliases: ['Inventor'] },
  { slug: 'freecad', name: 'FreeCAD', category: 'cad' },
  { slug: 'autocad', name: 'AutoCAD', category: 'cad' },
  { slug: 'solidworks', name: 'SolidWorks', category: 'cad', aliases: ['SOLIDWORKS'] },
  { slug: 'catia', name: 'CATIA', category: 'cad' },
  { slug: 'ptc-creo', name: 'PTC Creo', category: 'cad', aliases: ['Creo', 'Creo Parametric'] },
  { slug: 'siemens-nx', name: 'Siemens NX', category: 'cad', aliases: ['NX'] },
  { slug: 'solid-edge', name: 'Solid Edge', category: 'cad' },
  { slug: 'onshape', name: 'Onshape', category: 'cad' },
  { slug: 'shapr3d', name: 'Shapr3D', category: 'cad' },
  { slug: 'rhinoceros', name: 'Rhino 3D', category: 'cad', logo: 'rhinoceros', aliases: ['Rhinoceros', 'Rhinoceros 3D', 'Rhino'] },
  { slug: 'bricscad', name: 'BricsCAD', category: 'cad' },
  { slug: 'openscad', name: 'OpenSCAD', category: 'cad' },
  { slug: 'solvespace', name: 'SolveSpace', category: 'cad' },
  { slug: 'tinkercad', name: 'Tinkercad', category: 'cad' },
  { slug: 'alibre-design', name: 'Alibre Design', category: 'cad', aliases: ['Alibre'] },

  // 3D-моделирование и скульптинг
  { slug: 'blender', name: 'Blender', category: 'modeling' },
  { slug: 'sketchup', name: 'SketchUp', category: 'modeling' },
  { slug: '3ds-max', name: 'Autodesk 3ds Max', category: 'modeling', logo: 'threedsmax', aliases: ['3ds Max', '3dsmax'] },
  { slug: 'maya', name: 'Autodesk Maya', category: 'modeling', logo: 'autodesk-maya', aliases: ['Maya'] },
  { slug: 'cinema-4d', name: 'Cinema 4D', category: 'modeling', aliases: ['C4D'] },
  { slug: 'zbrush', name: 'ZBrush', category: 'modeling' },
  { slug: 'modo', name: 'Modo', category: 'modeling' },
  { slug: 'houdini', name: 'Houdini', category: 'modeling' },
  { slug: '3dcoat', name: '3DCoat', category: 'modeling' },
  { slug: 'nomad-sculpt', name: 'Nomad Sculpt', category: 'modeling' },
  { slug: 'sculptris', name: 'Sculptris', category: 'modeling' },
  { slug: 'wings-3d', name: 'Wings 3D', category: 'modeling' },
  { slug: 'magicavoxel', name: 'MagicaVoxel', category: 'modeling' },
  { slug: 'meshmixer', name: 'Meshmixer', category: 'modeling' },
  { slug: 'plasticity', name: 'Plasticity', category: 'modeling' },
  { slug: 'marmoset-toolbag', name: 'Marmoset Toolbag', category: 'modeling' },

  // Архитектура и BIM
  { slug: 'revit', name: 'Autodesk Revit', category: 'bim', logo: 'autodesk-revit', aliases: ['Revit'] },
  { slug: 'archicad', name: 'Archicad', category: 'bim' },
  { slug: 'vectorworks', name: 'Vectorworks', category: 'bim' },
  { slug: 'chief-architect', name: 'Chief Architect', category: 'bim' },
  { slug: 'allplan', name: 'Allplan', category: 'bim' },
  { slug: 'tekla-structures', name: 'Tekla Structures', category: 'bim', aliases: ['Tekla'] },
  { slug: 'microstation', name: 'Bentley MicroStation', category: 'bim', logo: 'microstation', aliases: ['MicroStation'] },
  { slug: 'civil-3d', name: 'Autodesk Civil 3D', category: 'bim', aliases: ['Civil 3D'] },
  { slug: 'bimx', name: 'ArchiCAD BIMx', category: 'bim', aliases: ['BIMx'] },
  { slug: 'infraworks', name: 'Autodesk InfraWorks', category: 'bim', aliases: ['InfraWorks'] },

  // Рендеринг и визуализация
  { slug: 'keyshot', name: 'KeyShot', category: 'rendering' },
  { slug: 'v-ray', name: 'V-Ray', category: 'rendering' },
  { slug: 'corona-renderer', name: 'Corona Renderer', category: 'rendering' },
  { slug: 'lumion', name: 'Lumion', category: 'rendering' },
  { slug: 'd5-render', name: 'D5 Render', category: 'rendering' },
  { slug: 'enscape', name: 'Enscape', category: 'rendering' },
  { slug: 'twinmotion', name: 'Twinmotion', category: 'rendering' },
  { slug: 'octane-render', name: 'OctaneRender', category: 'rendering', aliases: ['Octane Render'] },
  { slug: 'redshift', name: 'Redshift', category: 'rendering' },
  { slug: 'arnold', name: 'Arnold Renderer', category: 'rendering', aliases: ['Arnold'] },
  { slug: 'renderman', name: 'RenderMan', category: 'rendering' },

  // Игровые движки
  { slug: 'unity', name: 'Unity', category: 'engines' },
  { slug: 'unreal-engine', name: 'Unreal Engine', category: 'engines' },
  { slug: 'godot', name: 'Godot', category: 'engines' },
  { slug: 'cryengine', name: 'CRYENGINE', category: 'engines' },
  { slug: 'o3de', name: 'O3DE', category: 'engines' },
  { slug: 'stride', name: 'Stride', category: 'engines' },

  // 3D-печать и слайсеры
  { slug: 'ultimaker-cura', name: 'Ultimaker Cura', category: 'printing', logo: 'ultimaker-badge', aliases: ['Cura'] },
  { slug: 'prusaslicer', name: 'PrusaSlicer', category: 'printing', logo: 'prusa-research' },
  { slug: 'bambu-studio', name: 'Bambu Studio', category: 'printing', logo: 'bambu-lab', aliases: ['Bambu Lab'] },
  { slug: 'orcaslicer', name: 'OrcaSlicer', category: 'printing' },
  { slug: 'simplify3d', name: 'Simplify3D', category: 'printing' },
  { slug: 'ideamaker', name: 'ideaMaker', category: 'printing' },
  { slug: 'chitubox', name: 'Chitubox', category: 'printing' },
  { slug: 'lychee-slicer', name: 'Lychee Slicer', category: 'printing', logo: 'lychee', aliases: ['Lychee'] },
  { slug: 'meshlab', name: 'MeshLab', category: 'printing' },
  { slug: 'netfabb', name: 'Netfabb', category: 'printing' },

  // Текстурирование и дизайн
  { slug: 'substance-3d-painter', name: 'Adobe Substance 3D Painter', category: 'design', aliases: ['Substance 3D Painter', 'Substance Painter'] },
  { slug: 'substance-3d-designer', name: 'Adobe Substance 3D Designer', category: 'design', aliases: ['Substance 3D Designer', 'Substance Designer'] },
  { slug: 'substance-3d-sampler', name: 'Adobe Substance 3D Sampler', category: 'design', aliases: ['Substance 3D Sampler', 'Substance Sampler'] },
  { slug: 'substance-3d-stager', name: 'Adobe Substance 3D Stager', category: 'design', aliases: ['Substance 3D Stager', 'Substance Stager'] },
  { slug: 'adobe-dimension', name: 'Adobe Dimension', category: 'design' },
  { slug: 'marvelous-designer', name: 'Marvelous Designer', category: 'design' },
  { slug: 'clo-3d', name: 'CLO 3D', category: 'design', aliases: ['CLO'] },
  { slug: 'quixel-mixer', name: 'Quixel Mixer', category: 'design' },
  { slug: 'realitycapture', name: 'RealityCapture', category: 'design' },
  { slug: 'metashape', name: 'Agisoft Metashape', category: 'design', aliases: ['Metashape'] },
]

const LOGO_SOURCES = import.meta.glob('../assets/software/*.svg', {
  eager: true,
  query: '?url',
  import: 'default',
}) as Record<string, string>

export function softwareLogo(software: Software): string | undefined {
  const slug = software.logo ?? software.slug
  return LOGO_SOURCES[`../assets/software/${slug}.svg`]
}

const SOFTWARE_BY_NAME = new Map<string, Software>()
for (const software of SOFTWARE_CATALOG) {
  SOFTWARE_BY_NAME.set(software.name.toLowerCase(), software)
  SOFTWARE_BY_NAME.set(software.slug.toLowerCase(), software)
  for (const alias of software.aliases ?? []) {
    SOFTWARE_BY_NAME.set(alias.toLowerCase(), software)
  }
}

export function findSoftware(value: string): Software | undefined {
  return SOFTWARE_BY_NAME.get(value.trim().toLowerCase())
}

export function categoryLabel(code: SoftwareCategoryCode): string {
  return SOFTWARE_CATEGORIES.find((category) => category.code === code)?.label ?? code
}
