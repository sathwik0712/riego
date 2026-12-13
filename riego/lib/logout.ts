import { logoutFromServer } from "./api";
import { clearSession } from "./auth";
import { clearAllFarmerCaches } from "./cache";
import { unsubscribeDeviceOnLogout } from "./usePushNotifications";

/**
 * Shared logout flow: unsubscribes push on this device, notifies server
 * best-effort, clears local session and farmer caches, then runs onDone.
 */
export function performLogout(onDone: () => void): void {
  unsubscribeDeviceOnLogout();
  logoutFromServer().finally(() => {
    clearSession();
    clearAllFarmerCaches();
    onDone();
  });
}
