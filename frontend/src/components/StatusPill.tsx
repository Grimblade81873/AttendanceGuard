import React from "react";
import {
  AlertTriangle,
  Camera,
  CheckCircle2,
  Clock,
  HelpCircle,
  Lock,
  XCircle,
} from "lucide-react";

export const SessionStatusPill: React.FC<{ status: string }> = ({ status }) => {
  if (status === "finalized") {
    return (
      <span className="pg-pill pg-pill-teal">
        <Lock size={13} aria-hidden="true" />
        <span>Finalized</span>
      </span>
    );
  }
  if (status === "in_review") {
    return (
      <span className="pg-pill pg-pill-amber">
        <Clock size={13} aria-hidden="true" />
        <span>Needs review</span>
      </span>
    );
  }
  return (
    <span className="pg-pill pg-pill-indigo">
      <Camera size={13} aria-hidden="true" />
      <span>Awaiting photo</span>
    </span>
  );
};

export const StudentDecisionPill: React.FC<{
  category: string;
  decision: string;
}> = ({ category, decision }) => {
  if (decision === "approved") {
    return (
      <span className="pg-pill pg-pill-teal">
        <CheckCircle2 size={13} aria-hidden="true" />
        <span>Approved by teacher</span>
      </span>
    );
  }
  if (decision === "rejected") {
    return (
      <span className="pg-pill pg-pill-coral">
        <XCircle size={13} aria-hidden="true" />
        <span>Rejected</span>
      </span>
    );
  }
  if (category === "verified" || decision === "auto_verified") {
    return (
      <span className="pg-pill pg-pill-teal">
        <CheckCircle2 size={13} aria-hidden="true" />
        <span>Verified in class</span>
      </span>
    );
  }
  if (category === "missed_scan") {
    return (
      <span className="pg-pill pg-pill-indigo">
        <HelpCircle size={13} aria-hidden="true" />
        <span>Seen, not on Kent</span>
      </span>
    );
  }
  return (
    <span className="pg-pill pg-pill-amber">
      <AlertTriangle size={13} aria-hidden="true" />
      <span>Suspected proxy</span>
    </span>
  );
};
