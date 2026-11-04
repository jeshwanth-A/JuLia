"use client";

import { useState, type ReactNode } from "react";

import type { PluginSettingsSchemaGroup, SettingSchemaItem, SettingsPayload } from "@/lib/api";

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function getPathValue(source: unknown, path: string): unknown {
  const parts = path.split(".").filter(Boolean);
  let current: unknown = source;
  for (const part of parts) {
    if (!isRecord(current)) {
      return undefined;
    }
    current = current[part];
  }
  return current;
}

function toStringArray(value: unknown, fallback: unknown): string[] {
  const source = Array.isArray(value) ? value : Array.isArray(fallback) ? fallback : [];
  return source.map((item) => String(item).trim()).filter(Boolean);
}

function toNumberValue(value: unknown, fallback: number): number {
  if (typeof value === "number" && Number.isFinite(value)) {
    return value;
  }
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : fallback;
}

function normalizeColor(value: unknown, fallback: unknown): string {
  const fallbackValue =
    typeof fallback === "string" && /^#[0-9a-fA-F]{6}$/.test(fallback) ? fallback : "#4e9ec7";
  if (typeof value === "string" && /^#[0-9a-fA-F]{6}$/.test(value)) {
    return value;
  }
  return fallbackValue;
}

interface SettingsToggleProps {
  checked: boolean;
  ariaLabel: string;
  disabled?: boolean;
  onChange: (checked: boolean) => void;
}

function SettingsToggle({ checked, ariaLabel, disabled, onChange }: SettingsToggleProps) {
  return (
    <button
      aria-checked={checked}
      aria-label={ariaLabel}
      className={`settings-toggle${checked ? " settings-toggle--on" : ""}`}
      disabled={disabled}
      onClick={() => onChange(!checked)}
      role="switch"
      type="button"
    >
      <span className="settings-toggle__thumb" />
    </button>
  );
}

interface SettingsRendererProps {
  schemaGroups: PluginSettingsSchemaGroup[];
  settings: SettingsPayload | null;
  disabled?: boolean;
  savingPath?: string | null;
  onChange: (path: string, spec: SettingSchemaItem, value: unknown) => void;
}

export function SettingsRenderer({ schemaGroups, settings, disabled, savingPath, onChange }: SettingsRendererProps) {
  const payload = settings ?? {};
  const [revealedSecrets, setRevealedSecrets] = useState<Set<string>>(new Set());

  const toggleSecretVisibility = (path: string) => {
    setRevealedSecrets((current) => {
      const next = new Set(current);
      if (next.has(path)) {
        next.delete(path);
      } else {
        next.add(path);
      }
      return next;
    });
  };

  /** Resolve the effective path for reading/writing a setting value. */
  const resolvePath = (section: PluginSettingsSchemaGroup, spec: SettingSchemaItem): string => {
    if (typeof spec.path === "string" && spec.path.trim()) {
      return spec.path.trim();
    }
    return `plugin.${section.namespace}.${spec.key}`;
  };

  /** Check whether a depends_on constraint is satisfied for a given section. */
  const isDependencyMet = (section: PluginSettingsSchemaGroup, spec: SettingSchemaItem): boolean => {
    const dep = spec.depends_on;
    if (!dep || typeof dep.key !== "string") {
      return true;
    }
    // Look up the sibling setting by its key within the same section.
    const siblingSpec = section.schema.find((s) => s.key === dep.key);
    const siblingPath = siblingSpec ? resolvePath(section, siblingSpec) : `plugin.${section.namespace}.${dep.key}`;
    const siblingDefault = siblingSpec?.default;
    const siblingValue = getPathValue(payload, siblingPath) ?? siblingDefault;
    // Use strict equality for primitive values.
    return siblingValue === dep.value;
  };

  if (!schemaGroups.length) {
    return <p className="route-card route-empty">No plugin settings schema found.</p>;
  }

  return (
    <div className="route-stack">
      {schemaGroups.map((section) => {
        const grouped = section.schema.reduce<Record<string, SettingSchemaItem[]>>((acc, spec) => {
          const name = typeof spec.group === "string" && spec.group.trim() ? spec.group.trim() : "General";
          if (!acc[name]) {
            acc[name] = [];
          }
          acc[name].push(spec);
          return acc;
        }, Object.create(null) as Record<string, SettingSchemaItem[]>);

        return (
          <section className="route-card" key={section.plugin_id}>
            <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16, flexWrap: "wrap" }}>
              <div className="route-stack" style={{ gap: 6 }}>
                <h3 className="route-card-title" style={{ marginBottom: 0 }}>{section.plugin_name}</h3>
              </div>
            </div>
            <div className="route-stack" style={{ marginTop: 16 }}>
              <div className="route-stack">
                {Object.entries(grouped).map(([groupName, specs]) => (
                  <div key={`${section.plugin_id}-${groupName}`}>
                    <h3 className="settings-panel__group-title">{groupName}</h3>
                    <div className="route-stack">
                      {specs.map((spec) => {
                        const canonicalPath = resolvePath(section, spec);
                        const value = getPathValue(payload, canonicalPath) ?? spec.default;
                        const isSaving = savingPath === canonicalPath;
                        const depMet = isDependencyMet(section, spec);
                        const isDisabled = Boolean(disabled || isSaving || !depMet);
                        const label = spec.label ?? spec.key;
                        const description = spec.description ?? "";

                        let control: ReactNode = null;

                        if (spec.type === "bool") {
                          const checked = Boolean(value);
                          control = (
                            <SettingsToggle
                              ariaLabel={label}
                              checked={checked}
                              disabled={isDisabled}
                              onChange={(nextChecked) => onChange(canonicalPath, spec, nextChecked)}
                            />
                          );
                        } else if (spec.type === "int" || spec.type === "float") {
                          const fallback = typeof spec.default === "number" ? spec.default : 0;
                          const numeric = toNumberValue(value, fallback);
                          const min = typeof spec.min === "number" ? spec.min : undefined;
                          const max = typeof spec.max === "number" ? spec.max : undefined;
                          const step = spec.type === "int" ? 1 : 0.1;
                          const applyNumericValue = (nextValue: number) => {
                            if (!Number.isFinite(nextValue)) {
                              return;
                            }
                            let bounded = nextValue;
                            if (typeof min === "number") {
                              bounded = Math.max(min, bounded);
                            }
                            if (typeof max === "number") {
                              bounded = Math.min(max, bounded);
                            }
                            onChange(canonicalPath, spec, spec.type === "int" ? Math.round(bounded) : bounded);
                          };
                          control = (
                            <div className="route-stack">
                              {typeof min === "number" && typeof max === "number" && max > min && (
                                <input
                                  aria-label={`${label} range`}
                                  disabled={isDisabled}
                                  max={max}
                                  min={min}
                                  onChange={(event) => applyNumericValue(Number(event.target.value))}
                                  onKeyDown={(event) => {
                                    if (event.key === "PageUp") {
                                      event.preventDefault();
                                      applyNumericValue(numeric + step * 10);
                                      return;
                                    }
                                    if (event.key === "PageDown") {
                                      event.preventDefault();
                                      applyNumericValue(numeric - step * 10);
                                      return;
                                    }
                                    if (event.key === "ArrowUp") {
                                      event.preventDefault();
                                      applyNumericValue(numeric + step);
                                      return;
                                    }
                                    if (event.key === "ArrowDown") {
                                      event.preventDefault();
                                      applyNumericValue(numeric - step);
                                    }
                                  }}
                                  step={step}
                                  type="range"
                                  value={numeric}
                                />
                              )}
                              <input
                                aria-label={label}
                                className="route-input"
                                disabled={isDisabled}
                                max={max}
                                min={min}
                                defaultValue={numeric}
                                key={`${canonicalPath}-${numeric}`}
                                onBlur={(event) => {
                                  const raw = event.currentTarget.value.trim();
                                  const parsed = raw ? Number(raw) : Number.NaN;
                                  if (!Number.isFinite(parsed)) {
                                    event.currentTarget.value = String(numeric);
                                    return;
                                  }
                                  let bounded = parsed;
                                  if (typeof min === "number") bounded = Math.max(min, bounded);
                                  if (typeof max === "number") bounded = Math.min(max, bounded);
                                  bounded = spec.type === "int" ? Math.round(bounded) : bounded;
                                  event.currentTarget.value = String(bounded);
                                  applyNumericValue(bounded);
                                }}
                                onKeyDown={(event) => {
                                  if (event.key === "Enter") {
                                    event.preventDefault();
                                    event.currentTarget.blur();
                                  }
                                }}
                                step={step}
                                type="number"
                              />
                            </div>
                          );
                        } else if (spec.type === "choice") {
                          const baseChoices = Array.isArray(spec.choices)
                            ? spec.choices.map((item) => String(item).trim()).filter(Boolean)
                            : [];
                          const selected = typeof value === "string" ? value : String(value ?? "");
                          const choices =
                            selected && !baseChoices.includes(selected) ? [...baseChoices, selected] : baseChoices;
                          const selectedValue = selected || choices[0] || "";
                          control = (
                            <select
                              aria-label={label}
                              className="route-select"
                              disabled={isDisabled}
                              onChange={(event) => onChange(canonicalPath, spec, event.target.value)}
                              value={selectedValue}
                            >
                              {choices.map((choice) => (
                                <option key={choice} value={choice}>
                                  {choice}
                                </option>
                              ))}
                            </select>
                          );
                        } else if (spec.type === "multi_choice") {
                          const choices = Array.isArray(spec.choices)
                            ? spec.choices.map((item) => String(item).trim()).filter(Boolean)
                            : [];
                          const selectedValues = toStringArray(value, spec.default);
                          const selectedSet = new Set(selectedValues);

                          if (choices.length > 0) {
                            control = (
                              <div className="settings-choice-list">
                                {choices.map((choice) => (
                                  <div className="settings-choice-item" key={choice}>
                                    <span className="settings-choice-label">{choice}</span>
                                    <SettingsToggle
                                      ariaLabel={`${label}: ${choice}`}
                                      checked={selectedSet.has(choice)}
                                      disabled={isDisabled}
                                      onChange={(nextChecked) => {
                                        const next = new Set(selectedSet);
                                        if (nextChecked) {
                                          next.add(choice);
                                        } else {
                                          next.delete(choice);
                                        }
                                        onChange(canonicalPath, spec, Array.from(next));
                                      }}
                                    />
                                  </div>
                                ))}
                              </div>
                            );
                          } else {
                            const joined = selectedValues.join(", ");
                            control = (
                              <input
                                aria-label={label}
                                className="route-input"
                                defaultValue={joined}
                                disabled={isDisabled}
                                key={`${canonicalPath}-${joined}`}
                                onBlur={(event) =>
                                  onChange(
                                    canonicalPath,
                                    spec,
                                    event.target.value
                                      .split(",")
                                      .map((item) => item.trim())
                                      .filter(Boolean),
                                  )
                                }
                                type="text"
                              />
                            );
                          }
                        } else if (spec.type === "color") {
                          const colorValue = normalizeColor(value, spec.default);
                          control = (
                            <div className="flex items-center gap-3">
                              <input
                                aria-label={label}
                                className="route-input"
                                disabled={isDisabled}
                                onChange={(event) => onChange(canonicalPath, spec, event.target.value)}
                                type="color"
                                value={colorValue}
                                style={{ height: 40, width: 68, padding: 6 }}
                              />
                              <code className="route-empty">{colorValue}</code>
                            </div>
                          );
                        } else if (spec.type === "secret") {
                          const textValue = typeof value === "string" ? value : String(value ?? "");
                          const isRevealed = revealedSecrets.has(canonicalPath);
                          control = (
                            <div className="settings-secret-field">
                              <input
                                aria-label={label}
                                autoComplete="new-password"
                                className="route-input"
                                defaultValue={textValue}
                                disabled={isDisabled}
                                key={`${canonicalPath}-${textValue}`}
                                onBlur={(event) => {
                                  if (event.currentTarget.value !== textValue) {
                                    onChange(canonicalPath, spec, event.currentTarget.value);
                                  }
                                }}
                                type={isRevealed ? "text" : "password"}
                              />
                              <button
                                aria-label={`${isRevealed ? "Hide" : "Reveal"} ${label}`}
                                className="route-btn route-btn--small route-btn--secondary"
                                disabled={isDisabled}
                                onClick={() => toggleSecretVisibility(canonicalPath)}
                                type="button"
                              >
                                {isRevealed ? "Hide" : "Reveal"}
                              </button>
                            </div>
                          );
                        } else {
                          const textValue = typeof value === "string" ? value : String(value ?? "");
                          control = (
                            <input
                              aria-label={label}
                              className="route-input"
                              defaultValue={textValue}
                              disabled={isDisabled}
                              key={`${canonicalPath}-${textValue}`}
                              onBlur={(event) => {
                                if (event.currentTarget.value !== textValue) {
                                  onChange(canonicalPath, spec, event.currentTarget.value);
                                }
                              }}
                              type="text"
                            />
                          );
                        }

                        return (
                          <div className={`settings-item${!depMet ? " settings-item--disabled" : ""}`} key={canonicalPath}>
                            <div className="settings-item__header">
                              <label className="settings-item__label">{label}</label>
                              {isSaving && <span className="route-chip">Saving...</span>}
                            </div>
                            {control}
                            {description && <p className="settings-item__description">{description}</p>}
                          </div>
                        );
                      })}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </section>
        );
      })}
    </div>
  );
}
