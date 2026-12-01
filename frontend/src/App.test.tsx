import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import App from "./App";

describe("FLOODTRACE UI", () => {
  it("renders exactly the 4 main navigation items and defaults to Rescue Route Detection", () => {
    render(<App />);
    const nav = screen.getByRole("navigation", { name: /main navigation/i });
    const buttons = nav.querySelectorAll("button");
    expect(buttons).toHaveLength(4);
    expect(within(nav).getByRole("button", { name: /Rescue Route Detection/i })).toBeInTheDocument();
    expect(within(nav).getByRole("button", { name: /Damage Assessment/i })).toBeInTheDocument();
    expect(within(nav).getByRole("button", { name: /Upload Mission Data/i })).toBeInTheDocument();
    expect(within(nav).getByRole("button", { name: /Reports/i })).toBeInTheDocument();

    expect(within(nav).getByRole("button", { name: /Rescue Route Detection/i })).toHaveAttribute(
      "aria-current",
      "page"
    );

    expect(screen.getByRole("heading", { name: /Rescue Route Detection/i })).toBeInTheDocument();
    expect(screen.getByText(/No processed mission data/i)).toBeInTheDocument();

    const layersBtn = screen.getByRole("button", { name: /Layers/i });
    expect(layersBtn).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(layersBtn);
    expect(layersBtn).toHaveAttribute("aria-expanded", "true");
  });

  it("navigates across all 4 pages cleanly and exposes accessible upload controls", () => {
    render(<App />);
    const nav = screen.getByRole("navigation", { name: /main navigation/i });

    fireEvent.click(within(nav).getByRole("button", { name: /Damage Assessment/i }));
    expect(screen.getByText(/No damage assessment data/i)).toBeInTheDocument();

    fireEvent.click(within(nav).getByRole("button", { name: /Upload Mission Data/i }));
    expect(screen.getByRole("heading", { name: /Upload Mission Data/i })).toBeInTheDocument();
    expect(screen.getByLabelText(/Mission Name/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Geographical Area/i)).toBeInTheDocument();
    const dropzone = screen.getByRole("button", { name: /Upload mission files/i });
    expect(dropzone).toHaveAttribute("tabindex", "0");
    expect(screen.getByRole("button", { name: /Load Velachery Demo Dataset/i })).toBeInTheDocument();

    fireEvent.click(within(nav).getByRole("button", { name: /Reports/i }));
    expect(screen.getByText(/No mission report available/i)).toBeInTheDocument();
  });
});
