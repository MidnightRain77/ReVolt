/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** "true" when the stack runs with DEMO_MODE (synthetic fleet); shows the badge. */
  readonly VITE_DEMO_MODE?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
