import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { MessageItem } from "@/features/playground/MessageItem";
import { makeMessage } from "@/test/fixtures";

function setup(feedback: 1 | -1 | null) {
  const onFeedback = vi.fn();
  const onInspect = vi.fn();
  render(
    <ol>
      <MessageItem
        message={makeMessage({ feedback })}
        inspecting={false}
        feedbackPending={false}
        onFeedback={onFeedback}
        onInspect={onInspect}
      />
    </ol>,
  );
  return { onFeedback, onInspect };
}

describe("MessageItem", () => {
  it("shows the answer with traceable citations", () => {
    setup(null);
    expect(screen.getByText("Employees get 25 days of leave [1].")).toBeInTheDocument();
    expect(screen.getByText("[1]")).toBeInTheDocument();
    expect(screen.getByText("handbook.pdf")).toBeInTheDocument();
    expect(screen.getByText(/chunk 4 · score 0.812/)).toBeInTheDocument();
    expect(screen.getByText("Annual leave is 25 days.")).toBeInTheDocument();
  });

  it("rates, and clears a rating by clicking it again", async () => {
    const first = setup(null);
    await userEvent.click(screen.getByRole("button", { name: "Helpful" }));
    expect(first.onFeedback).toHaveBeenCalledWith(1);
  });

  it("sends null when the active rating is clicked again", async () => {
    const { onFeedback, onInspect } = setup(-1);
    expect(screen.getByRole("button", { name: "Not helpful" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    await userEvent.click(screen.getByRole("button", { name: "Not helpful" }));
    expect(onFeedback).toHaveBeenCalledWith(null);
    await userEvent.click(screen.getByRole("button", { name: /Inspect/ }));
    expect(onInspect).toHaveBeenCalled();
  });
});
