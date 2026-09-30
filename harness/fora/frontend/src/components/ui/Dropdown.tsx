"use client";

import {
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type CSSProperties,
  type HTMLAttributes,
  type KeyboardEvent,
} from "react";

import { classNames } from "./classNames";

export interface DropdownOption {
  label: string;
  value: string;
  disabled?: boolean;
}

export interface DropdownProps extends Omit<HTMLAttributes<HTMLDivElement>, "onChange"> {
  options: DropdownOption[];
  value?: string;
  placeholder?: string;
  label?: string;
  onValueChange?: (value: string) => void;
}

const containerStyle: CSSProperties = {
  display: "inline-grid",
  minWidth: 180,
  position: "relative",
};

const triggerStyle: CSSProperties = {
  alignItems: "center",
  background: "var(--app-surface-raised)",
  border: "none",
  borderRadius: "var(--app-btn-radius, 6px)",
  boxShadow: "inset 0 0 0 1px var(--app-border)",
  color: "var(--app-text)",
  cursor: "pointer",
  display: "inline-flex",
  gap: 10,
  justifyContent: "space-between",
  minHeight: 32,
  padding: "0.4rem 0.7rem",
  width: "100%",
};

const menuStyle: CSSProperties = {
  background: "var(--app-surface-overlay)",
  border: "1px solid var(--app-border-strong, var(--app-border))",
  borderRadius: "var(--app-card-radius, 8px)",
  boxShadow: "var(--app-shadow-overlay, var(--shadow-float))",
  display: "grid",
  gap: 4,
  listStyle: "none",
  margin: 0,
  maxHeight: 260,
  overflow: "auto",
  padding: 6,
  position: "absolute",
  top: "calc(100% + 6px)",
  width: "100%",
  zIndex: 120,
};

const optionStyle: CSSProperties = {
  alignItems: "center",
  background: "transparent",
  border: "none",
  borderRadius: "var(--sdd-option-radius, 5px)",
  color: "var(--app-text)",
  cursor: "pointer",
  display: "flex",
  fontSize: "0.88rem",
  justifyContent: "flex-start",
  minHeight: 34,
  padding: "0.45rem 0.6rem",
  textAlign: "left",
  width: "100%",
};

function findNextEnabledIndex(options: DropdownOption[], startIndex: number, delta: 1 | -1): number {
  if (!options.length) return -1;

  let cursor = startIndex;
  for (let step = 0; step < options.length; step += 1) {
    cursor = (cursor + delta + options.length) % options.length;
    if (!options[cursor]?.disabled) {
      return cursor;
    }
  }
  return -1;
}

export function Dropdown({
  className,
  style,
  options,
  value,
  placeholder = "Select…",
  label,
  onValueChange,
  ...props
}: DropdownProps) {
  const listboxId = useId();
  const containerRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLUListElement>(null);
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);

  const selected = useMemo(() => options.find((option) => option.value === value), [options, value]);

  useEffect(() => {
    if (!open) return;

    const selectedIndex = options.findIndex((option) => option.value === value && !option.disabled);
    if (selectedIndex >= 0) {
      setActiveIndex(selectedIndex);
    } else {
      setActiveIndex(options.findIndex((option) => !option.disabled));
    }
    const focusHandle = requestAnimationFrame(() => {
      menuRef.current?.focus();
    });
    return () => cancelAnimationFrame(focusHandle);
  }, [open, options, value]);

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

  const selectOption = (option: DropdownOption) => {
    if (option.disabled) return;
    onValueChange?.(option.value);
    setOpen(false);
    triggerRef.current?.focus();
  };

  const handleTriggerKeyDown = (event: KeyboardEvent<HTMLButtonElement>) => {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      setOpen(true);
      return;
    }
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      setOpen((current) => !current);
      return;
    }
    if (event.key === "Escape") {
      setOpen(false);
    }
  };

  const handleMenuKeyDown = (event: KeyboardEvent<HTMLUListElement>) => {
    if (event.key === "Escape") {
      event.preventDefault();
      setOpen(false);
      triggerRef.current?.focus();
      return;
    }
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActiveIndex((current) => findNextEnabledIndex(options, Math.max(current, -1), 1));
      return;
    }
    if (event.key === "ArrowUp") {
      event.preventDefault();
      setActiveIndex((current) =>
        findNextEnabledIndex(options, current === -1 ? 0 : current, -1),
      );
      return;
    }
    if (event.key === "Home") {
      event.preventDefault();
      setActiveIndex(options.findIndex((option) => !option.disabled));
      return;
    }
    if (event.key === "End") {
      event.preventDefault();
      const reversed = [...options].reverse();
      const reversedIndex = reversed.findIndex((option) => !option.disabled);
      if (reversedIndex >= 0) {
        setActiveIndex(options.length - reversedIndex - 1);
      }
      return;
    }
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      const option = options[activeIndex];
      if (option && !option.disabled) {
        selectOption(option);
      }
    }
  };

  return (
    <div
      {...props}
      ref={containerRef}
      className={classNames("ui-dropdown", className)}
      style={{ ...containerStyle, ...style }}
    >
      <button
        ref={triggerRef}
        type="button"
        aria-label={props["aria-label"] ?? label ?? "Select option"}
        aria-controls={listboxId}
        aria-expanded={open}
        aria-haspopup="listbox"
        className="ui-dropdown__trigger focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]"
        onClick={() => setOpen((current) => !current)}
        onKeyDown={handleTriggerKeyDown}
        style={triggerStyle}
      >
        <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
          {selected?.label ?? placeholder}
        </span>
        <span aria-hidden="true" style={{ color: "var(--app-text-muted)", fontSize: "0.75rem" }}>
          ▾
        </span>
      </button>

      {open ? (
        <ul
          ref={menuRef}
          id={listboxId}
          role="listbox"
          aria-label={label}
          className="ui-dropdown__menu"
          style={menuStyle}
          tabIndex={-1}
          onKeyDown={handleMenuKeyDown}
        >
          {options.map((option, index) => {
            const selectedOption = option.value === value;
            const active = index === activeIndex;

            return (
              <li key={option.value} role="none">
                <button
                  type="button"
                  role="option"
                  aria-selected={selectedOption}
                  disabled={option.disabled}
                  onClick={() => selectOption(option)}
                  onMouseEnter={() => setActiveIndex(index)}
                  className="ui-dropdown__option"
                  style={{
                    ...optionStyle,
                    ...(active ? { background: "var(--app-surface-raised)" } : {}),
                    ...(selectedOption ? { color: "var(--primary)", fontWeight: 600 } : {}),
                    ...(option.disabled ? { color: "var(--app-text-muted)", cursor: "not-allowed", opacity: 0.64 } : {}),
                  }}
                >
                  {option.label}
                </button>
              </li>
            );
          })}
        </ul>
      ) : null}
    </div>
  );
}
