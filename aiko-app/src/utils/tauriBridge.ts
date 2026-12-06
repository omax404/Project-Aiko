import { invoke as tauriInvoke } from '@tauri-apps/api/core';
import { getCurrentWindow, Window, LogicalSize } from '@tauri-apps/api/window';
import { emit as tauriEmit, listen as tauriListen } from '@tauri-apps/api/event';

export const isTauri =
  typeof window !== 'undefined' &&
  (!!(window as any).__TAURI__ || !!(window as any).__TAURI_INTERNALS__);

/**
 * Safe invoke helper that checks if running under Tauri before calling Tauri IPC.
 */
export async function safeInvoke<T = any>(cmd: string, args?: Record<string, unknown>): Promise<T | null> {
  if (!isTauri) return null;
  return tauriInvoke<T>(cmd, args);
}

export {
  tauriInvoke as invoke,
  getCurrentWindow,
  Window,
  LogicalSize,
  tauriEmit as emit,
  tauriListen as listen,
};
