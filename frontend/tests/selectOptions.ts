import type { UserEvent } from "@testing-library/user-event";

/** Matches an option whose text is `name`, optionally followed by a ` · hint`. */
export function optionName(name: string): RegExp {
  const escaped = name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  return new RegExp(`^${escaped}( · .*)?$`);
}

export function isSelected(option: HTMLElement): boolean {
  return (option as HTMLOptionElement).selected;
}

/** Picks an option through its own native select, as a user would. */
export async function chooseOption(user: UserEvent, option: HTMLElement): Promise<void> {
  const select = option.closest("select");
  if (select == null) throw new Error("option is not inside a select");
  await user.selectOptions(select, option);
}
