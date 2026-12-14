import type { NormalizedFormat } from "../../api/analysis";
import { formatFileSize } from "./format";

/** Standard short-edge ceilings a single video may offer (PRODUCT_SPEC §9). */
export const STANDARD_VIDEO_CEILINGS = [144, 240, 360, 480, 720, 1080, 1440, 2160] as const;

/** Backend's synthetic Best Available clone; never part of the ceiling pool. */
export const BEST_VIDEO_VARIANT_ID = "video-best";

export const BEST_VIDEO_QUALITY_KEY = "best";

export interface VideoQualityOption {
  /** Radio identity: `best` or `ceiling-<X>`; distinct even for one variant. */
  key: string;
  /** Standard short-edge ceiling, or null for Best Available. */
  ceiling: number | null;
  label: string;
  /**
   * Presentation split of `label`. The `Up to` prefix is a caution shown only
   * when the representative is not exactly this standard size (PRODUCT_SPEC §9).
   */
  labelPrefix: string;
  labelMain: string;
  /** Familiar quality marker (`4K`, `HD`), or null. */
  badge: string | null;
  /**
   * Best Available merged into this ceiling row: the backend's Best clone is
   * the very same source format, so one row carries both meanings.
   */
  isBest: boolean;
  /** Concrete analysis variant posted when this row is selected. */
  variantId: string;
  /** Raw source format behind the row; only used to detect the Best merge. */
  formatId: string;
  /** Exact or `~` approximate file size of the representative, if known. */
  fileSize: string | null;
}

/** Exact size, else `~` approximate size, else null (never a guess). */
export function fileSizeLabel(format: NormalizedFormat): string | null {
  if (format.filesize_bytes != null) return formatFileSize(format.filesize_bytes);
  const approx = formatFileSize(format.filesize_approx_bytes);
  return approx ? `~${approx}` : null;
}

function positive(value: number | null): value is number {
  return value != null && Number.isFinite(value) && value > 0;
}

/**
 * Safe upper bound of a format's short edge from its numeric dimensions only
 * (never parsed from label text): the smaller known positive dimension. With
 * one known dimension the short edge cannot exceed it; with none, null.
 */
export function shortEdgeBound(format: NormalizedFormat): number | null {
  const known = [format.width, format.height].filter(positive);
  return known.length === 0 ? null : Math.min(...known);
}

/**
 * True only when both dimensions are known and the short edge is exactly the
 * ceiling; a single known dimension is an upper bound, never an exact size.
 */
export function isExactCeiling(format: NormalizedFormat, ceiling: number): boolean {
  return (
    positive(format.width) &&
    positive(format.height) &&
    Math.min(format.width, format.height) === ceiling
  );
}

/** YouTube-style markers: 4K for 2160, HD for 1440 and 1080. */
export function qualityBadge(ceiling: number): string | null {
  if (ceiling === 2160) return "4K";
  if (ceiling === 1440 || ceiling === 1080) return "HD";
  return null;
}

/**
 * Best Available plus the standard short-edge ceilings the analysis can
 * support. A ceiling X is offered only when some concrete (non-clone) format
 * has a short-edge bound <= X and X does not exceed the smallest standard
 * ceiling covering the highest known bound (capped at 2160). Each ceiling
 * picks the fitting format with the largest bound; ties keep backend order.
 * Rows are ordered Best Available, then ceilings high to low.
 */
export function buildVideoQualityOptions(
  formats: readonly NormalizedFormat[],
): VideoQualityOption[] {
  const videos = formats.filter((format) => format.kind !== "audio_only");
  const best = videos.find((format) => format.variant_id === BEST_VIDEO_VARIANT_ID) ?? videos[0];
  if (best == null) return [];

  const options: VideoQualityOption[] = [
    {
      key: BEST_VIDEO_QUALITY_KEY,
      ceiling: null,
      label: "Best Available",
      labelPrefix: "",
      labelMain: "Best Available",
      badge: null,
      isBest: true,
      variantId: best.variant_id,
      formatId: best.format_id,
      fileSize: fileSizeLabel(best),
    },
  ];

  const pool = videos
    .filter((format) => format.variant_id !== BEST_VIDEO_VARIANT_ID)
    .map((format) => ({ format, bound: shortEdgeBound(format) }))
    .filter((entry): entry is { format: NormalizedFormat; bound: number } => entry.bound != null);
  if (pool.length === 0) return options;

  const highest = Math.max(...pool.map((entry) => entry.bound));
  const top = STANDARD_VIDEO_CEILINGS.find((ceiling) => ceiling >= highest) ?? 2160;
  for (const ceiling of [...STANDARD_VIDEO_CEILINGS].reverse()) {
    if (ceiling > top) continue;
    let representative: (typeof pool)[number] | null = null;
    for (const entry of pool) {
      if (entry.bound <= ceiling && (representative == null || entry.bound > representative.bound)) {
        representative = entry;
      }
    }
    if (representative == null) continue;
    const prefix = isExactCeiling(representative.format, ceiling) ? "" : "Up to";
    const badge = qualityBadge(ceiling);
    options.push({
      key: `ceiling-${ceiling}`,
      ceiling,
      label: [prefix, `${ceiling}p`, badge].filter(Boolean).join(" "),
      labelPrefix: prefix,
      labelMain: `${ceiling}p`,
      badge,
      isBest: false,
      variantId: representative.format.variant_id,
      formatId: representative.format.format_id,
      fileSize: fileSizeLabel(representative.format),
    });
  }
  return mergeBestIntoTopCeiling(options);
}

/**
 * When the backend's Best Available clone is exactly the top ceiling's source
 * format (same `format_id`), the separate Best row is dropped and the top
 * ceiling row becomes the default: it keeps the `best` key and posts the Best
 * clone's variant, so the default request and remembered choice are unchanged.
 * Otherwise (higher than 2160, unknown size, a different format) both stay.
 */
function mergeBestIntoTopCeiling(options: VideoQualityOption[]): VideoQualityOption[] {
  const [bestRow, top, ...rest] = options;
  if (
    bestRow == null ||
    top == null ||
    bestRow.variantId !== BEST_VIDEO_VARIANT_ID ||
    top.ceiling == null ||
    top.formatId !== bestRow.formatId
  ) {
    return options;
  }
  const merged: VideoQualityOption = {
    ...top,
    key: BEST_VIDEO_QUALITY_KEY,
    label: `${top.label} Best`,
    variantId: bestRow.variantId,
    fileSize: bestRow.fileSize,
    isBest: true,
  };
  return [merged, ...rest];
}


/** Ceilings shown before `More qualities` is opened (familiar player set). */
const COMMON_VIDEO_CEILINGS: readonly number[] = [2160, 1080, 720, 480];

/**
 * Splits rows into the always-visible set and the extra rows behind the
 * `More qualities` disclosure. Best Available, the source's top ceiling and
 * the common ceilings stay visible; with four or fewer ceilings nothing is
 * hidden. Order is unchanged; this is presentation only.
 */
export function splitVideoQualityOptions(options: readonly VideoQualityOption[]): {
  primary: VideoQualityOption[];
  extra: VideoQualityOption[];
} {
  const ceilings = options.filter((option) => option.ceiling != null);
  if (ceilings.length <= 4) return { primary: [...options], extra: [] };
  const top = ceilings[0]?.ceiling;
  const primary: VideoQualityOption[] = [];
  const extra: VideoQualityOption[] = [];
  for (const option of options) {
    const visible =
      option.ceiling == null ||
      option.ceiling === top ||
      COMMON_VIDEO_CEILINGS.includes(option.ceiling);
    (visible ? primary : extra).push(option);
  }
  return { primary, extra };
}
