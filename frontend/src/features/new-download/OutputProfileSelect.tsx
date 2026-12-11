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
    mp4: "MP4 (compatible)",
  },
};

/** Conversion target for the new job; independent of the source variant. */
export function OutputProfileSelect({
  kind,
  value,
  disabled,
  onChange,
}: OutputProfileSelectProps) {
  const labelId = `output-profile-${kind}-label`;
  const selectId = `output-profile-${kind}`;
  return (
    <div className="setting-field" role="group" aria-labelledby={labelId}>
      <label id={labelId} htmlFor={selectId} className="setting-label">
        Output format
      </label>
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
      <p className="setting-hint">
        Conversion is for compatibility, not a quality upgrade.
        {kind === "audio" && " WAV and FLAC do not restore detail missing from the source."}
      </p>
    </div>
  );
}
