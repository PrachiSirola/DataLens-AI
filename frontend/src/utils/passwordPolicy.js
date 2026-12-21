/* Mirrors backend app/utils/security.py validate_password_policy. */
export const PASSWORD_HINT =
  "8-16 characters with uppercase, lowercase, a number and a special character";

const RULES = [
  [/[A-Z]/, "an uppercase letter"],
  [/[a-z]/, "a lowercase letter"],
  [/[0-9]/, "a number"],
  [/[^A-Za-z0-9\s]/, "a special character"],
];

/** Returns an error message, or "" when the password is valid. */
export function passwordError(pw) {
  if (pw.length < 8 || pw.length > 16) return "Password must be 8-16 characters long";
  const missing = RULES.filter(([rx]) => !rx.test(pw)).map(([, label]) => label);
  return missing.length ? `Password must contain ${missing.join(", ")}` : "";
}
