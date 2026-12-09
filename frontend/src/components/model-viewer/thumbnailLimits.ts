export const THUMBNAIL_WIDTH = 140
export const THUMBNAIL_HEIGHT = 110

/** Те же лимиты, что у 3D-просмотрщика: большие модели не рендерим в браузере. */
export const THUMBNAIL_MAX_SOURCE_BYTES = 60 * 1024 * 1024
export const THUMBNAIL_MAX_TRIANGLES = 1_500_000
/** Для старых файлов превью догружаем с сервера только в разумных пределах. */
export const THUMBNAIL_BACKFILL_BYTES = 25 * 1024 * 1024
