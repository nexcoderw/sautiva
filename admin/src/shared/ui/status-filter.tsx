"use client";

import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";

import { IconButton } from "@/shared/ui/icon-button";
import { Icon } from "@/shared/ui/icon";
import styles from "./status-filter.module.css";

export type StatusOption<T extends string> = {
  readonly value: T;
  readonly label: string;
};

export function StatusFilter<T extends string>({
  options,
  status,
  pending = false,
  onChange,
}: {
  readonly options: readonly StatusOption<T>[];
  readonly status: T | undefined;
  readonly pending?: boolean;
  readonly onChange: (status: T | undefined) => void;
}) {
  const filters = [{ value: undefined, label: "All" }, ...options];
  const menuId = useId();
  const wrapper = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const [open, setOpen] = useState(false);
  const currentLabel =
    filters.find((filter) => filter.value === status)?.label ?? "All";
  useEffect(() => {
    if (!open) return;
    function closeOnOutsidePress(event: PointerEvent) {
      if (
        event.target instanceof Node &&
        wrapper.current?.contains(event.target)
      )
        return;
      setOpen(false);
    }
    document.addEventListener("pointerdown", closeOnOutsidePress);
    return () => {
      document.removeEventListener("pointerdown", closeOnOutsidePress);
    };
  }, [open]);
  function close() {
    setOpen(false);
    trigger.current?.focus();
  }
  function choose(value: T | undefined) {
    if (pending) return;
    close();
    if (value !== status) onChange(value);
  }
  function handleKeys(event: KeyboardEvent<HTMLDivElement>) {
    if (!open) return;
    if (event.key === "Escape") {
      event.preventDefault();
      close();
      return;
    }
    const options = Array.from(
      event.currentTarget.querySelectorAll<HTMLButtonElement>(
        "[data-status-option]",
      ),
    );
    // From the icon (index -1), ArrowDown enters at the first option and ArrowUp at the last.
    const index = options.findIndex(
      (option) => option === document.activeElement,
    );
    const last = options.length - 1;
    const moves: Record<string, number> = {
      ArrowDown: index >= last ? 0 : index + 1,
      ArrowUp: index <= 0 ? last : index - 1,
      Home: 0,
      End: last,
    };
    const next = moves[event.key];
    if (next === undefined) return;
    event.preventDefault();
    options[next]?.focus();
  }
  return (
    <div
      ref={wrapper}
      className={styles.filter}
      onKeyDown={handleKeys}
      onBlur={(event) => {
        const destination = event.relatedTarget;
        if (
          !(destination instanceof Node) ||
          !event.currentTarget.contains(destination)
        ) {
          setOpen(false);
        }
      }}
    >
      <IconButton
        ref={trigger}
        icon="filter"
        label={`Filter by status: ${currentLabel}`}
        variant="outline"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        onClick={() => setOpen((value) => !value)}
      />
      {status ? <span className={styles.indicator} aria-hidden="true" /> : null}
      {open ? (
        <div
          id={menuId}
          className={styles.menu}
          role="group"
          aria-label="Filter by status"
        >
          <p className={styles.heading} aria-hidden="true">
            Status
          </p>
          {filters.map((filter) => {
            const selected = filter.value === status;
            return (
              <button
                key={filter.label}
                type="button"
                className={styles.option}
                aria-pressed={selected}
                aria-disabled={pending || undefined}
                autoFocus={selected}
                data-status-option
                onClick={() => choose(filter.value)}
              >
                <span className={styles.check} aria-hidden="true">
                  {selected ? <Icon name="check" size={16} /> : null}
                </span>
                {filter.label}
              </button>
            );
          })}
        </div>
      ) : null}
    </div>
  );
}
