// @vitest-environment jsdom
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup, waitFor } from '@testing-library/react';
import { TitleBar } from '../components/ui/TitleBar';

const mockSetLayoutMode = vi.fn();
const mockConnect = vi.fn();
const mockFetchSettings = vi.fn().mockResolvedValue(undefined);

const storeState = {
  layoutMode: 'cinematic' as 'cinematic' | 'classic' | 'study',
  setLayoutMode: mockSetLayoutMode,
  bridgeStatus: { status: 'connected' },
  apiConfig: { model: 'gemma4:31b-cloud', provider: 'Ollama' },
  connect: mockConnect,
  fetchSettings: mockFetchSettings,
};

vi.mock('../store/useNeuralStore', () => ({
  useNeuralStore: (selector: (s: typeof storeState) => any) => selector(storeState),
  resolveHubUrl: vi.fn().mockResolvedValue('http://127.0.0.1:8000'),
  getAuthHeaders: vi.fn().mockResolvedValue({ Authorization: 'Bearer test-token' }),
  getHubUrl: () => 'http://127.0.0.1:8000',
}));

vi.mock('../utils/tauriBridge', () => ({
  isTauri: false,
  invoke: vi.fn(),
  getCurrentWindow: vi.fn(),
  LogicalSize: vi.fn(),
}));

describe('TitleBar Navigation & Health Pill Interactions', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    storeState.layoutMode = 'cinematic';
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        status: 'healthy',
        llm_provider: 'Ollama',
        llm_model: 'gemma4:31b-cloud',
        llm_fallback: 'gemma4:latest',
        tts_enabled: true,
        tts_voice: 'vivian',
        memory_ok: true,
        rag_available: true,
        bridges: { vision: 'online' },
      }),
    }) as any;
  });

  afterEach(() => {
    cleanup();
  });

  it('toggles layout modes and Study Room button', async () => {
    const onSettings = vi.fn();
    const onToggleSidebar = vi.fn();

    render(
      <TitleBar
        sessionLabel="Calculus"
        showAnimatedAssets={false}
        onSettings={onSettings}
        onToggleSidebar={onToggleSidebar}
      />
    );

    fireEvent.click(screen.getByLabelText('Toggle Sidebar'));
    expect(onToggleSidebar).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByLabelText('Toggle Layout Mode'));
    expect(mockSetLayoutMode).toHaveBeenCalledWith('classic');

    fireEvent.click(screen.getByLabelText('Toggle Study Room Mode'));
    expect(mockSetLayoutMode).toHaveBeenCalledWith('study');
  });

  it('polls /health, opens diagnostic popover, and triggers Reconnect', async () => {
    const onOpenDiagnostics = vi.fn();

    render(
      <TitleBar
        sessionLabel="New chat"
        showAnimatedAssets={false}
        onSettings={vi.fn()}
        onToggleSidebar={vi.fn()}
        onOpenDiagnostics={onOpenDiagnostics}
      />
    );

    await waitFor(() => {
      expect(globalThis.fetch).toHaveBeenCalledWith('http://127.0.0.1:8000/health');
    });

    // Click System Health indicator pill
    const healthBtn = screen.getByTitle(/System Health:/i);
    fireEvent.click(healthBtn);

    expect(screen.getByText('Aiko System Health')).toBeTruthy();
    expect(screen.getByText('Palace + RAG Active')).toBeTruthy();

    fireEvent.click(screen.getByText('Reconnect'));
    await waitFor(() => {
      expect(mockFetchSettings).toHaveBeenCalled();
      expect(mockConnect).toHaveBeenCalledWith('http://127.0.0.1:8000');
    });

    fireEvent.click(screen.getByText(/Open Diagnostics & Performance/i));
    expect(onOpenDiagnostics).toHaveBeenCalledTimes(1);
  });
});
