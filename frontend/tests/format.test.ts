import { describe, expect, it } from "vitest";
import { formatFileSize } from "../src/features/new-download/format";

describe("formatFileSize", () => {
  it.each([
    [null, null],
    [0, null],
    [1, "1 B"],
    [999, "999 B"],
    [1000, "1.0 kB"],
    [1_500_000, "1.5 MB"],
    [248_800_000, "248.8 MB"],
    [3_200_000_000, "3.2 GB"],
  ])("formats %s bytes in decimal units as %s", (bytes, expected) => {
    expect(formatFileSize(bytes)).toBe(expected);
  });
});
