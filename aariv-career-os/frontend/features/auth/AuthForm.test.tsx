import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthForm } from "./AuthForm";

const pushMock = vi.fn();
const replaceMock = vi.fn();
const setAuthStateMock = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: pushMock, replace: replaceMock }),
}));

vi.mock("@/hooks/useAuth", () => ({
  useAuth: () => ({
    setAuthState: setAuthStateMock,
  }),
}));

const registerMock = vi.fn();
const loginMock = vi.fn();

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
    register: (...args: unknown[]) => registerMock(...args),
    login: (...args: unknown[]) => loginMock(...args),
  },
}));

describe("AuthForm", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("blocks registration when password is shorter than 10 characters", async () => {
    render(<AuthForm mode="register" />);

    fireEvent.change(screen.getByLabelText(/email address/i), {
      target: { value: "aravind@example.com" },
    });
    fireEvent.change(screen.getByLabelText(/password/i), {
      target: { value: "short123" },
    });
    fireEvent.submit(screen.getByRole("button", { name: /create owner account/i }).closest("form")!);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      /password must be at least 10 characters/i
    );
    expect(registerMock).not.toHaveBeenCalled();
  });

  it("submits login credentials and redirects to dashboard on success", async () => {
    loginMock.mockResolvedValueOnce({
      user: { id: "u1", email: "aravind@example.com", full_name: "Aravind" },
      session: { session_id: "s1", expires_at: "2026-12-25T00:00:00Z", active_sessions_count: 1 },
    });

    render(<AuthForm mode="login" />);
    fireEvent.change(screen.getByLabelText(/email address/i), {
      target: { value: "aravind@example.com" },
    });
    fireEvent.change(screen.getByLabelText(/password/i), {
      target: { value: "StrongPassword!2026" },
    });
    fireEvent.click(screen.getByRole("button", { name: /sign in/i }));

    await waitFor(() => {
      expect(loginMock).toHaveBeenCalledWith({
        email: "aravind@example.com",
        password: "StrongPassword!2026",
      });
      expect(setAuthStateMock).toHaveBeenCalled();
      expect(replaceMock).toHaveBeenCalledWith("/");
    });
  });
});
