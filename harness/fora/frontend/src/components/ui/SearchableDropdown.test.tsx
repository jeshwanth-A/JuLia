import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { SearchableDropdown } from "./SearchableDropdown";

const modelOptions = Array.from({ length: 14 }, (_, index) => {
  const modelNumber = String(index + 1).padStart(2, "0");
  return {
    label: `Model ${modelNumber}`,
    value: `model-${modelNumber}`,
  };
});

describe("SearchableDropdown", () => {
  const originalScrollIntoView = HTMLElement.prototype.scrollIntoView;
  let scrollIntoViewMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    scrollIntoViewMock = vi.fn();
    Object.defineProperty(HTMLElement.prototype, "scrollIntoView", {
      configurable: true,
      value: scrollIntoViewMock,
    });
  });

  afterEach(() => {
    if (originalScrollIntoView) {
      Object.defineProperty(HTMLElement.prototype, "scrollIntoView", {
        configurable: true,
        value: originalScrollIntoView,
      });
      return;
    }
    delete (HTMLElement.prototype as { scrollIntoView?: unknown }).scrollIntoView;
  });

  it("keeps the keyboard-active option in view while arrowing through model choices", async () => {
    render(
      <SearchableDropdown
        label="Model"
        options={modelOptions}
        value="model-01"
        onValueChange={vi.fn()}
        searchPlaceholder="Search models..."
        preferUpward={true}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Model" }));

    const searchInput = await screen.findByPlaceholderText("Search models...");
    await waitFor(() => expect(scrollIntoViewMock).toHaveBeenCalled());
    scrollIntoViewMock.mockClear();

    fireEvent.keyDown(searchInput, { key: "ArrowDown" });
    fireEvent.keyDown(searchInput, { key: "ArrowDown" });

    await waitFor(() => {
      expect(screen.getByRole("option", { name: "Model 03" })).toHaveClass("sdd-option--active");
    });
    expect(scrollIntoViewMock).toHaveBeenLastCalledWith({ block: "nearest" });
  });

  it("focuses a programmatically opened no-search dropdown for arrow and enter selection", async () => {
    const onValueChange = vi.fn();

    function Harness() {
      const [openRequestKey, setOpenRequestKey] = React.useState(0);
      return (
        <>
          <button onClick={() => setOpenRequestKey((current) => current + 1)} type="button">
            Open thinking
          </button>
          <SearchableDropdown
            label="Thinking"
            options={[
              { label: "low", value: "low" },
              { label: "medium", value: "medium" },
              { label: "high", value: "high" },
            ]}
            value="medium"
            onValueChange={onValueChange}
            showSearch={false}
            openRequestKey={openRequestKey}
          />
        </>
      );
    }

    render(<Harness />);

    fireEvent.click(screen.getByRole("button", { name: "Open thinking" }));

    const trigger = screen.getByRole("button", { name: "Thinking" });
    await waitFor(() => expect(trigger).toHaveFocus());

    fireEvent.keyDown(trigger, { key: "ArrowDown" });
    fireEvent.keyDown(trigger, { key: "Enter" });

    expect(onValueChange).toHaveBeenCalledWith("high");
  });

  it("can render a compact trigger label while keeping full option labels", async () => {
    render(
      <SearchableDropdown
        label="Model"
        options={[{ label: "gpt-5 · OpenAI", value: "openai/gpt-5" }]}
        value="openai/gpt-5"
        renderTriggerLabel={() => "gpt-5"}
      />,
    );

    expect(screen.getByRole("button", { name: "Model" })).toHaveTextContent("gpt-5");
    expect(screen.queryByText("gpt-5 · OpenAI")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Model" }));

    expect(await screen.findByRole("option", { name: "gpt-5 · OpenAI" })).toBeInTheDocument();
  });

  it("opens option context actions from right-click", async () => {
    const onSetDefault = vi.fn();
    render(
      <SearchableDropdown
        label="Model"
        options={modelOptions.slice(0, 2)}
        value="model-01"
        getOptionContextActions={(option) => [{
          label: "Set as default",
          onSelect: () => onSetDefault(option.value),
        }]}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Model" }));
    fireEvent.contextMenu(await screen.findByRole("option", { name: "Model 02" }));
    fireEvent.click(await screen.findByRole("button", { name: "Set as default" }));

    expect(onSetDefault).toHaveBeenCalledWith("model-02");
  });

  it("inserts a divider when option groups change", async () => {
    render(
      <SearchableDropdown
        label="Model"
        options={[
          { label: "Favorite one", value: "fav-1", group: "favorites" },
          { label: "Other", value: "other-1", group: "all" },
        ]}
        value="other-1"
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Model" }));
    expect(await screen.findByRole("separator")).toBeInTheDocument();
  });
});
