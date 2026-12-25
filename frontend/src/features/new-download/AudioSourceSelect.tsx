import { useEffect, useRef } from "react";
import type { NormalizedFormat } from "../../api/analysis";
import { BEST_AUDIO_VARIANT_ID } from "../../api/analysis";
import { revealRow } from "./revealRow";
import { fileSizeLabel } from "./videoQuality";

/**
 * Compact single-audio source selector (PRODUCT_SPEC §8). Collapsed by
 * default; the summary names the selected codec and, when known, its
 * approximate bitrate. Expanded, the real source choices are grouped by
 * codec. The backend's reserved `audio-best` clone is the automatic choice
 * and never appears in the manual list; the output format stays separate.
 */
interface AudioSourceSelectProps {
  /** Snapshot audio formats in backend order (the clone, if any, last). */
  audioFormats: readonly NormalizedFormat[];
  selectedVariantId: string | null;
  expanded: boolean;
  disabled: boolean;
  onToggleExpanded: () => void;
  onSelectVariant: (variantId: string) => void;
}

// A Map holds only its own keys: source codec text such as "constructor"
// never resolves to an inherited object property.
const CODEC_NAMES = new Map<string, string>([
  ["opus", "Opus"],
  ["aac", "AAC"],
  ["mp3", "MP3"],
  ["vorbis", "Vorbis"],
  ["flac", "FLAC"],
  ["ac3", "AC-3"],
  ["eac3", "E-AC-3"],
  ["dts", "DTS"],
]);

function codecName(codec: string | null): string {
  if (codec == null || codec === "") return "Unknown codec";
  return CODEC_NAMES.get(codec) ?? codec.toUpperCase();
}

function bitrateLabel(format: NormalizedFormat): string | null {
  return format.bitrate_kbps != null ? `~${Math.round(format.bitrate_kbps)} kbps` : null;
}

function sourceSummary(format: NormalizedFormat): string {
  const bitrate = bitrateLabel(format);
  return bitrate != null ? `${codecName(format.audio_codec)} · ${bitrate}` : codecName(format.audio_codec);
}

export function AudioSourceSelect({
  audioFormats,
  selectedVariantId,
  expanded,
  disabled,
  onToggleExpanded,
  onSelectVariant,
}: AudioSourceSelectProps) {
  const automatic = audioFormats.find((format) => format.variant_id === BEST_AUDIO_VARIANT_ID) ?? null;
  const manual = audioFormats.filter((format) => format.variant_id !== BEST_AUDIO_VARIANT_ID);
  const selected = audioFormats.find((format) => format.variant_id === selectedVariantId) ?? null;
  const isAutomatic = automatic != null && selected?.variant_id === BEST_AUDIO_VARIANT_ID;

  // Radios hidden while collapsed: manual sources plus the automatic one.
  const hiddenSourceCount = manual.length + (automatic != null ? 1 : 0);

  // Codec groups in first-appearance order of the backend's manual list.
  const groups: { codec: string; formats: NormalizedFormat[] }[] = [];
  for (const format of manual) {
    const codec = codecName(format.audio_codec);
    const group = groups.find((entry) => entry.codec === codec);
    if (group != null) group.formats.push(format);
    else groups.push({ codec, formats: [format] });
  }

  // Only the backend clone is automatic. Every concrete source is manual,
  // including a legacy snapshot's first-listed fallback (PRODUCT_SPEC §8).
  const mode = selected == null ? null : isAutomatic ? "Automatic" : "Manual";

  // On wide screens the open list scrolls in place; start at the chosen source.
  const optionsRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!expanded) return;
    const checked = optionsRef.current?.querySelector("input:checked");
    revealRow(optionsRef.current, checked?.closest<HTMLElement>(".quality-item"));
  }, [expanded]);
  const choose = (variantId: string, input: HTMLInputElement) => {
    onSelectVariant(variantId);
    revealRow(optionsRef.current, input.closest<HTMLElement>(".quality-item"));
  };

  return (
    <section
      className="format-group audio-source"
      role="group"
      aria-labelledby="audio-source-heading"
    >
      <div className="setting-heading">
        <h3 id="audio-source-heading" className="setting-label">Audio source</h3>
        <button
          type="button"
          className="heading-toggle"
          aria-expanded={expanded}
          aria-controls="audio-source-options"
          aria-describedby="audio-source-summary"
          disabled={disabled}
          onClick={onToggleExpanded}
        >
          {expanded ? "Hide" : "Change"}{" "}
          <span className="visually-hidden">{expanded ? "sources" : "source"}</span>
          <span aria-hidden="true">
            {!expanded && hiddenSourceCount > 0 ? ` [${hiddenSourceCount}]` : ""}
            {expanded ? " ▴" : " ▾"}
          </span>
        </button>
      </div>
      {/* Collapsed, the selected source reads like the selected quality row
          of Video; expanded, the radios show the choice and this summary stays
          for assistive technology only (it still describes the toggle). */}
      <p
        className={expanded ? "visually-hidden" : "audio-source-current"}
        id="audio-source-summary"
        aria-live="polite"
      >
        {`${mode != null ? `${mode}: ` : ""}${
          selected != null ? sourceSummary(selected) : "No source selected"
        }`}
      </p>
      <div
        id="audio-source-options"
        className="audio-source-options choice-scroll"
        hidden={!expanded}
        ref={optionsRef}
      >
        {automatic != null && (
          <label className="format-option quality-item audio-source-auto">
            <input
              type="radio"
              name="audio-source"
              value={BEST_AUDIO_VARIANT_ID}
              checked={isAutomatic}
              disabled={disabled}
              onChange={(event) => choose(BEST_AUDIO_VARIANT_ID, event.currentTarget)}
            />
            <span className="format-label">Automatic (Best Available)</span>
          </label>
        )}
        {groups.map((group) => (
          <fieldset key={group.codec} className="audio-source-codec">
            {/* Each row shows its codec, so the list keeps equal rows; the
                group name stays for assistive technology. */}
            <legend className="visually-hidden">{group.codec}</legend>
            <ul className="quality-grid">
              {group.formats.map((format) => {
                const size = fileSizeLabel(format);
                const containerId = `audio-source-${format.variant_id}-container`;
                return (
                  <li key={format.variant_id} className="format-item quality-item">
                    <label className="format-option">
                      <input
                        type="radio"
                        name="audio-source"
                        value={format.variant_id}
                        checked={selectedVariantId === format.variant_id}
                        disabled={disabled}
                        aria-describedby={format.ext ? containerId : undefined}
                        onChange={(event) => choose(format.variant_id, event.currentTarget)}
                      />
                      <span className="format-label">
                        <span className="audio-source-part" aria-hidden="true">{`${group.codec} ·`}</span>{" "}
                        <span className="audio-source-part">
                          {bitrateLabel(format) ?? "Unknown bitrate"}
                          {size != null && " ·"}
                        </span>
                        {size != null && (
                          <>
                            {" "}
                            <span className="audio-source-part audio-source-size">{size}</span>
                          </>
                        )}
                      </span>
                    </label>
                    {format.ext && (
                      <span className="audio-source-container" id={containerId}>
                        {format.ext.toUpperCase()}
                      </span>
                    )}
                  </li>
                );
              })}
            </ul>
          </fieldset>
        ))}
      </div>
    </section>
  );
}
