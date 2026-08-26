import React from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

vi.mock("@/components/workspace/sidebar/ProjectsPanel", () => ({
  ProjectsPanel: () => <div>Projects body</div>,
}));

vi.mock("@/components/workspace/sidebar/SessionsPanel", () => ({
  SessionsPanel: () => <div>Sessions body</div>,
}));

import { Sidebar } from "./Sidebar";

describe("Sidebar", () => {
  it("renders Fora brand plain text without F-icon about control", () => {
    render(<Sidebar />);

    expect(screen.getByText("Fora")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Open About" })).toBeNull();
    expect(screen.queryByText("Forge")).toBeNull();
  });

  it("renders projects and sessions stacked with section labels (no tab nav)", () => {
    render(<Sidebar />);

    expect(screen.getByLabelText("Projects")).toBeInTheDocument();
    expect(screen.getByLabelText("Sessions")).toBeInTheDocument();
    expect(screen.getByText("Projects body")).toBeInTheDocument();
    expect(screen.getByText("Sessions body")).toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: "Projects" })).toBeNull();
    expect(screen.queryByRole("tab", { name: "Sessions" })).toBeNull();
  });

  it("does not host Dev/Publish or monitor in the left rail", () => {
    render(<Sidebar />);

    expect(screen.queryByRole("button", { name: "Dev" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Publish" })).toBeNull();
    expect(screen.queryByText(/monitor/i)).toBeNull();
  });

  it("renders a collapse control when collapse is available", () => {
    const onCollapse = vi.fn();

    render(<Sidebar onCollapse={onCollapse} />);

    fireEvent.click(screen.getByRole("button", { name: "Collapse workspace sidebar" }));
    expect(onCollapse).toHaveBeenCalledTimes(1);
  });
});
