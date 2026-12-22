import { createContext } from "react";

import type { Environment, V2Error } from "./api";

export type Org = {
  id: string;
  name: string;
  slug?: string;
  kind?: string;
  role?: string;
};

export type Current = {
  organization: Org;
  environment: Environment;
  role: string;
  permissions: string[];
  user: { id: string; email: string; name: string } | null;
};

export type ConsoleState = {
  org: Org | null;
  orgs: Org[];
  env: Environment;
  role: string | null;
  permissions: string[];
  user: Current["user"];
  loading: boolean;
  error: V2Error | null;
  theme: "dark" | "light";
  can: (perm: string) => boolean;
  setEnv: (env: Environment) => void;
  setOrg: (id: string) => void;
  toggleTheme: () => void;
  refresh: () => void;
};

export const ConsoleCtx = createContext<ConsoleState | null>(null);
