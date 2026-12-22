import { useConsole } from "./useConsole";

export function useChartColors() {
  const { theme } = useConsole();
  return theme === "dark"
    ? {
        primary: "#0EA5E9",
        failed: "#EF4444",
        grid: "#1E2B40",
        axis: "#64748B",
        surface: "#111B2E",
      }
    : {
        primary: "#0284C7",
        failed: "#DC2626",
        grid: "#EEF1F5",
        axis: "#8A94A6",
        surface: "#FFFFFF",
      };
}
