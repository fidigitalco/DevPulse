/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_BASE_URL?: string
  /** YouTube, Vimeo or Loom link shown as the walkthrough video on the Help page. */
  readonly VITE_HELP_VIDEO_URL?: string
  readonly VITE_TELEGRAM_BOT_USERNAME?: string
}
interface ImportMeta {
  readonly env: ImportMetaEnv
}
