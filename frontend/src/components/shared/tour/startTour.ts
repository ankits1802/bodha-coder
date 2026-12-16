import { mayLeave } from "../leave-guard/leaveGuard";
import { openOverlay } from "../overlays";

export function startTour(): void {
  if (mayLeave()) openOverlay("tour");
}
