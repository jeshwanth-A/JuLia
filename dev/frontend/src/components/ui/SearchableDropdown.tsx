"use client";

import {
  useCallback,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type HTMLAttributes,
} from "react";
import { classNames } from "./classNames";

export interface DropdownOption {
  label: string;
  value: string;
  disabled?: boolean;
  group?: string;
}

export interface SearchableDropdownProps extends Omit<HTMLAttributes<HTMLDivElement>, "onChange"> {
  options: DropdownOption[];
  value?: string;
  placeholder?: string;
  searchPlaceholder?: string;
  label?: string;
  onValueChange?: (value: string) => void;
  renderLabel?: (option: DropdownOption) => React.ReactNode;
  preferUpward?: boolean;
  showSearch?: boolean;
}

export function SearchableDropdown({
  className,
  style,
  options,
  value,
  placeholder = "Select…",
  searchPlaceholder = "Search...",
  label,
  onValueChange,
  renderLabel,
  preferUpward = true, // default upward
  showSearch = true,
  ...props
}: SearchableDropdownProps) {
  const listboxId = useId();
  const containerRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const searchInputRef = useRef<HTMLInputElement>(null);
  const [open, setOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);
  const [openUpward, setOpenUpward] = useState(preferUpward);

  const filteredOptions = useMemo(() => {
    if (!searchQuery.trim()) return options;
    const lower = searchQuery.toLowerCase();
    return options.filter(
      (o) =>
        o.label.toLowerCase().includes(lower) ||
        o.value.toLowerCase().includes(lower)
    );
  }, [options, searchQuery]);

  const selected = useMemo(
    () => options.find((option) => option.value === value),
    [options, value]
  );

  // Determine which direction to open based on available space
  useEffect(() => {
    if (!open || !containerRef.current) return;
    const rect = containerRef.current.getBoundingClientRect();
    const spaceBelow = window.innerHeight - rect.bottom;
    const spaceAbove = rect.top;
    // Open upward if not enough space below (need 280px) or preferUpward is set
    if (preferUpward && spaceAbove > 200) {
      setOpenUpward(true);
    } else if (spaceBelow < 280 && spaceAbove > spaceBelow) {
      setOpenUpward(true);
    } else {
      setOpenUpward(false);
    }
  }, [open, preferUpward]);

  useEffect(() => {
    if (!open) {
      setSearchQuery("");
      return;
    }
    const idx = filteredOptions.findIndex((o) => o.value === value && !o.disabled);
    setActiveIndex(Math.max(0, idx));
    const handle = requestAnimationFrame(() => {
      searchInputRef.current?.focus();
    });
    return () => cancelAnimationFrame(handle);
  }, [open]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!open) return;
    const onPointerDown = (event: MouseEvent) => {
      if (!containerRef.current?.contains(event.target as Node)) {
        setOpen(false);
      }
    };
    window.addEventListener("mousedown", onPointerDown);
    return () => window.removeEventListener("mousedown", onPointerDown);
  }, [open]);

  const selectOption = useCallback((option: DropdownOption) => {
    if (option.disabled) return;
    onValueChange?.(option.value);
    setOpen(false);
    triggerRef.current?.focus();
  }, [onValueChange]);

  const handleTriggerKeyDown = useCallback((e: React.KeyboardEvent<HTMLButtonElement>) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      setOpen(true);
    } else if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      setOpen((c) => !c);
    } else if (e.key === "Escape") {
      setOpen(false);
    }
  }, []);

  const handleContainerKeyDown = useCallback((e: React.KeyboardEvent<HTMLDivElement>) => {
    if (!open) return;
    if (e.key === "Escape") {
      e.preventDefault();
      setOpen(false);
      triggerRef.current?.focus();
    } else if (e.key === "ArrowDown") {
      e.preventDefault();
      setActiveIndex((cur) => {
        for (let i = 1; i <= filteredOptions.length; i++) {
          const next = (cur + i) % filteredOptions.length;
          if (!filteredOptions[next]?.disabled) return next;
        }
        return cur;
      });
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActiveIndex((cur) => {
        for (let i = 1; i <= filteredOptions.length; i++) {
          const next = (cur - i + filteredOptions.length) % filteredOptions.length;
          if (!filteredOptions[next]?.disabled) return next;
        }
        return cur;
      });
    } else if (e.key === "Enter") {
      const option = filteredOptions[activeIndex];
      if (option && !option.disabled) {
        e.preventDefault();
        selectOption(option);
      }
    }
  }, [open, filteredOptions, activeIndex, selectOption]);

  const menuStyle: React.CSSProperties = {
    position: "absolute",
    left: 0,
    minWidth: "100%",
    width: "max-content",
    maxWidth: "500px",
    zIndex: 99999,
    background: "var(--app-bg-base, var(--app-surface))",
    border: "1px solid var(--app-border-strong, var(--app-border))",
    borderRadius: 0,
    boxShadow: "0 8px 32px rgba(0,0,0,0.8)",
    display: "flex",
    flexDirection: "column",
    overflow: "hidden",
    maxHeight: "280px",
    ...(openUpward
      ? { bottom: "calc(100% + 6px)", top: "auto" }
      : { top: "calc(100% + 6px)", bottom: "auto" }),
  };

  return (
    <div
      {...props}
      ref={containerRef}
      className={classNames("ui-dropdown ui-searchable-dropdown", className, open ? "ui-dropdown--open" : "")}
      style={{ position: "relative", display: "inline-grid", ...style }}
      onKeyDown={handleContainerKeyDown}
    >
      <button
        ref={triggerRef}
        type="button"
        aria-label={props["aria-label"] ?? label ?? "Select option"}
        aria-controls={listboxId}
        aria-expanded={open}
        aria-haspopup="listbox"
        className="sdd-trigger"
        onClick={() => setOpen((c) => !c)}
        onKeyDown={handleTriggerKeyDown}
        style={{
          display: "inline-flex",
          alignItems: "center",
          justifyContent: "space-between",
          gap: 8,
          minHeight: 40,
          padding: "8px 12px",
          background: "var(--app-surface-raised)",
          border: `1.5px solid ${open ? "var(--app-text)" : "var(--app-border)"}`,
          borderRadius: 0,
          color: "var(--app-text)",
          cursor: "pointer",
          fontSize: "0.87rem",
          fontWeight: 600,
          width: "100%",
          transition: "border-color 150ms ease",
          textAlign: "left",
        }}
      >
        <span className="sdd-trigger__label" style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", flex: 1 }}>
          {selected ? (renderLabel ? renderLabel(selected) : selected.label) : (
            <span style={{ color: "var(--app-text-muted)" }}>{placeholder}</span>
          )}
        </span>
        <span aria-hidden="true" className={`sdd-trigger__caret${open ? " sdd-trigger__caret--open" : ""}`}>
          <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
            <path d="m4 6 4 4 4-4" />
          </svg>
        </span>
      </button>

      {open && (
        <div className="sdd-menu" style={menuStyle}>
          {/* Search input */}
          {showSearch && (
            <div className="sdd-menu__search" style={{ padding: "8px", borderBottom: "1px solid var(--app-border-subtle, var(--app-border))", flexShrink: 0 }}>
              <input
                ref={searchInputRef}
                type="text"
                placeholder={searchPlaceholder}
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                style={{
                  width: "100%",
                  padding: "6px 10px",
                  fontSize: "0.85rem",
                  background: "var(--app-surface-raised)",
                  color: "var(--app-text)",
                  border: "1px solid var(--app-border)",
                  borderRadius: 0,
                  outline: "none",
                  fontFamily: "inherit"
                }}
              />
            </div>
          )}

          {/* Options list */}
          <ul
            id={listboxId}
            role="listbox"
            aria-label={label}
            style={{
              listStyle: "none",
              margin: 0,
              padding: "4px",
              overflowY: "auto",
              flex: 1,
            }}
          >
            {filteredOptions.length === 0 ? (
              <li style={{ padding: "10px 12px", color: "var(--app-text-muted)", fontSize: "0.82rem", textAlign: "center" }}>
                No matches
              </li>
            ) : (
              filteredOptions.map((option, index) => {
                const isSelected = option.value === value;
                const isActive = index === activeIndex;
                return (
                  <li key={option.value} role="none">
                    <button
                      type="button"
                      role="option"
                      aria-selected={isSelected}
                      disabled={option.disabled}
                      onClick={() => selectOption(option)}
                      onMouseEnter={() => setActiveIndex(index)}
                      className={`sdd-option${isSelected ? " sdd-option--selected" : ""}${isActive ? " sdd-option--active" : ""}`}
                      style={{
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "space-between",
                        width: "100%",
                        padding: "8px 10px",
                        border: "none",
                        borderRadius: 0,
                        fontSize: "0.87rem",
                        textAlign: "left",
                        cursor: option.disabled ? "not-allowed" : "pointer",
                        background: isActive ? "var(--app-surface-raised)" : "transparent",
                        color: option.disabled ? "var(--app-text-dim)" : isSelected ? "var(--app-text)" : "var(--app-text-muted)",
                        fontWeight: isSelected ? 700 : 400,
                        opacity: option.disabled ? 0.5 : 1,
                        transition: "background 80ms ease",
                      }}
                    >
                      <span style={{ flex: 1, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                        {renderLabel ? renderLabel(option) : option.label}
                      </span>
                      {isSelected && (
                        <span className="sdd-option__check" style={{ fontSize: 11, marginLeft: 6, color: "var(--app-text-muted)" }}>
                          <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                            <path d="m3.5 8 2.5 2.5 6-6" />
                          </svg>
                        </span>
                      )}
                    </button>
                  </li>
                );
              })
            )}
          </ul>
        </div>
      )}
    </div>
  );
}
