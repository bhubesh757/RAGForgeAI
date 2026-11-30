import { describe, expect, it } from "vitest";

import {
  bandIndex,
  labelIndices,
  lineSegments,
  niceCeil,
  roundedTopRect,
  scaleLinear,
  yTicks,
} from "@/features/monitoring/chartScale";
import {
  formatCostUsd,
  formatLatency,
  formatPercent,
  formatTokens,
} from "@/features/monitoring/format";

describe("monitoring formatting", () => {
  it("formats latency in ms and seconds, em dash when unknown", () => {
    expect(formatLatency(null)).toBe("—");
    expect(formatLatency(412.4)).toBe("412 ms");
    expect(formatLatency(1500)).toBe("1.50 s");
    expect(formatLatency(12_345)).toBe("12.3 s");
  });

  it("compacts token counts", () => {
    expect(formatTokens(950)).toBe("950");
    expect(formatTokens(1234)).toBe("1.2k");
    expect(formatTokens(45_000)).toBe("45k");
    expect(formatTokens(3_400_000)).toBe("3.4M");
  });

  it("never shows a null cost as $0", () => {
    expect(formatCostUsd(null)).toBe("—");
    expect(formatCostUsd(0.0042)).toBe("$0.0042");
    expect(formatCostUsd(12.5)).toBe("$12.50");
  });

  it("formats error rates", () => {
    expect(formatPercent(0)).toBe("0%");
    expect(formatPercent(0.025)).toBe("2.5%");
    expect(formatPercent(0.5)).toBe("50%");
  });
});

describe("chart scale helpers", () => {
  it("rounds axis tops to nice values", () => {
    expect(niceCeil(0, 4)).toBe(5);
    expect(niceCeil(7)).toBe(10);
    expect(niceCeil(130)).toBe(200);
    expect(niceCeil(1, 1)).toBe(1);
  });

  it("builds ticks and linear scales", () => {
    expect(yTicks(10, 2)).toEqual([0, 5, 10]);
    expect(scaleLinear(5, [0, 10], [100, 0])).toBe(50);
    expect(scaleLinear(5, [0, 0], [100, 0])).toBe(100);
  });

  it("limits x labels and finds the hovered band", () => {
    expect(labelIndices(24, 6)).toEqual([0, 4, 8, 12, 16, 20]);
    expect(labelIndices(0, 6)).toEqual([]);
    expect(bandIndex(0, 10, 100, 4)).toBe(0);
    expect(bandIndex(60, 10, 100, 4)).toBe(2);
    expect(bandIndex(999, 10, 100, 4)).toBe(3);
    expect(bandIndex(5, 10, 0, 4)).toBe(-1);
  });

  it("breaks lines at null values", () => {
    const segments = lineSegments([1, 2, null, 4]);
    expect(segments.map((s) => s.map((p) => p.index))).toEqual([[0, 1], [3]]);
  });

  it("clamps the rounded-top radius", () => {
    expect(roundedTopRect(0, 0, 10, 2, 4)).toContain("Q0,0 2,0");
  });
});

describe("yTicks", () => {
  it("uses whole-number steps for count axes", () => {
    expect(yTicks(10)).toEqual([0, 2, 4, 6, 8, 10]);
    expect(yTicks(4)).toEqual([0, 1, 2, 3, 4]);
    expect(yTicks(1000)).toEqual([0, 200, 400, 600, 800, 1000]);
  });

  it("honours an explicit count", () => {
    expect(yTicks(10, 4)).toEqual([0, 2.5, 5, 7.5, 10]);
  });
});
