import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { IrbChipStrip } from "./IrbChipStrip";
import type { SessionIrbChip } from "./sessionChrome";

const chips = [
  { key: "a", label: "irb00", irbId: "irb.a", messageId: "m1", canvas: { irb_id: "irb.a" } },
  { key: "b", label: "irb01", irbId: "irb.b", messageId: "m2", canvas: { irb_id: "irb.b" } },
] as unknown as SessionIrbChip[];

describe("IrbChipStrip", () => {
  it("first click scrolls, second click on the same chip opens overview", () => {
    const onScrollTo = vi.fn();
    const onOpenOverview = vi.fn();
    render(
      <IrbChipStrip
        chips={chips}
        onOpenOverview={onOpenOverview}
        onScrollTo={onScrollTo}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "irb00" }));
    expect(onScrollTo).toHaveBeenCalledTimes(1);
    expect(onOpenOverview).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "irb00" }));
    expect(onOpenOverview).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole("button", { name: "irb01" }));
    expect(onScrollTo).toHaveBeenCalledTimes(2);
    expect(onOpenOverview).toHaveBeenCalledTimes(1);
  });

  it("stacks chips as IRBs arrive and has no view work", () => {
    render(
      <IrbChipStrip
        chips={chips}
        onOpenOverview={() => undefined}
        onScrollTo={() => undefined}
      />,
    );
    expect(screen.getByRole("button", { name: "irb00" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "irb01" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "view work" })).toBeNull();
  });
});
