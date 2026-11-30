/**
 * Client-side form checks. They give instant feedback, but they are a convenience only:
 * the backend validates everything again, because a browser can't be trusted.
 * Keep these rules in sync with backend/app/auth/schemas.py and service.py.
 */

export const PASSWORD_MIN_LENGTH = 10;
export const PASSWORD_MAX_LENGTH = 128;

export type FieldErrors = Partial<Record<string, string>>;

export function validateEmail(email: string): string | undefined {
  const trimmed = email.trim();
  if (!trimmed) return "Enter your email address.";
  // Deliberately simple: the server does the strict check.
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmed)) return "Enter a valid email address.";
  return undefined;
}

export function validateNewPassword(password: string): string | undefined {
  if (password.length < PASSWORD_MIN_LENGTH)
    return `Use at least ${PASSWORD_MIN_LENGTH} characters. A short phrase works well.`;
  if (password.length > PASSWORD_MAX_LENGTH)
    return `Use at most ${PASSWORD_MAX_LENGTH} characters.`;
  return undefined;
}

export function validateDisplayName(name: string): string | undefined {
  const trimmed = name.trim();
  if (!trimmed) return "Enter the name you'd like us to use.";
  if (trimmed.length > 100) return "Use at most 100 characters.";
  return undefined;
}

export function validateRegistration(values: {
  email: string;
  password: string;
  displayName: string;
}): FieldErrors {
  const errors: FieldErrors = {
    email: validateEmail(values.email),
    password: validateNewPassword(values.password),
    display_name: validateDisplayName(values.displayName),
  };
  return Object.fromEntries(Object.entries(errors).filter(([, v]) => v));
}
