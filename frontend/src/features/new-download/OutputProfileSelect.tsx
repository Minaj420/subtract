import {
  outputProfilesFor,
  type OutputMediaKind,
  type OutputProfile,
} from "../../api/jobs";

interface OutputProfileSelectProps {
  kind: OutputMediaKind;
  value: OutputProfile;
  disabled: boolean;
  onChange: (profile: OutputProfile) => void;
}

const PROFILE_LABELS: Record<OutputMediaKind, Partial<Record<OutputProfile, string>>> = {
  audio: {
    original: "Original / Best Available",
    mp3: "MP3",
    wav: "WAV",
    m4a: "M4A",
    opus: "Opus",
    flac: "FLAC",
  },
  video: {
    original: "Original",
    mp4: "MP4",
  },
};

/** Original converts nothing, so only a conversion target carries a note. */
function conversionHint(profile: OutputProfile): string | null {
  if (profile === "original") return null;
  if (profile === "wav" || profile === "flac") {
    return "Won't restore detail missing from the source.";
  }
  if (profile === "mp4") return "H.264 + AAC. Plays on most devices.";
  return "For compatibility, not better quality.";
}

/** Conversion target for the new job; independent of the source variant. */
export function OutputProfileSelect({
  kind,
  value,
  disabled,
  onChange,
}: OutputProfileSelectProps) {
  const labelId = `output-profile-${kind}-label`;
  const selectId = `output-profile-${kind}`;
  const hint = conversionHint(value);
  return (
    <div className="setting-field" role="group" aria-labelledby={labelId}>
      <label id={labelId} htmlFor={selectId} className="setting-label">
        Output format
      </label>
      <span className="control-frame">
        <select
          id={selectId}
          className="setting-select"
          value={value}
          disabled={disabled}
          onChange={(event) => onChange(event.target.value as OutputProfile)}
        >
          {outputProfilesFor(kind).map((profile) => (
            <option key={profile} value={profile}>
              {PROFILE_LABELS[kind][profile]}
            </option>
          ))}
        </select>
      </span>
      {hint != null && <p className="setting-hint">{hint}</p>}
    </div>
  );
}
