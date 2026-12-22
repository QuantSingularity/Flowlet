import { useContext } from "react";

import { ConsoleCtx, type ConsoleState } from "./consoleState";

export function useConsole(): ConsoleState {
  const v = useContext(ConsoleCtx);
  if (!v) throw new Error("useConsole must be used inside <ConsoleProvider>");
  return v;
}
