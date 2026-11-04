"use client";

import {
  useCallback,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  Fragment,
  type HTMLAttributes,
  type MouseEvent as ReactMouseEvent,
  type ReactNode,
} from "react";
import { classNames } from "./classNames";

export interface DropdownOption {
  label: string;
  value: string;
  description?: string;
  disabled?: boolean;
  group?: string;
}

export interface DropdownContextAction {
  label: string;
  onSelect: (option: DropdownOption) => void;
  disabled?: boolean;
  danger?: boolean;
}

export interface SearchableDropdownProps extends Omit<HTMLAttributes<HTMLDivElement>, "onChange"> {
  options: DropdownOption[];
  value?: string;
  placeholder?: string;
  searchPlaceholder?: string;
  label?: string;
  onValueChange?: (value: string) => void;
  renderLabel?: (option: DropdownOption) => ReactNode;
  renderTriggerLabel?: (option: DropdownOption) => ReactNode;
  getOptionContextActions?: (option: DropdownOption) => DropdownContextAction[];
  preferUpward?: boolean;
  showSearch?: boolean;
  openRequestKey?: number;
}

const MENU_MAX_WIDTH = 500;
const CLIPPING_OVERFLOW = new Set(["hidden", "auto", "scroll", "clip"]);

/** Right edge of the tightest ancestor that clips horizontally (else the viewport). */
function clipRightEdge(container: HTMLElement): number {
  let right = window.innerWidth;
  let node = container.parentElement;
  while (node && node !== document.body) {
    if (CLIPPING_OVERFLOW.has(window.getComputedStyle(node).overflowX)) {
      right = Math.min(right, node.getBoundingClientRect().right);
    }
    node = node.parentElement;
  }
  return right;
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
  renderTriggerLabel,
  getOptionContextActions,
  preferUpward = true, // default upward
  showSearch = true,
  openRequestKey,
  ...props
}: SearchableDropdownProps) {
  const listboxId = useId();
  const containerRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const searchInputRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLUListElement>(null);
  const optionRefs = useRef<Array<HTMLButtonElement | null>>([]);
  const [open, setOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);
  const [openUpward, setOpenUpward] = useState(preferUpward);
  const [menuMaxWidth, setMenuMaxWidth] = useState<number | null>(null);
  const [contextMenu, setContextMenu] = useState<{
    x: number;
    y: number;
    option: DropdownOption;
    actions: DropdownContextAction[];
  } | null>(null);

  useEffect(() => {
    if (openRequestKey === undefined) return;
    setOpen(true);
  }, [openRequestKey]);

  useEffect(() => {
    if (!open) {
      setContextMenu(null);
    }
  }, [open]);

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
    // Keep the menu inside the column it opens in: a wider menu is cut off by
    // the column's overflow clip. Labels ellipsize, so narrower is safe.
    const room = clipRightEdge(containerRef.current) - rect.left - 8;
    setMenuMaxWidth(Math.max(rect.width, Math.min(MENU_MAX_WIDTH, room)));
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
      if (showSearch) {
        searchInputRef.current?.focus();
        return;
      }
      triggerRef.current?.focus();
    });
    return () => cancelAnimationFrame(handle);
  }, [open, showSearch]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!open) return;
    setActiveIndex((current) => {
      if (filteredOptions.length === 0) return 0;
      if (current < filteredOptions.length && !filteredOptions[current]?.disabled) return current;
      const next = filteredOptions.findIndex((option) => !option.disabled);
      return Math.max(0, next);
    });
  }, [filteredOptions, open]);

  useEffect(() => {
    if (!open) return;
    const activeOption = optionRefs.current[activeIndex];
    if (!activeOption) return;
    activeOption.scrollIntoView?.({ block: "nearest" });
  }, [activeIndex, filteredOptions, open]);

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
    setContextMenu(null);
    setOpen(false);
    triggerRef.current?.focus();
  }, [onValueChange]);

  const openOptionContextMenu = useCallback((event: ReactMouseEvent<HTMLButtonElement>, option: DropdownOption) => {
    if (option.disabled || !getOptionContextActions) {
      return;
    }
    const actions = getOptionContextActions(option).filter((action) => action.label.trim());
    if (actions.length === 0) {
      return;
    }
    event.preventDefault();
    event.stopPropagation();
    setContextMenu({
      x: event.clientX,
      y: event.clientY,
      option,
      actions,
    });
  }, [getOptionContextActions]);

  const selectContextAction = useCallback((action: DropdownContextAction) => {
    if (!contextMenu || action.disabled) {
      return;
    }
    action.onSelect(contextMenu.option);
    setContextMenu(null);
    setOpen(false);
    triggerRef.current?.focus();
  }, [contextMenu]);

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
    maxWidth: menuMaxWidth !== null && menuMaxWidth > 0 ? `${Math.floor(menuMaxWidth)}px` : `${MENU_MAX_WIDTH}px`,
    zIndex: 99999,
    background: "var(--app-bg-base, var(--app-surface))",
    border: "1px solid var(--app-border-strong, var(--app-border))",
    borderRadius: "var(--sdd-menu-radius, 8px)",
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
          borderRadius: "var(--sdd-trigger-radius, 6px)",
          color: "var(--app-text)",
          cursor: "pointer",
          fontSize: "0.87rem",
          fontWeight: 600,
          width: "100%",
          // Let the grid track shrink to the field so a long label ellipsizes
          // instead of pushing the trigger past its column.
          minWidth: 0,
          transition: "border-color 150ms ease",
          textAlign: "left",
        }}
      >
        <span className="sdd-trigger__label" style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", flex: 1 }}>
          {selected ? (renderTriggerLabel ? renderTriggerLabel(selected) : renderLabel ? renderLabel(selected) : selected.label) : (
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
                  borderRadius: "var(--sdd-input-radius, 6px)",
                  outline: "none",
                  fontFamily: "inherit"
                }}
              />
            </div>
          )}

          {/* Options list */}
          <ul
            ref={listRef}
            id={listboxId}
            role="listbox"
            aria-label={label}
            aria-activedescendant={filteredOptions[activeIndex] ? `${listboxId}-option-${activeIndex}` : undefined}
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
                const previousGroup = filteredOptions[index - 1]?.group ?? "";
                const currentGroup = option.group ?? "";
                const showDivider = index > 0 && previousGroup !== currentGroup;
                return (
                  <Fragment key={option.value}>
                    {showDivider ? (
                      <li className="sdd-option-divider" role="separator" />
                    ) : null}
                    <li role="none">
                    <button
                      id={`${listboxId}-option-${index}`}
                      ref={(node) => {
                        optionRefs.current[index] = node;
                      }}
                      type="button"
                      role="option"
                      aria-selected={isSelected}
                      disabled={option.disabled}
                      onClick={() => selectOption(option)}
                      onContextMenu={(event) => openOptionContextMenu(event, option)}
                      onMouseEnter={() => setActiveIndex(index)}
                      className={`sdd-option${isSelected ? " sdd-option--selected" : ""}${isActive ? " sdd-option--active" : ""}`}
                      style={{
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "space-between",
                        width: "100%",
                        padding: "8px 10px",
                        border: "none",
                        borderRadius: "var(--sdd-option-radius, 4px)",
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
                  </Fragment>
                );
              })
            )}
          </ul>

          {contextMenu ? (
            <div
              className="context-menu sdd-context-menu"
              onClick={(event) => event.stopPropagation()}
              onMouseDown={(event) => event.stopPropagation()}
              style={{ left: contextMenu.x, top: contextMenu.y }}
            >
              {contextMenu.actions.map((action) => (
                <button
                  className={`context-menu-item${action.danger ? " context-menu-item--danger" : ""}`}
                  disabled={action.disabled}
                  key={action.label}
                  onClick={() => selectContextAction(action)}
                  type="button"
                >
                  {action.label}
                </button>
              ))}
            </div>
          ) : null}
        </div>
      )}
    </div>
  );
}
