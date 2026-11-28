import { describe, expect, it, vi } from "vitest";

import { ApiError, apiUrl, errorMessage, onUnauthorized, request } from "@/services/http";
import { tokenStorage } from "@/services/tokenStorage";
import { apiError, json, mockApi } from "@/test/utils";

describe("http client", () => {
  it("sends the bearer token and JSON body", async () => {
    tokenStorage.set("tok-123");
    const { fetchMock } = mockApi({ "POST /projects": () => json({ id: "p1" }, 201) });
    await expect(request("/projects", { method: "POST", body: { name: "x" } })).resolves.toEqual({
      id: "p1",
    });
    const init = fetchMock.mock.calls[0][1] as RequestInit;
    expect((init.headers as Record<string, string>).Authorization).toBe("Bearer tok-123");
    expect((init.headers as Record<string, string>)["Content-Type"]).toBe("application/json");
    expect(init.body).toBe(JSON.stringify({ name: "x" }));
  });

  it("does not set a JSON content type for FormData uploads", async () => {
    const { fetchMock } = mockApi({ "POST /upload": () => json({}, 202) });
    await request("/upload", { method: "POST", body: new FormData() });
    const init = fetchMock.mock.calls[0][1] as RequestInit;
    expect((init.headers as Record<string, string>)["Content-Type"]).toBeUndefined();
  });

  it("returns undefined for 204", async () => {
    mockApi({ "DELETE /projects/p1": () => new Response(null, { status: 204 }) });
    await expect(request("/projects/p1", { method: "DELETE" })).resolves.toBeUndefined();
  });

  it("maps the error envelope (including 413/415) to ApiError", async () => {
    mockApi({
      "POST /big": () => apiError(413, "payload_too_large", "File exceeds 25 MB.", { limit: 1 }),
    });
    const error = await request("/big", { method: "POST" }).catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({
      status: 413,
      code: "payload_too_large",
      message: "File exceeds 25 MB.",
      requestId: "req-test",
      details: { limit: 1 },
    });
    expect(errorMessage(error)).toBe("File exceeds 25 MB. (request req-test)");
  });

  it("falls back to a generic error when the body is not an envelope", async () => {
    mockApi({ "GET /x": () => new Response("<html>", { status: 502 }) });
    await expect(request("/x")).rejects.toMatchObject({ status: 502, code: "http_error" });
  });

  it("reports network failures with a clear message", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    await expect(request("/x")).rejects.toMatchObject({ status: 0, code: "network_error" });
  });

  it("notifies the unauthorized listener on 401", async () => {
    const listener = vi.fn();
    onUnauthorized(listener);
    mockApi({ "GET /auth/me": () => apiError(401, "unauthenticated", "Token expired") });
    await expect(request("/auth/me")).rejects.toBeInstanceOf(ApiError);
    expect(listener).toHaveBeenCalledOnce();
    onUnauthorized(null);
  });

  it("builds URLs skipping undefined query values", () => {
    expect(apiUrl("/runs", { flow_id: "f1", source: undefined, after: 3 })).toBe(
      "/api/v1/runs?flow_id=f1&after=3",
    );
    expect(apiUrl("/runs", { source: undefined })).toBe("/api/v1/runs");
  });
});
