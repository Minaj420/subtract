import type { MouseEvent } from "react";

/**
 * Selects a radio or checkbox row even when the mouse moves while pressed.
 * Firefox ignores a label click after more than two pixels of movement, and
 * Chromium ignores one that selected text, so the label's own activation is
 * replaced by a click on its input. Clicks on the input itself stay native.
 */
export function activateChoiceOnClick(event: MouseEvent<HTMLElement>): void {
  if (!(event.target instanceof Element)) return;
  const control = event.target.closest("label")?.control;
  if (!(control instanceof HTMLInputElement) || event.target === control) return;
  if (control.type !== "radio" && control.type !== "checkbox") return;
  event.preventDefault();
  control.focus({ preventScroll: true });
  control.click();
}
