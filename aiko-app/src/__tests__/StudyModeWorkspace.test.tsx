// @vitest-environment jsdom
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup, waitFor } from '@testing-library/react';
import { StudyModeWorkspace } from '../components/StudyModeWorkspace';

const mockSendMessage = vi.fn();
const mockSetLayoutMode = vi.fn();
const mockUploadFile = vi.fn();

const mockStoreState = {
  sendMessage: mockSendMessage,
  messages: [] as Array<{ role: string; content: string }>,
  streamingContent: '',
  isThinking: false,
  isTalking: false,
  currentEmotion: 'neutral',
  avatarScale: 1,
  setLayoutMode: mockSetLayoutMode,
  uploadFile: mockUploadFile,
};

vi.mock('../store/useNeuralStore', () => ({
  useNeuralStore: () => mockStoreState,
  resolveHubUrl: vi.fn().mockResolvedValue('http://127.0.0.1:8000'),
  getAuthHeaders: vi.fn().mockResolvedValue({ Authorization: 'Bearer test-token' }),
}));

vi.mock('../components/Live2DAvatar', () => ({
  Live2DAvatar: () => <div data-testid="live2d-avatar-stub" />,
}));

vi.mock('katex', () => ({
  default: {
    renderToString: (tex: string) => `<span>${tex}</span>`,
  },
}));

describe('StudyModeWorkspace UI Interactions', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockStoreState.messages = [];
    mockStoreState.streamingContent = '';
    mockUploadFile.mockResolvedValue({ url: '/uploads/notes.md' });

    // Minimal Canvas 2D stub for jsdom
    HTMLCanvasElement.prototype.getContext = vi.fn(() => ({
      clearRect: vi.fn(),
      beginPath: vi.fn(),
      moveTo: vi.fn(),
      lineTo: vi.fn(),
      closePath: vi.fn(),
      stroke: vi.fn(),
      fill: vi.fn(),
      arc: vi.fn(),
      fillText: vi.fn(),
      strokeStyle: '',
      fillStyle: '',
      lineWidth: 1,
      font: '',
    })) as any;
  });

  afterEach(() => {
    cleanup();
  });

  it('switches persona dialogue styles and lesson beats cleanly', () => {
    render(<StudyModeWorkspace />);

    expect(screen.getByText(/Aiko \(Sage\)/i)).toBeTruthy();

    fireEvent.click(screen.getByText(/Lavender/i));
    expect(screen.getByText(/Aiko \(Lavender\)/i)).toBeTruthy();

    fireEvent.click(screen.getByText(/Rose/i));
    expect(screen.getByText(/Aiko \(Rose\)/i)).toBeTruthy();

    const scrubber = screen.getByLabelText('Lesson Progress') as HTMLInputElement;
    fireEvent.change(scrubber, { target: { value: '0' } });
    expect(screen.getByText(/Beat 1 \/ 4/i)).toBeTruthy();
  });

  it('parses <study_plot preset="wave" /> from live streaming and strips tag from captions', async () => {
    mockStoreState.streamingContent =
      'Let us look at an oscillating wave! <study_plot preset="wave" />';

    render(<StudyModeWorkspace />);

    // Select preset should auto-switch to wave
    const presetSelect = screen.getByLabelText('3D Surface Preset') as HTMLSelectElement;
    await waitFor(() => {
      expect(presetSelect.value).toBe('wave');
    });

    // Trigger live reply display via Ask Aiko input
    const input = screen.getByPlaceholderText('Ask Aiko about this step...');
    fireEvent.change(input, { target: { value: 'Show me a wave' } });
    fireEvent.keyDown(input, { key: 'Enter' });

    expect(mockSendMessage).toHaveBeenCalledWith(
      expect.stringContaining('Show me a wave')
    );

    await waitFor(() => {
      expect(screen.getByText(/Let us look at an oscillating wave!/i)).toBeTruthy();
    });
    expect(screen.queryByText(/<study_plot/i)).toBeNull();

    // Back to Lesson button returns to curated beat script
    fireEvent.click(screen.getByText('Back to Lesson'));
    expect(screen.getByText(/sweetheart/i)).toBeTruthy();
  });

  it('reads .md slide text locally on upload and evaluates Feynman feedback', async () => {
    const { container } = render(<StudyModeWorkspace />);

    // Open My Slides tab
    fireEvent.click(screen.getByText(/My Slides/i));
    const fileInput = container.querySelector('input[type="file"]') as HTMLInputElement;
    expect(fileInput).toBeTruthy();

    const mdFile = new File(['# Linear Algebra\nEigenvalues capture scaling.'], 'linalg.md', {
      type: 'text/markdown',
    });
    Object.defineProperty(mdFile, 'text', {
      value: vi.fn().mockResolvedValue('# Linear Algebra\nEigenvalues capture scaling.'),
    });

    fireEvent.change(fileInput, { target: { files: [mdFile] } });

    await waitFor(() => {
      expect(mockUploadFile).toHaveBeenCalledWith(mdFile);
      expect(mockSendMessage).toHaveBeenCalledWith(
        expect.stringContaining('[Study Room Slide Attached: linalg.md]')
      );
      expect(mockSendMessage).toHaveBeenCalledWith(
        expect.stringContaining('Eigenvalues capture scaling.')
      );
    });

    // Open Tell It to Aiko tab and test Feynman evaluation
    fireEvent.click(screen.getByText(/Tell It to Aiko/i));
    const feynmanBox = screen.getByPlaceholderText(/Explain why the plane only touches/i);
    fireEvent.change(feynmanBox, {
      target: { value: 'The slope matches both partial derivatives at P.' },
    });
    fireEvent.click(screen.getByText('Submit Explanation'));

    expect(screen.getByText(/Spot on, sweetheart!/i)).toBeTruthy();
  });
});
