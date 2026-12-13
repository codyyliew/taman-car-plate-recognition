import type { Account } from "@/lib/account";
import type { SignOutControls } from "@/hooks/use-sign-out";
import { MainNavigation } from "./main-navigation";

type ShellHeaderProps = {
  account: Account;
  signOutControls: SignOutControls;
};

export function ShellHeader({ account, signOutControls }: ShellHeaderProps) {
  return (
    <header className="shell-header">
      <span className="shell-brand">Taman gate admin</span>
      <MainNavigation />
      <div className="shell-account">
        <span className="shell-account-name" title={account.email}>
          {account.displayName}
        </span>
        <button className="button" type="button" onClick={signOutControls.startSignOut}>
          Sign out
        </button>
      </div>
      {signOutControls.hasFailed && (
        <p className="notice notice-error" role="alert">
          Could not sign out. Check the connection and try again.
        </p>
      )}
    </header>
  );
}
