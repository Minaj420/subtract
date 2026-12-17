/**
 * Scrolls a choice list just enough to show a whole row. A list that does not
 * scroll (narrow screens) is unaffected.
 */
export function revealRow(list: HTMLElement | null, row: HTMLElement | null | undefined): void {
  if (!list || !row) return;
  const bottom = row.offsetTop + row.offsetHeight;
  if (row.offsetTop < list.scrollTop) list.scrollTop = row.offsetTop;
  else if (bottom > list.scrollTop + list.clientHeight) list.scrollTop = bottom - list.clientHeight;
}
