/**
 * Tauri v2 IPC bootstrap bridge with clean loopback browser fallback.
 * Never persists plaintext secrets or bypasses backend DPAPI/Fernet storage.
 */

import { TokenResponseSchema } from '@aiko/contracts';

export interface HubBootstrap {
  baseUrl: string;
  wsUrl: string;
  token: string;
  isAdmin: boolean;
}

interface TauriBootstrapPayload {
  host: string;
  port: number;
  token: string;
}

interface TauriInternals {
  invoke?: <T>(cmd: string, args?: Record<string, unknown>) => Promise<T>;
}

export async function resolveHubBootstrap(fallbackPort = 8000): Promise<HubBootstrap> {
  const win = window as unknown as { __TAURI_INTERNALS__?: TauriInternals };
  if (win.__TAURI_INTERNALS__?.invoke) {
    const ipc = await win.__TAURI_INTERNALS__.invoke<TauriBootstrapPayload>('read_hub_bootstrap');
    const host = ipc.host || '127.0.0.1';
    return {
      baseUrl: `http://${host}:${ipc.port}`,
      wsUrl: `ws://${host}:${ipc.port}/ws`,
      token: ipc.token,
      isAdmin: true,
    };
  }

  const baseUrl = `http://127.0.0.1:${fallbackPort}`;
  const resp = await fetch(`${baseUrl}/token`);
  if (!resp.ok) {
    throw new Error(`Hub token bootstrap failed (${resp.status})`);
  }
  const parsed = TokenResponseSchema.parse(await resp.json());
  return {
    baseUrl,
    wsUrl: `ws://127.0.0.1:${fallbackPort}/ws`,
    token: parsed.token,
    isAdmin: parsed.is_admin,
  };
}
