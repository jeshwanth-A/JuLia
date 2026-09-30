"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import { SearchableDropdown } from "@/components/ui/SearchableDropdown";
import { SettingsTab } from "@/components/workspace/SettingsTab";
import { ViewsTab } from "@/components/workspace/ViewsTab";
import {
  SETTINGS_CHANGED_EVENT,
  type SettingsChangedDetail,
} from "@/components/workspace/WorkspaceEventContexts";
import { getAtPath, publishSettingsChanged } from "@/components/workspace/settings/settingsUtils";
import {
  DEFAULT_QUERY_KEYBOARD_SHORTCUTS,
  shortcutFromKeyboardEvent,
  type QueryKeyboardShortcutAction,
  type QueryKeyboardShortcuts,
} from "@/components/workspace/queryBar/queryKeyboardShortcuts";
import { getSettings, updateSettings } from "@/lib/api";
import { toast } from "@/lib/toast";
import { getErrorMessage } from "@/lib/utils";
import {
  getResponseSurfaceMode,
  RESPONSE_SURFACE_MODE_CHANGED_EVENT,
  setResponseSurfaceMode,
  type ResponseSurfaceMode,
} from "@/lib/responseSurfaceMode";
import { formatModelLabelWithToolCapability } from "@/lib/juliaRuntime";
import { reasoningEffortsForModelId } from "@/hooks/opencode/openCodeProviderUtils";
import {
  SELF_MODEL_TOKEN,
  isSelfModelToken,
} from "@/components/workspace/chat/agentChatHelpers";
import {
  readMicButtonSettings,
  writeMicButtonSettings,
  type MicButtonSettings,
} from "./queryDefaults";

const FOCUS_RING =
  "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]";
const DISABLED_STATE = "disabled:opacity-50 disabled:cursor-not-allowed";

interface QueryOptionsPanelProps {
  inputId: string;
  controlPolicy?: string;
  controlPolicyOptions?: Array<{ label: string; value: string; description?: string }>;
  continuationMode?: string;
  continuationModeOptions?: Array<{ label: string; value: string; description?: string }>;
  taskationModeOptions?: Array<{ label: string; value: string; description?: string; disabled?: boolean }>;
  accessScopeOptions?: Array<{ label: string; value: string; description?: string }>;
  memoryScopeOptions?: Array<{ label: string; value: string; description?: string }>;
  capabilitySelectionOptions?: Array<{ label: string; value: string; description?: string }>;
  accessScope?: string;
  memoryScope?: string;
  capabilitySelection?: string[];
  taskationMode?: string;
  completeTimeoutSeconds?: number;
  completeTimeoutOptions?: Array<{ label: string; value: string; description?: string }>;
  autoCompactPercent?: number;
  autoCompactPercentOptions?: Array<{ label: string; value: string; description?: string }>;
  dontStop?: boolean;
  selfRead?: boolean;
  creatorContext?: boolean;
  voiceReply?: boolean;
  sttModel?: string;
  sttModelOptions?: Array<{ label: string; value: string; description?: string }>;
  ultimateLocked?: boolean;
  maxToolHops?: number;
  maxPulses?: number;
  maxNodes?: number;
  maxToolHopsOptions?: Array<{ label: string; value: string; description?: string }>;
  maxPulsesOptions?: Array<{ label: string; value: string; description?: string }>;
  maxNodesOptions?: Array<{ label: string; value: string; description?: string }>;
  modelOptions?: string[];
  modelAvailability?: {
    headings?: Array<{ heading: string; model: string; thinking?: string; when?: string }>;
    parent: string[];
    child: string[];
    parent_specializations?: Record<string, string>;
    child_specializations?: Record<string, string>;
  };
  keyboardShortcuts?: QueryKeyboardShortcuts;
  onChangeControlPolicy?: (mode: string) => void;
  onChangeContinuationMode?: (mode: string) => void;
  onChangeTaskationMode?: (mode: string) => void;
  onChangeCompleteTimeoutSeconds?: (seconds: number) => void;
  onChangeAutoCompactPercent?: (percent: number) => void;
  onChangeDontStop?: (enabled: boolean) => void;
  onChangeSelfRead?: (enabled: boolean) => void;
  onChangeCreatorContext?: (enabled: boolean) => void;
  onChangeVoiceReply?: (enabled: boolean) => void;
  onChangeSttModel?: (model: string) => void;
  onChangeMaxToolHops?: (hops: number) => void;
  onChangeMaxPulses?: (pulses: number) => void;
  onChangeMaxNodes?: (nodes: number) => void;
  onChangeAccessScope?: (scope: string) => void;
  onChangeMemoryScope?: (scope: string) => void;
  onChangeCapabilitySelection?: (selection: string[]) => void;
  onChangeModelAvailability?: (next: {
    headings?: Array<{ heading: string; model: string; thinking?: string; when?: string }>;
    parent: string[];
    child: string[];
    parent_specializations?: Record<string, string>;
    child_specializations?: Record<string, string>;
  }) => void;
  onChangeKeyboardShortcut?: (action: QueryKeyboardShortcutAction, shortcut: string) => void;
  onResetKeyboardShortcuts?: () => void;
}

/** Same display label as the query-bar Model selector. */
function modelDisplayLabel(token: string): string {
  return formatModelLabelWithToolCapability(token);
}

type OptionsSection =
  | "toggles"
  | "voice"
  | "micbutton"
  | "permissions"
  | "modelAvailability"
  | "personalisation"
  | "appearance"
  | "keyboardShortcuts";

const DEFAULT_STYLE_OPTIONS = [
  { label: "Forge Chooses", value: "forge_chooses", description: "Forge proceeds through safe next actions under the selected capabilities." },
  { label: "I Choose", value: "i_choose", description: "Forge surfaces meaningful choices and waits for your selection." },
];

const DEFAULT_CONTINUATION_OPTIONS = [
  { label: "Reply once", value: "reply_once", description: "Answer this turn and stop." },
  { label: "Continue to checkpoint", value: "checkpoint", description: "Continue until a natural checkpoint is reached." },
  { label: "Continue until blocked", value: "until_blocked", description: "Keep working until blocked." },
  { label: "Continue until objective complete", value: "objective_complete", description: "Continue until the objective is met." },
];

const DEFAULT_STT_MODEL_OPTIONS = [
  {
    label: "Whisper Large v3 Turbo (Default, Fast)",
    value: "whisper-large-v3-turbo",
    description: "Fast multilingual speech-to-text via Groq. Recommended for everyday voice input.",
  },
  {
    label: "Whisper Large v3 (High Accuracy)",
    value: "whisper-large-v3",
    description: "Highest accuracy multilingual model on Groq. Handles accents and complex terminology.",
  },
  {
    label: "Distil-Whisper Large v3 (English, Ultra-fast)",
    value: "distil-whisper-large-v3-en",
    description: "Distilled English-only model on Groq. Lowest latency for fast English dictation.",
  },
];

const DEFAULT_MAX_TOOL_HOPS_OPTIONS = [
  { label: "12 hops", value: "12", description: "Quick tool batches." },
  { label: "24 hops (default)", value: "24", description: "Standard limit per turn." },
  { label: "48 hops", value: "48", description: "Double tool batch size." },
  { label: "96 hops", value: "96", description: "Deep tool exploration." },
  { label: "200 hops", value: "200", description: "Heavy tool work." },
];

const DEFAULT_MAX_PULSES_OPTIONS = [
  { label: "12 pulses", value: "12", description: "Fewer activations." },
  { label: "24 pulses (default)", value: "24", description: "Standard activation limit." },
  { label: "48 pulses", value: "48", description: "Extended tree activations." },
  { label: "96 pulses", value: "96", description: "Deep hierarchy runs." },
  { label: "200 pulses", value: "200", description: "Large activation trees." },
];

const DEFAULT_MAX_NODES_OPTIONS = [
  { label: "8 nodes", value: "8", description: "Small compact trees." },
  { label: "16 nodes (default)", value: "16", description: "Standard hierarchy size." },
  { label: "32 nodes", value: "32", description: "Large multi-agent trees." },
  { label: "64 nodes", value: "64", description: "Deep god-mode architectures." },
  { label: "128 nodes", value: "128", description: "Very large tree structures." },
];

const OPTIONS_SECTIONS: Array<{ id: OptionsSection; label: string; detail: string }> = [
  { id: "toggles", label: "Toggles", detail: "Runtime axes" },
  { id: "voice", label: "Voice", detail: "Input, reply & models" },
  { id: "micbutton", label: "PMB", detail: "Physical mic button workflow & routing" },
  { id: "permissions", label: "Permissions", detail: "Allow / ask / deny" },
  { id: "modelAvailability", label: "Model headings", detail: "Name + model + thinking for spawned nodes" },
  { id: "personalisation", label: "Personalisation", detail: "Profile and memory" },
  { id: "appearance", label: "Appearance", detail: "Workspace view" },
  { id: "keyboardShortcuts", label: "Keyboard Shortcuts", detail: "Composer keys" },
];

function KeyboardShortcutField({
  action,
  inputId,
  label,
  onChangeKeyboardShortcut,
  onResetKeyboardShortcuts,
  value,
}: {
  action: QueryKeyboardShortcutAction;
  inputId: string;
  label: string;
  onChangeKeyboardShortcut?: (action: QueryKeyboardShortcutAction, shortcut: string) => void;
  onResetKeyboardShortcuts?: () => void;
  value: string;
}) {
  return (
    <label className="route-field query-shortcut-field">
      <span className="route-label">{label}</span>
      <span className="query-shortcut-row">
        <input
          aria-label={`${inputId}-shortcut-${action}`}
          className="route-input query-shortcut-input"
          data-query-shortcut-input="true"
          onKeyDown={(event) => {
            const shortcut = shortcutFromKeyboardEvent(event.nativeEvent);
            if (!shortcut) return;
            event.preventDefault();
            event.stopPropagation();
            onChangeKeyboardShortcut?.(action, shortcut);
            event.currentTarget.blur();
          }}
          readOnly
          title="Edit shortcut"
          value={value}
        />
        <button
          className={`route-btn route-btn--secondary route-btn--small query-shortcut-reset ${FOCUS_RING}`}
          onClick={onResetKeyboardShortcuts}
          title="Reset shortcuts to defaults"
          type="button"
        >
          Reset
        </button>
      </span>
    </label>
  );
}

function VoiceOptionsSection({
  inputId,
  voiceReply = false,
  onChangeVoiceReply,
  sttModel,
  onChangeSttModel,
  sttModelOptions = [],
}: {
  inputId: string;
  voiceReply?: boolean;
  onChangeVoiceReply?: (enabled: boolean) => void;
  sttModel?: string;
  onChangeSttModel?: (model: string) => void;
  sttModelOptions?: Array<{ label: string; value: string; description?: string }>;
}) {
  const [groqKey, setGroqKey] = useState("");
  const [openrouterKey, setOpenrouterKey] = useState("");
  const [showGroqKey, setShowGroqKey] = useState(false);
  const [showOpenrouterKey, setShowOpenrouterKey] = useState(false);
  const [isSavingGroq, setIsSavingGroq] = useState(false);
  const [isSavingOpenrouter, setIsSavingOpenrouter] = useState(false);
  const [groqKeyConfigured, setGroqKeyConfigured] = useState(false);
  const [openrouterKeyConfigured, setOpenrouterKeyConfigured] = useState(false);

  const sttOptions = sttModelOptions.length > 0 ? sttModelOptions : DEFAULT_STT_MODEL_OPTIONS;
  const currentSttModel = sttModel || DEFAULT_STT_MODEL_OPTIONS[0].value;

  useEffect(() => {
    let active = true;
    void (async () => {
      try {
        const payload = await getSettings();
        if (!active || !payload) return;
        const plugin = payload.plugin as Record<string, unknown> | undefined;
        const providers = plugin?.providers as Record<string, Record<string, unknown>> | undefined;
        const g = String(providers?.groq?.api_key ?? "").trim();
        const o = String(providers?.deepgram?.api_key ?? "").trim();
        if (g) {
          setGroqKey(g);
          setGroqKeyConfigured(true);
        }
        if (o) {
          setOpenrouterKey(o);
          setOpenrouterKeyConfigured(true);
        }
      } catch {
        // Fall back gracefully if settings fail to load
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  const handleSaveGroq = async () => {
    setIsSavingGroq(true);
    try {
      const next = await updateSettings({
        plugin: {
          providers: {
            groq: {
              api_key: groqKey.trim(),
            },
          },
        },
      });
      publishSettingsChanged(next);
      setGroqKeyConfigured(Boolean(groqKey.trim()));
      toast.success(groqKey.trim() ? "Groq API key saved." : "Groq API key cleared.");
    } catch (cause) {
      toast.error(getErrorMessage(cause, "Failed to save Groq API key."));
    } finally {
      setIsSavingGroq(false);
    }
  };

  const handleSaveOpenrouter = async () => {
    setIsSavingOpenrouter(true);
    try {
      const next = await updateSettings({
        plugin: {
          providers: {
            deepgram: {
              api_key: openrouterKey.trim(),
            },
          },
        },
      });
      publishSettingsChanged(next);
      setOpenrouterKeyConfigured(Boolean(openrouterKey.trim()));
      toast.success(openrouterKey.trim() ? "Deepgram API key saved." : "Deepgram API key cleared.");
    } catch (cause) {
      toast.error(getErrorMessage(cause, "Failed to save Deepgram API key."));
    } finally {
      setIsSavingOpenrouter(false);
    }
  };

  return (
    <section className="route-card route-stack">
      <div>
        <h3 className="route-title" style={{ margin: 0, fontSize: "1.05rem", fontWeight: 600 }}>
          Speech to Text (Voice Input)
        </h3>
        <p className="route-copy" style={{ margin: "4px 0 0", fontSize: "0.85rem", color: "var(--app-text-muted)" }}>
          Record voice through the query bar mic button or the <code>/mic</code> command. Audio is transcribed and placed directly into your input without auto-submitting.
        </p>
      </div>

      <div className="query-options-grid">
        <label className="route-field">
          <span className="route-label">STT Model</span>
          <SearchableDropdown
            aria-label={`${inputId}-voice-tab-stt-model`}
            className="query-inline-select query-inline-select--opaque"
            onValueChange={(value) => onChangeSttModel?.(value)}
            options={sttOptions}
            placeholder="STT Model"
            preferUpward={false}
            searchPlaceholder="Search speech models..."
            showSearch={false}
            value={currentSttModel}
          />
          <span className="route-copy query-options-field-help">
            Groq Whisper model used to transcribe your voice recordings.
          </span>
        </label>

        <div className="route-field">
          <span className="route-label">
            Groq API Key {groqKeyConfigured ? <span style={{ color: "var(--success, #10b981)", fontSize: "0.78rem" }}>(configured)</span> : null}
          </span>
          <div className="query-shortcut-row">
            <input
              aria-label={`${inputId}-groq-key`}
              className="route-input query-shortcut-input"
              onChange={(e) => setGroqKey(e.target.value)}
              placeholder="gsk_... (auto-detects workspace/tools/voicetype/.groq_key)"
              type={showGroqKey ? "text" : "password"}
              value={groqKey}
            />
            <div style={{ display: "flex", gap: 8 }}>
              <button
                aria-pressed={showGroqKey}
                className={`route-btn route-btn--secondary route-btn--small ${FOCUS_RING}`}
                onClick={() => setShowGroqKey((prev) => !prev)}
                type="button"
              >
                {showGroqKey ? "Hide" : "Show"}
              </button>
              <button
                className={`route-btn route-btn--primary route-btn--small ${FOCUS_RING} ${DISABLED_STATE}`}
                disabled={isSavingGroq}
                onClick={() => void handleSaveGroq()}
                type="button"
              >
                {isSavingGroq ? "Saving..." : "Save"}
              </button>
            </div>
          </div>
          <span className="route-copy query-options-field-help">
            Required for voice transcription. Falls back to <code>workspace/tools/voicetype/.groq_key</code> or <code>GROQ_API_KEY</code> env var.
          </span>
        </div>
      </div>

      <div style={{ marginTop: 12 }}>
        <h3 className="route-title" style={{ margin: 0, fontSize: "1.05rem", fontWeight: 600 }}>
          Text to Speech (Voice Reply)
        </h3>
        <p className="route-copy" style={{ margin: "4px 0 0", fontSize: "0.85rem", color: "var(--app-text-muted)" }}>
          Have assistant replies read out loud using Deepgram Aura-2 (Delia).
        </p>
      </div>

      <div className="query-options-grid">
        <div className="route-field">
          <span className="route-label">Voice reply</span>
          <div className="route-stack" style={{ gap: 8 }}>
            <label className="views-toggle">
              <input
                aria-label={`${inputId}-voice-tab-voice-reply`}
                checked={voiceReply}
                onChange={(event) => {
                  onChangeVoiceReply?.(event.target.checked);
                }}
                type="checkbox"
              />
              <span><strong>Speak the reply out loud</strong></span>
            </label>
          </div>
          <span className="route-copy query-options-field-help">
            Automatically speaks assistant turns via Deepgram TTS. Audio playback auto-stops when a new turn begins.
          </span>
        </div>

        <div className="route-field">
          <span className="route-label">
            Deepgram API Key {openrouterKeyConfigured ? <span style={{ color: "var(--success, #10b981)", fontSize: "0.78rem" }}>(configured)</span> : null}
          </span>
          <div className="query-shortcut-row">
            <input
              aria-label={`${inputId}-openrouter-key`}
              className="route-input query-shortcut-input"
              onChange={(e) => setOpenrouterKey(e.target.value)}
              placeholder="Deepgram token (auto-detects workspace/tools/voicetype/.deepgram_key)"
              type={showOpenrouterKey ? "text" : "password"}
              value={openrouterKey}
            />
            <div style={{ display: "flex", gap: 8 }}>
              <button
                aria-pressed={showOpenrouterKey}
                className={`route-btn route-btn--secondary route-btn--small ${FOCUS_RING}`}
                onClick={() => setShowOpenrouterKey((prev) => !prev)}
                type="button"
              >
                {showOpenrouterKey ? "Hide" : "Show"}
              </button>
              <button
                className={`route-btn route-btn--primary route-btn--small ${FOCUS_RING} ${DISABLED_STATE}`}
                disabled={isSavingOpenrouter}
                onClick={() => void handleSaveOpenrouter()}
                type="button"
              >
                {isSavingOpenrouter ? "Saving..." : "Save"}
              </button>
            </div>
          </div>
          <span className="route-copy query-options-field-help">
            Used for Deepgram TTS (<code>aura-2-delia-en</code>, speed 1). Falls back to <code>workspace/tools/voicetype/.deepgram_key</code> or <code>DEEPGRAM_API_KEY</code>.
          </span>
        </div>
      </div>
    </section>
  );
}

function MicButtonOptionsSection({
  inputId,
  modelOptions = [],
}: {
  inputId: string;
  modelOptions?: string[];
}) {
  const [micSettings, setMicSettings] = useState<MicButtonSettings>(() => readMicButtonSettings());

  useEffect(() => {
    let active = true;
    void (async () => {
      try {
        const payload = await getSettings();
        if (!active || !payload) return;
        const plugin = payload.plugin as Record<string, unknown> | undefined;
        const micbutton = plugin?.micbutton as Partial<MicButtonSettings> | undefined;
        if (micbutton) {
          const merged: MicButtonSettings = {
            ...readMicButtonSettings(),
            ...micbutton,
          };
          setMicSettings(merged);
          writeMicButtonSettings(merged);
        }
      } catch {
        // Fall back gracefully
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  const updateSetting = async <K extends keyof MicButtonSettings>(key: K, value: MicButtonSettings[K]) => {
    const next = { ...micSettings, [key]: value };
    setMicSettings(next);
    writeMicButtonSettings({ [key]: value });
    try {
      const nextSettings = await updateSettings({
        plugin: {
          micbutton: {
            [key]: value,
          },
        },
      });
      publishSettingsChanged(nextSettings);
    } catch {
      // Keep local state
    }
  };

  const targetModeOptions = [
    {
      label: "Fixed Voice Session (Dev > Voice Assistant)",
      value: "fixed_session",
      description: "Auto-routes all voice queries to a dedicated 'Voice Assistant' session in Dev.",
    },
    {
      label: "Current Active Session",
      value: "current_session",
      description: "Routes voice queries to whichever session is currently focused in the workspace.",
    },
  ];

  const captureModeOptions = [
    {
      label: "Direct Multimodal Audio (.webm)",
      value: "direct_audio",
      description: "Fastest. Streams recorded audio bytes directly to multimodal models (e.g. Gemini) without STT.",
    },
    {
      label: "STT Transcription (Groq Whisper)",
      value: "stt",
      description: "Transcribes voice to text before submitting using Groq Whisper.",
    },
  ];

  const thinkingLevelOptions = [
    { label: "High (Recommended for deep answers)", value: "high", description: "Deep reasoning before response." },
    { label: "Medium", value: "medium", description: "Balanced thinking effort." },
    { label: "Low", value: "low", description: "Quick response with light reasoning." },
    { label: "Default / Off", value: "default", description: "No explicit reasoning budget." },
  ];

  const availableModels = modelOptions.length > 0 ? modelOptions : ["cp/gemini-3.7-flash-high", "openai/gpt-5-mini"];
  const voiceModelDropdownOptions = availableModels.map((token) => ({
    label: modelDisplayLabel(token),
    value: token,
  }));
  if (!availableModels.includes(micSettings.voiceModel)) {
    voiceModelDropdownOptions.unshift({
      label: modelDisplayLabel(micSettings.voiceModel),
      value: micSettings.voiceModel,
    });
  }

  return (
    <section className="route-card route-stack">
      <div className="query-options-grid">
        <label className="route-field">
          <span className="route-label">Target Session Mode</span>
          <SearchableDropdown
            aria-label={`${inputId}-mic-target-mode`}
            className="query-inline-select query-inline-select--opaque"
            onValueChange={(val) => updateSetting("targetMode", val as "fixed_session" | "current_session")}
            options={targetModeOptions}
            placeholder="Target Session Mode"
            preferUpward={false}
            showSearch={false}
            value={micSettings.targetMode}
          />
          <span className="route-copy query-options-field-help">
            Choose whether physical mic button (PMB) voice queries route into a dedicated session or the active chat.
          </span>
        </label>

        {micSettings.targetMode === "fixed_session" ? (
          <label className="route-field">
            <span className="route-label">Fixed Session Title</span>
            <input
              aria-label={`${inputId}-mic-fixed-session-title`}
              className="route-input"
              value={micSettings.fixedSessionTitle}
              onChange={(e) => updateSetting("fixedSessionTitle", e.target.value)}
              placeholder="Voice Assistant"
            />
            <span className="route-copy query-options-field-help">
              Name of the fixed voice session in the Dev project for PMB queries.
            </span>
          </label>
        ) : null}

        <label className="route-field">
          <span className="route-label">Audio Capture Mode</span>
          <SearchableDropdown
            aria-label={`${inputId}-mic-capture-mode`}
            className="query-inline-select query-inline-select--opaque"
            onValueChange={(val) => updateSetting("captureMode", val as "direct_audio" | "stt")}
            options={captureModeOptions}
            placeholder="Audio Capture Mode"
            preferUpward={false}
            showSearch={false}
            value={micSettings.captureMode}
          />
          <span className="route-copy query-options-field-help">
            Direct audio streams .webm directly to Gemini. STT transcribes to text via Groq Whisper first.
          </span>
        </label>

        <label className="route-field">
          <span className="route-label">Voice Model</span>
          <SearchableDropdown
            aria-label={`${inputId}-mic-voice-model`}
            className="query-inline-select query-inline-select--opaque"
            onValueChange={(val) => updateSetting("voiceModel", val)}
            options={voiceModelDropdownOptions}
            placeholder="Voice Model"
            preferUpward={false}
            showSearch={true}
            searchPlaceholder="Search models..."
            value={micSettings.voiceModel}
          />
          <span className="route-copy query-options-field-help">
            Model used for PMB voice queries. Gemini 3.7 Flash High on CLIProxy supports native multimodal audio.
          </span>
        </label>

        <label className="route-field">
          <span className="route-label">Voice Thinking Effort</span>
          <SearchableDropdown
            aria-label={`${inputId}-mic-voice-thinking`}
            className="query-inline-select query-inline-select--opaque"
            onValueChange={(val) => updateSetting("voiceThinking", val)}
            options={thinkingLevelOptions}
            placeholder="Voice Thinking Effort"
            preferUpward={false}
            showSearch={false}
            value={micSettings.voiceThinking}
          />
          <span className="route-copy query-options-field-help">
            Thinking effort for PMB voice queries. High gives deep analytical reasoning.
          </span>
        </label>
      </div>

      <div className="query-options-toggle-list">
        <div className="query-options-row">
          <div className="query-options-row__text">
            <span className="query-options-row__label">Auto-send on record stop</span>
            <span className="query-options-row__description">
              Immediately dispatches the recorded audio to the model when you stop PMB recording.
            </span>
          </div>
          <input
            aria-label={`${inputId}-mic-auto-send`}
            checked={micSettings.autoSend}
            className="route-toggle-input"
            onChange={(e) => updateSetting("autoSend", e.target.checked)}
            type="checkbox"
          />
        </div>

        <div className="query-options-row">
          <div className="query-options-row__text">
            <span className="query-options-row__label">Auto Voice Reply out loud</span>
            <span className="query-options-row__description">
              Automatically reads the assistant response out loud using Deepgram Aura-2 Delia.
            </span>
          </div>
          <input
            aria-label={`${inputId}-mic-voice-reply`}
            checked={micSettings.voiceReply}
            className="route-toggle-input"
            onChange={(e) => updateSetting("voiceReply", e.target.checked)}
            type="checkbox"
          />
        </div>
      </div>
    </section>
  );
}

export function QueryOptionsPanel({
  inputId,
  controlPolicy,
  controlPolicyOptions = [],
  continuationMode,
  continuationModeOptions = [],
  taskationModeOptions = [],
  accessScopeOptions = [],
  memoryScopeOptions = [],
  capabilitySelectionOptions = [],
  accessScope,
  memoryScope,
  capabilitySelection = [],
  taskationMode,
  completeTimeoutSeconds,
  completeTimeoutOptions = [],
  autoCompactPercent,
  autoCompactPercentOptions = [],
  dontStop = false,
  selfRead = false,
  creatorContext = false,
  voiceReply = false,
  sttModel,
  sttModelOptions = [],
  ultimateLocked = false,
  maxToolHops,
  maxPulses,
  maxNodes,
  maxToolHopsOptions = [],
  maxPulsesOptions = [],
  maxNodesOptions = [],
  modelOptions = [],
  modelAvailability = {
    parent: [],
    child: [],
    parent_specializations: {},
    child_specializations: {},
  },
  keyboardShortcuts = DEFAULT_QUERY_KEYBOARD_SHORTCUTS,
  onChangeControlPolicy,
  onChangeContinuationMode,
  onChangeTaskationMode,
  onChangeCompleteTimeoutSeconds,
  onChangeAutoCompactPercent,
  onChangeDontStop,
  onChangeSelfRead,
  onChangeCreatorContext,
  onChangeVoiceReply,
  onChangeSttModel,
  onChangeMaxToolHops,
  onChangeMaxPulses,
  onChangeMaxNodes,
  onChangeAccessScope,
  onChangeMemoryScope,
  onChangeCapabilitySelection,
  onChangeModelAvailability,
  onChangeKeyboardShortcut,
  onResetKeyboardShortcuts,
}: QueryOptionsPanelProps) {
  const [activeSection, setActiveSection] = useState<OptionsSection>("toggles");
  const [responseSurfaceMode, setResponseSurfaceModeState] = useState<ResponseSurfaceMode>(() =>
    getResponseSurfaceMode(),
  );
  const [showTokenUsage, setShowTokenUsage] = useState(true);
  const [tokenUsageSaving, setTokenUsageSaving] = useState(false);

  useEffect(() => {
    const refresh = () => setResponseSurfaceModeState(getResponseSurfaceMode());
    window.addEventListener(RESPONSE_SURFACE_MODE_CHANGED_EVENT, refresh);
    return () => window.removeEventListener(RESPONSE_SURFACE_MODE_CHANGED_EVENT, refresh);
  }, []);

  useEffect(() => {
    const apply = (settings: unknown) => {
      setShowTokenUsage(getAtPath(settings, "plugin.loop.show_token_usage") !== false);
    };
    const controller = new AbortController();
    void getSettings(controller.signal)
      .then((settings) => {
        if (!controller.signal.aborted) {
          apply(settings);
        }
      })
      .catch(() => {});
    const onSettingsChanged = (event: Event) => {
      const detail = (event as CustomEvent<SettingsChangedDetail>).detail;
      if (detail?.settings) {
        apply(detail.settings);
      }
    };
    window.addEventListener(SETTINGS_CHANGED_EVENT, onSettingsChanged as EventListener);
    return () => {
      controller.abort();
      window.removeEventListener(SETTINGS_CHANGED_EVENT, onSettingsChanged as EventListener);
    };
  }, []);

  const handleTokenUsageToggle = useCallback(async (enabled: boolean) => {
    setShowTokenUsage(enabled);
    setTokenUsageSaving(true);
    try {
      const nextSettings = await updateSettings({
        plugin: {
          loop: {
            show_token_usage: enabled,
          },
        },
      });
      publishSettingsChanged(nextSettings);
      setShowTokenUsage(getAtPath(nextSettings, "plugin.loop.show_token_usage") !== false);
    } catch {
      setShowTokenUsage((current) => !current);
    } finally {
      setTokenUsageSaving(false);
    }
  }, []);

  const styleOptions = controlPolicyOptions.length > 0 ? controlPolicyOptions : DEFAULT_STYLE_OPTIONS;
  const styleValue = controlPolicy ?? styleOptions[0]?.value ?? "forge_chooses";
  const runPolicyOptions = continuationModeOptions.length > 0 ? continuationModeOptions : DEFAULT_CONTINUATION_OPTIONS;
  const runPolicyValue = continuationMode ?? runPolicyOptions[0]?.value ?? "reply_once";
  const agentTypeOptions = taskationModeOptions.length > 0
    ? taskationModeOptions
    : [
        { label: "Single", value: "single", description: "One node. Cannot spawn children." },
        { label: "Multi", value: "multi", description: "n0 may spawn children." },
      ];
  const agentTypeValue = taskationMode ?? agentTypeOptions[0]?.value ?? "single";
  const timeoutOptions = completeTimeoutOptions.length > 0
    ? completeTimeoutOptions
    : [
        { label: "1 min", value: "60", description: "Short model calls." },
        { label: "2 min", value: "120", description: "Quick turns." },
        { label: "3 min", value: "180", description: "Previous default." },
        { label: "5 min", value: "300", description: "Default. One model call may run this long." },
        { label: "8 min", value: "480", description: "Long thinking or big files." },
        { label: "10 min", value: "600", description: "Engine maximum." },
      ];
  const timeoutValue = String(completeTimeoutSeconds ?? 300);
  const compactOptions = autoCompactPercentOptions.length > 0
    ? autoCompactPercentOptions
    : [
        { label: "50%", value: "50", description: "Fold early." },
        { label: "60%", value: "60", description: "A bit over half." },
        { label: "70%", value: "70", description: "Most of the window." },
        { label: "80%", value: "80", description: "Default." },
        { label: "90%", value: "90", description: "Wait longer." },
        { label: "95%", value: "95", description: "Almost full." },
      ];
  const compactValue = String(autoCompactPercent ?? 80);

  const toolHopsOptions = maxToolHopsOptions.length > 0 ? maxToolHopsOptions : DEFAULT_MAX_TOOL_HOPS_OPTIONS;
  const toolHopsValue = String(maxToolHops ?? 24);

  const pulsesOptions = maxPulsesOptions.length > 0 ? maxPulsesOptions : DEFAULT_MAX_PULSES_OPTIONS;
  const pulsesValue = String(maxPulses ?? 24);

  const nodesOptions = maxNodesOptions.length > 0 ? maxNodesOptions : DEFAULT_MAX_NODES_OPTIONS;
  const nodesValue = String(maxNodes ?? 16);
  const sttOptions = sttModelOptions.length > 0 ? sttModelOptions : DEFAULT_STT_MODEL_OPTIONS;
  const sttValue = sttModel || DEFAULT_STT_MODEL_OPTIONS[0].value;
  const selectedCapabilities = useMemo(() => new Set(capabilitySelection), [capabilitySelection]);
  const updateCapability = (value: string, checked: boolean) => {
    const next = new Set(selectedCapabilities);
    if (checked) {
      next.add(value);
    } else {
      next.delete(value);
    }
    onChangeCapabilitySelection?.(
      capabilitySelectionOptions
        .map((option) => option.value)
        .filter((optionValue) => next.has(optionValue)),
    );
  };

  const headings = useMemo(() => {
    const rows = Array.isArray(modelAvailability.headings) ? modelAvailability.headings : [];
    if (rows.length > 0) {
      return rows.map((row) => ({
        heading: String(row.heading || row.when || "node"),
        model: isSelfModelToken(row.model) ? SELF_MODEL_TOKEN : String(row.model || SELF_MODEL_TOKEN),
        thinking: String(row.thinking || ""),
        when: String(row.when || ""),
      }));
    }
    return [{ heading: "Self", model: SELF_MODEL_TOKEN, thinking: "", when: "" }];
  }, [modelAvailability.headings]);

  const commitHeadings = (
    next: Array<{ heading: string; model: string; thinking?: string; when?: string }>,
  ) => {
    const models: string[] = [];
    const specs: Record<string, string> = {};
    for (const row of next) {
      const token = isSelfModelToken(row.model) ? SELF_MODEL_TOKEN : row.model;
      if (token && !models.includes(token)) {
        models.push(token);
      }
      const note = [row.when, row.thinking ? `[thinking:${row.thinking}]` : ""].filter(Boolean).join(" ").trim();
      if (token && note) {
        specs[token] = note;
      }
    }
    onChangeModelAvailability?.({
      headings: next,
      parent: models.length ? models : [SELF_MODEL_TOKEN],
      child: models.length ? models : [SELF_MODEL_TOKEN],
      parent_specializations: specs,
      child_specializations: specs,
    });
  };

  const activeSectionMeta = useMemo(
    () => OPTIONS_SECTIONS.find((section) => section.id === activeSection) ?? OPTIONS_SECTIONS[0],
    [activeSection],
  );

  return (
    <div
      className="query-options-panel"
      onWheel={(event) => {
        // Keep wheel scrolling inside Options instead of the chat behind it.
        event.stopPropagation();
      }}
    >
      <div className="query-options-panel__layout">
        <nav aria-label="Options sections" aria-orientation="vertical" className="query-options-tabs" role="tablist">
          {OPTIONS_SECTIONS.map((section) => (
            <button
              key={section.id}
              aria-controls={`${inputId}-options-panel`}
              aria-selected={activeSection === section.id}
              className={`query-options-tab ${FOCUS_RING}${activeSection === section.id ? " query-options-tab--active" : ""}`}
              id={`${inputId}-options-tab-${section.id}`}
              onClick={() => setActiveSection(section.id)}
              role="tab"
              type="button"
            >
              <span className="query-options-tab__label">{section.label}</span>
              <span className="query-options-tab__detail">{section.detail}</span>
            </button>
          ))}
        </nav>

        <div
          aria-label={activeSectionMeta.label}
          className={`query-options-panel__body ${FOCUS_RING}`}
          id={`${inputId}-options-panel`}
          role="tabpanel"
          tabIndex={0}
        >
          {activeSection === "toggles" ? (
            <section className="route-card route-stack">
              <div className="query-options-grid">
                <label className="route-field">
                  <span className="route-label">Agent Structure</span>
                  <SearchableDropdown
                    aria-label={`${inputId}-taskation-mode`}
                    className="query-inline-select query-inline-select--opaque"
                    onValueChange={(value) => onChangeTaskationMode?.(value)}
                    options={agentTypeOptions}
                    placeholder="Agent Structure"
                    preferUpward={false}
                    searchPlaceholder="Search agent structures..."
                    showSearch={false}
                    value={agentTypeValue}
                  />
                </label>

                <label className="route-field">
                  <span className="route-label">Complete timeout</span>
                  <SearchableDropdown
                    aria-label={`${inputId}-complete-timeout`}
                    className="query-inline-select query-inline-select--opaque"
                    onValueChange={(value) => {
                      const parsed = Number.parseInt(value, 10);
                      onChangeCompleteTimeoutSeconds?.(
                        Number.isFinite(parsed) ? parsed : 300,
                      );
                    }}
                    options={timeoutOptions}
                    placeholder="Complete timeout"
                    preferUpward={false}
                    searchPlaceholder="Search timeouts..."
                    showSearch={false}
                    value={timeoutValue}
                  />
                  <span className="route-copy query-options-field-help">
                    How long one model call may run before it is aborted. Default 5 minutes.
                  </span>
                </label>

                <label className="route-field">
                  <span className="route-label">Auto-compact</span>
                  <SearchableDropdown
                    aria-label={`${inputId}-auto-compact`}
                    className="query-inline-select query-inline-select--opaque"
                    onValueChange={(value) => {
                      const parsed = Number.parseInt(value, 10);
                      onChangeAutoCompactPercent?.(
                        Number.isFinite(parsed) ? parsed : 80,
                      );
                    }}
                    options={compactOptions}
                    placeholder="Auto-compact"
                    preferUpward={false}
                    searchPlaceholder="Search percents..."
                    showSearch={false}
                    value={compactValue}
                  />
                  <span className="route-copy query-options-field-help">
                    Fold old tool work when this run fills this much of the model window. /compact does it now.
                  </span>
                </label>

                <div className="route-field">
                  <span className="route-label">Don&apos;t Stop (No Caps)</span>
                  <div className="route-stack" style={{ gap: 8 }}>
                    <label className="views-toggle">
                      <input
                        aria-label={`${inputId}-dont-stop`}
                        checked={dontStop || ultimateLocked}
                        disabled={ultimateLocked}
                        onChange={(event) => {
                          if (ultimateLocked) {
                            return;
                          }
                          onChangeDontStop?.(event.target.checked);
                        }}
                        type="checkbox"
                      />
                      <span><strong>Continuous Run (No Caps)</strong></span>
                    </label>
                  </div>
                  <span className="route-copy query-options-field-help">
                    No hop, pulse, or tree-size ceiling. You watch it and stop (Esc or send a new letter).
                    Ultimate also turns this on and keeps CRUD / create-tools on the letter kit.
                  </span>
                </div>

                <div className="route-field">
                  <span className="route-label">Creator Context</span>
                  <div className="route-stack" style={{ gap: 8 }}>
                    <label className="views-toggle">
                      <input
                        aria-label={`${inputId}-creator-context`}
                        checked={creatorContext}
                        onChange={(event) => {
                          onChangeCreatorContext?.(event.target.checked);
                        }}
                        type="checkbox"
                      />
                      <span><strong>About the creator</strong></span>
                    </label>
                  </div>
                  <span className="route-copy query-options-field-help">
                    Names who you work with and adds a read-only read_project tool over
                    your attached projects (e.g. a &apos;creator&apos; notes project).
                    Off = neutral assistant, nothing mentioned.
                  </span>
                </div>

                <div className="route-field">
                  <span className="route-label">Self Read</span>
                  <div className="route-stack" style={{ gap: 8 }}>
                    <label className="views-toggle">
                      <input
                        aria-label={`${inputId}-self-read`}
                        checked={selfRead}
                        onChange={(event) => {
                          onChangeSelfRead?.(event.target.checked);
                        }}
                        type="checkbox"
                      />
                      <span><strong>Let it read JuLia&apos;s own code</strong></span>
                    </label>
                  </div>
                  <span className="route-copy query-options-field-help">
                    Adds a read-only self_read tool over the JuLia repo (harness / agent / engine).
                    It starts from each folder&apos;s AGENTS.md; secret files (.env, keys) are refused.
                  </span>
                </div>

                <div className="route-field">
                  <span className="route-label">Voice reply</span>
                  <div className="route-stack" style={{ gap: 8 }}>
                    <label className="views-toggle">
                      <input
                        aria-label={`${inputId}-voice-reply`}
                        checked={voiceReply}
                        onChange={(event) => {
                          onChangeVoiceReply?.(event.target.checked);
                        }}
                        type="checkbox"
                      />
                      <span><strong>Speak the reply out loud</strong></span>
                    </label>
                  </div>
                  <span className="route-copy query-options-field-help">
                    Reads the assistant&apos;s latest reply through Deepgram TTS.
                    Off = silent text only.
                  </span>
                </div>

                <label className="route-field">
                  <span className="route-label">Speech-to-text model</span>
                  <SearchableDropdown
                    aria-label={`${inputId}-stt-model`}
                    className="query-inline-select query-inline-select--opaque"
                    onValueChange={(value) => onChangeSttModel?.(value)}
                    options={sttOptions}
                    placeholder="STT Model"
                    preferUpward={false}
                    searchPlaceholder="Search speech models..."
                    showSearch={false}
                    value={sttValue}
                  />
                  <span className="route-copy query-options-field-help">
                    Groq Whisper model used for mic and /mic recordings.
                  </span>
                </label>

                {!dontStop ? (
                  <>
                    <label className="route-field">
                      <span className="route-label">Max Tool Hops</span>
                      <SearchableDropdown
                        aria-label={`${inputId}-max-tool-hops`}
                        className="query-inline-select query-inline-select--opaque"
                        onValueChange={(value) => {
                          const parsed = Number.parseInt(value, 10);
                          onChangeMaxToolHops?.(Number.isFinite(parsed) ? parsed : 24);
                        }}
                        options={toolHopsOptions}
                        placeholder="Max Tool Hops"
                        preferUpward={false}
                        searchPlaceholder="Search hops..."
                        showSearch={false}
                        value={toolHopsValue}
                      />
                      <span className="route-copy query-options-field-help">
                        Maximum consecutive tool calls Fora fulfills before ending the turn. Default 24.
                      </span>
                    </label>

                    <label className="route-field">
                      <span className="route-label">Max Pulses</span>
                      <SearchableDropdown
                        aria-label={`${inputId}-max-pulses`}
                        className="query-inline-select query-inline-select--opaque"
                        onValueChange={(value) => {
                          const parsed = Number.parseInt(value, 10);
                          onChangeMaxPulses?.(Number.isFinite(parsed) ? parsed : 24);
                        }}
                        options={pulsesOptions}
                        placeholder="Max Pulses"
                        preferUpward={false}
                        searchPlaceholder="Search pulses..."
                        showSearch={false}
                        value={pulsesValue}
                      />
                      <span className="route-copy query-options-field-help">
                        Maximum node activations in Forge before returning to the harness. Default 24.
                      </span>
                    </label>

                    <label className="route-field">
                      <span className="route-label">Max Tree Nodes</span>
                      <SearchableDropdown
                        aria-label={`${inputId}-max-nodes`}
                        className="query-inline-select query-inline-select--opaque"
                        onValueChange={(value) => {
                          const parsed = Number.parseInt(value, 10);
                          onChangeMaxNodes?.(Number.isFinite(parsed) ? parsed : 16);
                        }}
                        options={nodesOptions}
                        placeholder="Max Tree Nodes"
                        preferUpward={false}
                        searchPlaceholder="Search node limits..."
                        showSearch={false}
                        value={nodesValue}
                      />
                      <span className="route-copy query-options-field-help">
                        Maximum number of concurrent nodes in a multi-agent / god-mode tree. Default 16.
                      </span>
                    </label>
                  </>
                ) : null}

                <div className="route-field">
                  <span className="route-label">Permitted Capabilities</span>
                  <div className="route-stack" style={{ gap: 8 }}>
                    {capabilitySelectionOptions.map((option) => (
                      <label className="views-toggle" key={option.value}>
                        <input
                          checked={selectedCapabilities.has(option.value)}
                          onChange={(event) => updateCapability(option.value, event.target.checked)}
                          type="checkbox"
                        />
                        <span>{option.label}</span>
                      </label>
                    ))}
                  </div>
                </div>

                <label className="route-field">
                  <span className="route-label">Run Policy</span>
                  <SearchableDropdown
                    aria-label={`${inputId}-continuation-mode`}
                    className="query-inline-select query-inline-select--opaque"
                    onValueChange={(value) => onChangeContinuationMode?.(value)}
                    options={runPolicyOptions}
                    placeholder="Run Policy"
                    preferUpward={false}
                    searchPlaceholder="Search run policies..."
                    showSearch={false}
                    value={runPolicyValue}
                  />
                </label>

                <div className="route-field">
                  <span className="route-label">IRB mode</span>
                  <div className="route-stack" style={{ gap: 8 }} role="group" aria-label="IRB mode">
                    <label className="views-toggle">
                      <input
                        checked={responseSurfaceMode === "simple"}
                        name={`${inputId}-response-surface`}
                        onChange={() => setResponseSurfaceModeState(setResponseSurfaceMode("simple"))}
                        type="radio"
                        value="simple"
                      />
                      <span>Off (Simple)</span>
                    </label>
                    <label className="views-toggle">
                      <input
                        checked={responseSurfaceMode === "irb"}
                        name={`${inputId}-response-surface`}
                        onChange={() => setResponseSurfaceModeState(setResponseSurfaceMode("irb"))}
                        type="radio"
                        value="irb"
                      />
                      <span>On (IRB)</span>
                    </label>
                  </div>
                  <span className="route-copy query-options-field-help">
                    Off (Simple) = plain chat, zero IRB — including no approval forms. Tool gates live in Options → Permissions.
                    On (IRB) = decision forms and Decision Policy.
                  </span>
                </div>

                {responseSurfaceMode === "irb" ? (
                  <label className="route-field">
                    <span className="route-label">Decision Policy</span>
                    <SearchableDropdown
                      aria-label={`${inputId}-control-policy`}
                      className="query-inline-select query-inline-select--opaque"
                      onValueChange={(value) => onChangeControlPolicy?.(value)}
                      options={styleOptions}
                      placeholder="Decision Policy"
                      preferUpward={false}
                      searchPlaceholder="Search policies..."
                      showSearch={false}
                      value={styleValue}
                    />
                    <span className="route-copy query-options-field-help">
                      Only applies while IRB is on. Forge Chooses auto-picks; I Choose waits for you.
                    </span>
                  </label>
                ) : null}

                {accessScopeOptions.length > 0 ? (
                  <label className="route-field">
                    <span className="route-label">Access</span>
                    <SearchableDropdown
                      aria-label={`${inputId}-access-scope`}
                      className="query-inline-select query-inline-select--opaque"
                      onValueChange={(value) => onChangeAccessScope?.(value)}
                      value={accessScope ?? accessScopeOptions[0]?.value}
                      options={accessScopeOptions.map((opt) => ({
                        label: opt.label,
                        value: opt.value,
                        description: opt.description,
                      }))}
                      searchPlaceholder="Search..."
                      placeholder="Scope"
                      preferUpward={false}
                      showSearch={false}
                    />
                  </label>
                ) : null}

                {memoryScopeOptions.length > 0 ? (
                  <label className="route-field">
                    <span className="route-label">Memory</span>
                    <SearchableDropdown
                      aria-label={`${inputId}-memory-scope`}
                      className="query-inline-select query-inline-select--opaque"
                      onValueChange={(value) => onChangeMemoryScope?.(value)}
                      value={memoryScope ?? memoryScopeOptions[0]?.value}
                      options={memoryScopeOptions.map((opt) => ({
                        label: opt.label,
                        value: opt.value,
                        description: opt.description,
                      }))}
                      searchPlaceholder="Search..."
                      placeholder="Memory"
                      preferUpward={false}
                      showSearch={false}
                    />
                    <span className="route-copy query-options-field-help">
                      Controls what Forge may read for this turn. New saved context still writes to this project.
                    </span>
                  </label>
                ) : null}

                <div className="route-field">
                  <span className="route-label">Token usage</span>
                  <div className="route-stack" style={{ gap: 8 }}>
                    <label className="views-toggle">
                      <input
                        aria-label={`${inputId}-show-token-usage`}
                        checked={showTokenUsage}
                        disabled={tokenUsageSaving}
                        onChange={(event) => {
                          void handleTokenUsageToggle(event.target.checked);
                        }}
                        type="checkbox"
                      />
                      <span>Show input and output tokens</span>
                    </label>
                  </div>
                  <span className="route-copy query-options-field-help">
                    Shows in/out tokens on each message and the session total at the top of the chat.
                  </span>
                </div>

              </div>
              <SettingsTab surface="composerToggles" />
            </section>
          ) : null}

          {activeSection === "permissions" ? (
            <section className="route-stack" aria-label="Permissions">
              <div className="route-stack" style={{ gap: 4, marginBottom: 4 }}>
                <h3 className="route-card-title" style={{ marginBottom: 0, fontWeight: 600 }}>
                  Permissions
                </h3>
                <p className="route-copy" style={{ margin: 0 }}>
                  Set allow / ask / deny here. Simple mode never opens IRB for this — Forge follows these policies while working.
                </p>
              </div>
              <SettingsTab surface="permissions" />
            </section>
          ) : null}

          {activeSection === "modelAvailability" ? (
            <section className="route-card route-stack" aria-label="Model headings">
              <div className="route-stack" style={{ gap: 4 }}>
                <h3 className="route-card-title" style={{ marginBottom: 0, fontWeight: 600 }}>
                  Model headings
                </h3>
                <p className="route-copy" style={{ margin: 0 }}>
                  Named headings n0 can allocate on a down-letter. Self copies the query-bar model
                  and thinking onto a new node. A later letter can change that node&apos;s model
                  anytime. Live node status shows what each node is on.
                </p>
              </div>
              <div className="route-stack" style={{ gap: 12 }}>
                {headings.map((row, index) => {
                  const efforts = reasoningEffortsForModelId(row.model) || [];
                  return (
                    <div className="model-availability-row is-selected" key={`${row.heading}-${index}`}>
                      <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
                        <input
                          aria-label={`Heading ${index + 1} name`}
                          className="route-input"
                          onChange={(event) => {
                            const next = headings.map((item, i) =>
                              i === index ? { ...item, heading: event.target.value } : item,
                            );
                            commitHeadings(next);
                          }}
                          placeholder="e.g. frontend deep"
                          type="text"
                          value={row.heading}
                        />
                        <SearchableDropdown
                          aria-label={`Heading ${index + 1} model`}
                          className="query-inline-select query-inline-select--opaque"
                          onValueChange={(value) => {
                            const next = headings.map((item, i) =>
                              i === index ? { ...item, model: value, thinking: "" } : item,
                            );
                            commitHeadings(next);
                          }}
                          options={[
                            { label: "Self (query bar)", value: SELF_MODEL_TOKEN },
                            ...modelOptions.map((token) => ({
                              label: modelDisplayLabel(token),
                              value: token,
                            })),
                          ]}
                          placeholder="Model"
                          showSearch={modelOptions.length > 8}
                          value={row.model}
                        />
                        <button
                          aria-label={`Remove heading ${index + 1}`}
                          className={`route-btn route-btn--secondary route-btn--small ${FOCUS_RING}`}
                          onClick={() => commitHeadings(headings.filter((_, i) => i !== index))}
                          title="Remove heading"
                          type="button"
                        >
                          Remove
                        </button>
                      </div>
                      {efforts.length > 0 && !isSelfModelToken(row.model) ? (
                        <div
                          aria-label={`Heading ${index + 1} thinking`}
                          role="group"
                          style={{ display: "inline-flex", gap: 4, alignItems: "center", marginTop: 8 }}
                        >
                          <span style={{ fontSize: "0.75rem", color: "var(--app-text-muted)" }}>Thinking:</span>
                          {efforts.map((effort) => (
                            <button
                              aria-pressed={row.thinking === effort}
                              className={`route-btn route-btn--small ${FOCUS_RING} ${row.thinking === effort ? "route-btn--primary" : "route-btn--secondary"}`}
                              key={effort}
                              onClick={() => {
                                const next = headings.map((item, i) =>
                                  i === index
                                    ? { ...item, thinking: item.thinking === effort ? "" : effort }
                                    : item,
                                );
                                commitHeadings(next);
                              }}
                              type="button"
                            >
                              {effort}
                            </button>
                          ))}
                        </div>
                      ) : null}
                    </div>
                  );
                })}
                <button
                  className={`route-btn route-btn--secondary ${FOCUS_RING}`}
                  onClick={() =>
                    commitHeadings([
                      ...headings,
                      { heading: "new heading", model: SELF_MODEL_TOKEN, thinking: "", when: "" },
                    ])
                  }
                  type="button"
                >
                  Add heading
                </button>
              </div>
            </section>
          ) : null}


          {activeSection === "voice" ? (
            <VoiceOptionsSection
              inputId={inputId}
              onChangeSttModel={onChangeSttModel}
              onChangeVoiceReply={onChangeVoiceReply}
              sttModel={sttModel}
              sttModelOptions={sttModelOptions}
              voiceReply={voiceReply}
            />
          ) : null}

          {activeSection === "micbutton" ? (
            <MicButtonOptionsSection
              inputId={inputId}
              modelOptions={modelOptions}
            />
          ) : null}

          {activeSection === "personalisation" ? <SettingsTab surface="personalization" /> : null}
          {activeSection === "appearance" ? <ViewsTab showView viewTitle="Chat display" /> : null}
          {activeSection === "keyboardShortcuts" ? (
            <section className="route-card route-stack">
              <div className="query-shortcuts-list">
                <KeyboardShortcutField
                  action="cycleThinking"
                  inputId={inputId}
                  label="Model thinking"
                  onChangeKeyboardShortcut={onChangeKeyboardShortcut}
                  onResetKeyboardShortcuts={onResetKeyboardShortcuts}
                  value={keyboardShortcuts.cycleThinking || DEFAULT_QUERY_KEYBOARD_SHORTCUTS.cycleThinking}
                />
                <KeyboardShortcutField
                  action="cycleFavoriteModels"
                  inputId={inputId}
                  label="Favourite models"
                  onChangeKeyboardShortcut={onChangeKeyboardShortcut}
                  onResetKeyboardShortcuts={onResetKeyboardShortcuts}
                  value={keyboardShortcuts.cycleFavoriteModels || DEFAULT_QUERY_KEYBOARD_SHORTCUTS.cycleFavoriteModels}
                />
              </div>
            </section>
          ) : null}
        </div>
      </div>
    </div>
  );
}
