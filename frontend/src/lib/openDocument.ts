import { UserFacingError } from "@/lib/api/errors";
import { API_MESSAGES } from "@/lib/api/messages";

export async function openDocument(loadUrl: () => Promise<{ url: string }>): Promise<void> {
  const tab = window.open("about:blank", "_blank");
  if (!tab) throw new UserFacingError(API_MESSAGES.popupBlocked);
  try {
    const { url } = await loadUrl();
    tab.opener = null;
    tab.location.replace(url);
  } catch (error) {
    tab.close();
    throw error;
  }
}
