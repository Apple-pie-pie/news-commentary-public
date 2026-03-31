interface ImportMetaEnv {
  readonly VITE_API_BASE?: string;
  readonly VITE_HOST?: string;
  readonly VITE_PORT?: string;
  readonly VITE_PREVIEW_PORT?: string;
  readonly DEV: boolean;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}