import type { ReactNode, Ref } from "react";
import type { MessageTone } from "../lib/types";

const labels: Record<MessageTone, string> = {
  info: "Information",
  success: "Success",
  warning: "Action needed",
  error: "Error",
};

export function StatusMessage({
  tone,
  children,
  id,
  elementRef,
}: {
  tone: MessageTone;
  children: ReactNode;
  id?: string;
  elementRef?: Ref<HTMLDivElement>;
}) {
  return (
    <div
      ref={elementRef}
      id={id}
      className={`message message-${tone}`}
      role={tone === "error" ? "alert" : "status"}
      aria-atomic="true"
      tabIndex={-1}
    >
      <span className="message-label">{labels[tone]}: </span>
      {children}
    </div>
  );
}
