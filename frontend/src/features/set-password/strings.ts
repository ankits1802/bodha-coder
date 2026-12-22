export const SET_PASSWORD_TEXT = {
  pageTitle: "Set password",
  title: "Choose a password",
  password: "New password",
  confirm: "Confirm password",
  tooShort: (length: number) => `Use at least ${length} characters.`,
  tooLong: (length: number) => `Use a shorter password, up to ${length} characters.`,
  mismatch: "The passwords do not match.",
  submit: "Set password",
  entering: "Opening Bodha Assure",
  signIn: "Sign in",
  newLink: "Get a new link",
  loading: "Loading",
} as const;
