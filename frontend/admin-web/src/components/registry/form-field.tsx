import { useId } from "react";

type FormFieldProps = {
  name: string;
  label: string;
  defaultValue?: string;
  errorMessage?: string;
  autoFocus?: boolean;
};

export function FormField({ name, label, defaultValue, errorMessage, autoFocus }: FormFieldProps) {
  const errorId = useId();
  return (
    <label className="registry-field">
      {label}
      <input
        name={name}
        defaultValue={defaultValue}
        autoFocus={autoFocus}
        aria-invalid={errorMessage !== undefined}
        aria-describedby={errorMessage ? errorId : undefined}
      />
      {errorMessage && (
        <span className="notice notice-error" id={errorId}>
          {errorMessage}
        </span>
      )}
    </label>
  );
}

export function readFormText(form: FormData, name: string): string {
  const value = form.get(name);
  return typeof value === "string" ? value : "";
}
