"use client";

import { useEffect, useRef, useState } from "react";
import type { FormEvent, KeyboardEvent } from "react";
import { ApiError } from "../lib/api";
import type { MessageTone, StaffCredentials, StaffRole } from "../lib/types";
import { AccountRegistration } from "./account-registration";
import { StatusMessage } from "./status-message";

const labels: Record<StaffRole, string> = {
  operator: "Employee",
  approver: "Approver",
};

export function StaffAccess({
  initialRole,
  busy,
  onSignIn,
  onClearFeedback,
}: {
  initialRole: StaffRole;
  busy: boolean;
  onSignIn: (credentials: StaffCredentials) => Promise<void>;
  onClearFeedback: () => void;
}) {
  const [role, setRole] = useState<StaffRole>(initialRole);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [registering, setRegistering] = useState(false);
  const [registrationBusy, setRegistrationBusy] = useState(false);
  const [feedback, setFeedback] = useState<{
    message: string;
    tone: MessageTone;
    wrongTab: boolean;
  } | null>(null);
  const feedbackElement = useRef<HTMLDivElement>(null);
  const locked = busy || registrationBusy;
  const otherRole = role === "operator" ? "approver" : "operator";

  useEffect(() => {
    if (feedback) feedbackElement.current?.focus();
  }, [feedback]);

  function selectRole(next: StaffRole, focus = false) {
    if (locked) return;
    if (next !== role) {
      setPassword("");
      setFeedback(null);
      setRegistering(false);
      onClearFeedback();
      setRole(next);
    }
    if (focus) document.getElementById(`staff-tab-${next}`)?.focus();
  }

  function navigateTabs(event: KeyboardEvent<HTMLButtonElement>) {
    let next: StaffRole;
    if (event.key === "Home") next = "operator";
    else if (event.key === "End") next = "approver";
    else if (event.key === "ArrowLeft" || event.key === "ArrowRight")
      next = otherRole;
    else return;
    event.preventDefault();
    selectRole(next, true);
  }

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (locked) return;
    setFeedback(null);
    onClearFeedback();
    try {
      await onSignIn({
        username: username.trim(),
        password,
        expected_role: role,
      });
    } catch (reason) {
      const wrongTab =
        reason instanceof ApiError && reason.code === "login_role_mismatch";
      const inactive =
        reason instanceof ApiError && reason.code === "account_inactive";
      setFeedback({
        message:
          reason instanceof Error
            ? reason.message
            : "Could not sign in. Try again.",
        tone: wrongTab || inactive ? "warning" : "error",
        wrongTab,
      });
    } finally {
      setPassword("");
    }
  }

  return (
    <div className="panel login-panel" id="employee-login">
      <div className="panel-kicker">PRIVATE WORKSPACE</div>
      <div
        className="staff-role-tabs"
        role="tablist"
        aria-label="Staff sign-in options"
      >
        {(["operator", "approver"] as const).map((option) => (
          <button
            key={option}
            id={`staff-tab-${option}`}
            className="staff-role-tab"
            type="button"
            role="tab"
            aria-selected={role === option}
            aria-controls="staff-sign-in-panel"
            tabIndex={role === option ? 0 : -1}
            disabled={locked}
            onClick={() => selectRole(option)}
            onKeyDown={navigateTabs}
          >
            {option === "operator" ? "Employee / Operator" : "Approver"}
          </button>
        ))}
      </div>
      <div
        id="staff-sign-in-panel"
        className="staff-sign-in-panel"
        role="tabpanel"
        aria-labelledby={`staff-tab-${role}`}
      >
        {registering ? (
          <AccountRegistration
            onBusyChange={setRegistrationBusy}
            onBack={(registeredUsername) => {
              setUsername(registeredUsername);
              setRegistering(false);
              window.setTimeout(
                () => document.getElementById("staff-username")?.focus(),
                0,
              );
            }}
          />
        ) : (
          <>
            <h2>{labels[role]} sign in</h2>
            <p id="staff-sign-in-help">
              {role === "operator"
                ? "Prepare customer onboarding requests and track their progress. New accounts need activation by the workspace owner."
                : "Review proposed plans and approve or reject them. Approver access is assigned by the workspace owner."}
            </p>
            {feedback && (
              <StatusMessage tone={feedback.tone} elementRef={feedbackElement}>
                {feedback.message}
                {feedback.wrongTab && (
                  <div className="message-actions">
                    <button
                      className="button button-secondary"
                      type="button"
                      onClick={() => selectRole(otherRole, true)}
                    >
                      Use {labels[otherRole]} sign in
                    </button>
                  </div>
                )}
              </StatusMessage>
            )}
            <form
              id="staff-sign-in"
              className="stack-form"
              aria-describedby="staff-sign-in-help"
              onSubmit={(event) => void signIn(event)}
            >
              <label htmlFor="staff-username">Username</label>
              <input
                id="staff-username"
                name="username"
                autoComplete="username"
                autoCapitalize="none"
                spellCheck={false}
                required
                minLength={3}
                maxLength={64}
                disabled={locked}
                value={username}
                onChange={(event) => setUsername(event.target.value)}
              />
              <label htmlFor="staff-password">Password</label>
              <input
                id="staff-password"
                name="password"
                type="password"
                autoComplete="current-password"
                required
                maxLength={128}
                disabled={locked}
                value={password}
                onChange={(event) => setPassword(event.target.value)}
              />
            </form>
            <div className="auth-actions">
              <button
                className="button button-primary button-wide"
                type="submit"
                form="staff-sign-in"
                disabled={locked}
              >
                {busy
                  ? "Signing in…"
                  : `Sign in as ${labels[role].toLowerCase()}`}
              </button>
              {role === "operator" && (
                <button
                  className="button button-secondary button-wide"
                  type="button"
                  disabled={locked}
                  onClick={() => {
                    setPassword("");
                    setFeedback(null);
                    onClearFeedback();
                    setRegistering(true);
                  }}
                >
                  Create account
                </button>
              )}
            </div>
          </>
        )}
      </div>
    </div>
  );
}
