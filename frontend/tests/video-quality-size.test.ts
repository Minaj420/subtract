import { describe, expect, it } from "vitest";
import type { NormalizedFormat } from "../src/api/analysis";
import { buildVideoQualityOptions } from "../src/features/new-download/videoQuality";

const MiB = 1024 * 1024;

function format(over: Partial<NormalizedFormat>): NormalizedFormat {
  return {
    variant_id: "video-1080",
    format_id: "614",
    label: null,
    kind: "video_only",
    ext: "mp4",
    resolution_label: "1080p",
    width: 1920,
    height: 1080,
    fps: 24,
    video_codec: "vp9",
    audio_codec: null,
    bitrate_kbps: null,
    filesize_bytes: null,
    filesize_approx_bytes: null,
    ...over,
  };
}

function audio(over: Partial<NormalizedFormat>): NormalizedFormat {
  return format({
    variant_id: "audio-opus-160",
    format_id: "251",
    kind: "audio_only",
    width: null,
    height: null,
    fps: null,
    video_codec: null,
    audio_codec: "opus",
    ...over,
  });
}

const sizes = (...formats: NormalizedFormat[]) =>
  buildVideoQualityOptions(formats).map((option) => option.fileSize);

const best = (over: Partial<NormalizedFormat>) => format({ variant_id: "video-best", ...over });

describe("video quality row sizes", () => {
  it.each([
    ["exact + exact", { filesize_bytes: 10 * MiB }, { filesize_bytes: 2 * MiB }],
    ["approximate + exact", { filesize_approx_bytes: 10 * MiB }, { filesize_bytes: 2 * MiB }],
    ["exact + approximate", { filesize_bytes: 10 * MiB }, { filesize_approx_bytes: 2 * MiB }],
  ])("sums picture and audio with ~ (%s)", (_name, video, sound) => {
    // Separate Best row (different format_id) and the 1080p ceiling row.
    expect(sizes(best({ ...video, format_id: "other" }), format(video), audio(sound))).toEqual([
      "~12.0 MiB",
      "~12.0 MiB",
    ]);
  });

  it("uses the first audio-only entry as the companion", () => {
    expect(
      sizes(
        best({ filesize_bytes: 10 * MiB }),
        audio({ filesize_bytes: 2 * MiB }),
        audio({ variant_id: "audio-best", filesize_bytes: 5 * MiB }),
      ),
    ).toEqual(["~12.0 MiB"]);
  });

  it.each([
    ["audio", { filesize_bytes: 10 * MiB }, {}],
    ["picture", {}, { filesize_bytes: 2 * MiB }],
  ])("shows nothing when the %s size is unknown", (_name, video, sound) => {
    expect(sizes(best(video), format(video), audio(sound))).toEqual([null]);
  });

  it.each([
    ["exact", { filesize_bytes: 10 * MiB }, "10.0 MiB"],
    ["approximate", { filesize_approx_bytes: 10 * MiB }, "~10.0 MiB"],
  ])("keeps the own %s size without any audio-only stream", (_name, video, label) => {
    expect(sizes(best(video), format(video))).toEqual([label]);
  });

  it("keeps a muxed format's own size", () => {
    const muxed = { kind: "muxed", audio_codec: "aac", filesize_bytes: 10 * MiB } as const;
    expect(sizes(best(muxed), format(muxed), audio({ filesize_bytes: 2 * MiB }))).toEqual([
      "10.0 MiB",
    ]);
  });

  it("gives the merged top row the total", () => {
    const rows = buildVideoQualityOptions([
      best({ filesize_approx_bytes: 10 * MiB }),
      format({ filesize_approx_bytes: 10 * MiB }),
      audio({ filesize_bytes: 2 * MiB }),
    ]);
    expect(rows).toHaveLength(1);
    expect(rows[0]).toMatchObject({ isBest: true, fileSize: "~12.0 MiB" });
  });
});
