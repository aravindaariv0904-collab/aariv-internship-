import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { FundingCalculatorView } from "./FundingCalculatorView";

vi.mock("@/components/AppShell", () => ({
  AppShell: ({ title, children }: { title: string; children: React.ReactNode }) => (
    <div>
      <h1>{title}</h1>
      {children}
    </div>
  ),
}));

const calculateFundingMock = vi.fn();

vi.mock("@/lib/api", () => ({
  ApiError: class ApiError extends Error {
    status: number;
    detail: string;
    constructor(status: number, detail: string) {
      super(detail);
      this.status = status;
      this.detail = detail;
    }
  },
  api: {
    calculateFunding: (...args: unknown[]) => calculateFundingMock(...args),
  },
}));

describe("FundingCalculatorView", () => {
  it("submits funding inputs and displays deterministic net financial benefit and assumptions", async () => {
    calculateFundingMock.mockResolvedValueOnce({
      currency: "EUR",
      total_confirmed_support: "1200.00",
      unavoidable_expenses: "3770.00",
      net_financial_benefit: "-2570.00",
      funding_status: "PARTIALLY_FUNDED",
      priority_rank: 5,
      policy_action: "REQUEST_APPROVAL",
      requires_explicit_approval: true,
      excluded: false,
      assumptions: ["International flight/travel reimbursement is not confirmed."],
      reasoning: "Priority 5: Partially funded international internship.",
    });

    render(<FundingCalculatorView />);
    fireEvent.click(screen.getByRole("button", { name: /run deterministic funding evaluation/i }));

    await waitFor(() => {
      expect(calculateFundingMock).toHaveBeenCalledTimes(1);
      expect(screen.getByText("PARTIALLY_FUNDED")).toBeInTheDocument();
      expect(screen.getByText(/-2570\.00 EUR/)).toBeInTheDocument();
      expect(
        screen.getByText(/international flight\/travel reimbursement is not confirmed/i)
      ).toBeInTheDocument();
    });
  });
});
