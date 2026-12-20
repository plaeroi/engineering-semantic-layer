import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "./App.tsx";
import { EslApiClient } from "./api/client.ts";

afterEach(() => {
  cleanup();
});

describe("ESL Engineering Studio", () => {
  it("renders capabilities from backend and recovers from disconnection", async () => {
    const client = new EslApiClient("http://127.0.0.1:8765");
    const capSpy = vi
      .spyOn(client, "capabilities")
      .mockRejectedValueOnce(new Error("Connection refused"))
      .mockResolvedValueOnce({
        version: "0.6.0",
        schema_versions: ["0.1.0", "0.2.0", "0.3.0", "0.4.0", "0.5.0"],
        domains: ["general", "aerospace"],
        quantity_kinds_count: 79,
        validation_profiles: ["general"],
        schemas_count: 25,
        adapters: [],
        catalog_operations_count: 14,
        limitations: ["Local workbench only."],
      });

    render(<App apiClient={client} />);
    await waitFor(() => expect(screen.getByText(/Backend Offline/i)).toBeTruthy());

    fireEvent.click(screen.getByRole("button", { name: /Retry Connection/i }));
    await waitFor(() => expect(screen.getByText(/Backend Connected/i)).toBeTruthy());
    expect(capSpy).toHaveBeenCalledTimes(2);
    expect(screen.getByText("79")).toBeTruthy();
  });

  it("navigates to Quantity Lab and displays backend conversion result", async () => {
    const client = new EslApiClient("http://127.0.0.1:8765");
    vi.spyOn(client, "capabilities").mockResolvedValue({
      version: "0.6.0",
      schema_versions: ["0.1.0"],
      domains: ["general"],
      quantity_kinds_count: 79,
      validation_profiles: ["general"],
      schemas_count: 25,
      adapters: [],
      catalog_operations_count: 14,
      limitations: [],
    });
    vi.spyOn(client, "convertQuantity").mockResolvedValue({
      original: { value: 3530, unit: "millimeter" },
      converted: { value: 3.53, unit: "meter", dimension: { M: "0", L: "1", T: "0", I: "0", Theta: "0", N: "0", J: "0" } },
      dimension_si: "L",
      validation: { is_valid: true, outcome: "pass", issues: [] },
    });

    render(<App apiClient={client} />);
    fireEvent.click(screen.getByRole("button", { name: /Quantity & Compatibility/i }));
    const convertBtn = await screen.findByRole("button", { name: /Convert & Validate/i });
    fireEvent.click(convertBtn);

    await waitFor(() => expect(screen.getByText(/3\.53 meter/i)).toBeTruthy());
  });
});
