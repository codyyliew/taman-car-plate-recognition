"use client";

import { useRef, type ReactNode } from "react";
import { useCommitteeSession } from "@/hooks/use-committee-session";
import { useFocusOnRouteChange } from "@/hooks/use-focus-on-route-change";
import { useSignOut, type SignOutControls } from "@/hooks/use-sign-out";
import type { ShellView } from "@/lib/shell-view";
import { ShellHeader } from "./shell-header";
import { ShellStatus } from "./shell-status";

type ShellContentProps = {
  view: ShellView;
  signOutControls: SignOutControls;
  children: ReactNode;
};

function ShellContent({ view, signOutControls, children }: ShellContentProps) {
  const mainRef = useRef<HTMLElement>(null);
  useFocusOnRouteChange(mainRef);
  if (view.kind === "checking") {
    return <div className="shell-skeleton" aria-busy="true" aria-label="Checking sign-in" />;
  }
  if (view.kind === "unreachable") {
    return <UnreachableNotice />;
  }
  if (view.kind === "not-committee") {
    return <NotCommitteeNotice displayName={view.account.displayName} signOutControls={signOutControls} />;
  }
  return (
    <>
      <ShellHeader account={view.account} signOutControls={signOutControls} />
      <main className="shell-main" ref={mainRef} tabIndex={-1}>
        {children}
      </main>
    </>
  );
}

function UnreachableNotice() {
  return (
    <ShellStatus title="Cannot reach the server">
      <p className="notice">Check the connection, then reload the page.</p>
      <button className="button" type="button" onClick={() => window.location.reload()}>
        Reload
      </button>
    </ShellStatus>
  );
}

type NotCommitteeNoticeProps = {
  displayName: string;
  signOutControls: SignOutControls;
};

function NotCommitteeNotice({ displayName, signOutControls }: NotCommitteeNoticeProps) {
  return (
    <ShellStatus title="Committee members only">
      <p className="notice">
        {displayName}, this account is a guard account. Sign out and sign in with a committee account.
      </p>
      <button className="button button-primary" type="button" onClick={signOutControls.startSignOut}>
        Sign out
      </button>
      {signOutControls.hasFailed && (
        <p className="notice notice-error" role="alert">
          Could not sign out. Check the connection and try again.
        </p>
      )}
    </ShellStatus>
  );
}

export function CommitteeShell({ children }: { children: ReactNode }) {
  const view = useCommitteeSession();
  const signOutControls = useSignOut();
  const className = signOutControls.isLeaving ? "shell is-leaving" : "shell";
  return (
    <div className={className} onAnimationEnd={signOutControls.finishSignOut}>
      <ShellContent view={view} signOutControls={signOutControls}>
        {children}
      </ShellContent>
    </div>
  );
}
