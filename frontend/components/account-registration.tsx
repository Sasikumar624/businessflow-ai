"use client";

import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { api } from "../lib/api";
import { StatusMessage } from "./status-message";

export function AccountRegistration({
  onBack,
  onBusyChange,
}: {
  onBack: (username: string) => void;
  onBusyChange?: (busy: boolean) => void;
}) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const heading = useRef<HTMLHeadingElement>(null);
  const feedback = useRef<HTMLDivElement>(null);

  useEffect(() => {
    heading.current?.focus();
  }, []);

  useEffect(() => {
    if (error || message) feedback.current?.focus();
  }, [error, message]);

  async function register(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    if (password !== confirmation) {
      setError(
        "Passwords do not match. Enter the same password in both fields.",
      );
      return;
    }
    setBusy(true);
    onBusyChange?.(true);
    try {
      const result = await api.register(username.trim(), password);
      setMessage(result.message);
    } catch (reason) {
      setError(
        reason instanceof Error
          ? reason.message
          : "Could not request an account.",
      );
    } finally {
      setPassword("");
      setConfirmation("");
      setBusy(false);
      onBusyChange?.(false);
    }
  }

  return (
    <>
      <h2 ref={heading} tabIndex={-1}>
        Create an operator account
      </h2>
      <p id="registration-help">
        Choose a username and password. The workspace owner must activate your
        account before you can sign in. Operators prepare onboarding requests; a
        separate approver reviews each plan.
      </p>
      {(error || message) && (
        <StatusMessage elementRef={feedback} tone={error ? "error" : "info"}>
          {error || message}
        </StatusMessage>
      )}
      {!message && (
        <form
          id="operator-registration"
          className="stack-form"
          aria-describedby="registration-help"
          onSubmit={(event) => void register(event)}
        >
          <label htmlFor="register-username">Username</label>
          <input
            id="register-username"
            name="username"
            autoComplete="username"
            autoCapitalize="none"
            spellCheck={false}
            minLength={3}
            maxLength={64}
            pattern="[a-zA-Z0-9._\-]+"
            aria-describedby="register-username-help"
            required
            disabled={busy}
            value={username}
            onChange={(event) => setUsername(event.target.value)}
          />
          <p id="register-username-help" className="field-help">
            Use 3–64 letters, numbers, dots, underscores or hyphens. Usernames
            are case insensitive. Share your username with the workspace owner.
          </p>
          <label htmlFor="register-password">Password</label>
          <input
            id="register-password"
            name="password"
            type="password"
            autoComplete="new-password"
            minLength={12}
            maxLength={128}
            aria-describedby="register-password-help"
            required
            disabled={busy}
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
          <p id="register-password-help" className="field-help">
            Use 12–128 characters. Spaces count as part of your password.
          </p>
          <label htmlFor="register-confirmation">Confirm password</label>
          <input
            id="register-confirmation"
            name="password_confirmation"
            type="password"
            autoComplete="new-password"
            minLength={12}
            maxLength={128}
            required
            disabled={busy}
            value={confirmation}
            onChange={(event) => setConfirmation(event.target.value)}
          />
        </form>
      )}
      <div className="auth-actions">
        {!message && (
          <button
            className="button button-primary button-wide"
            type="submit"
            form="operator-registration"
            disabled={busy}
          >
            {busy ? "Requesting account…" : "Create account"}
          </button>
        )}
        <button
          className="button button-secondary button-wide"
          type="button"
          disabled={busy}
          onClick={() => onBack(username.trim().toLowerCase())}
        >
          Back to sign in
        </button>
      </div>
    </>
  );
}
