import { useEffect } from "react";
import { toast } from "sonner";

import { useAppDispatch } from "@/hooks/redux";
import { SESSION_EXPIRED_EVENT } from "@/lib/api/session";
import { sessionExpired } from "@/store/authSlice";

/**
 * Signs the user out when their session can't be renewed. The protected route
 * then sends them to sign-in, remembering the page they were on.
 */
export default function SessionWatcher() {
  const dispatch = useAppDispatch();
  useEffect(() => {
    const onExpired = () => {
      dispatch(sessionExpired());
      toast.info(
        "Your session expired. Sign in again to pick up where you left off.",
        { id: "session-expired" },
      );
    };
    window.addEventListener(SESSION_EXPIRED_EVENT, onExpired);
    return () => window.removeEventListener(SESSION_EXPIRED_EVENT, onExpired);
  }, [dispatch]);
  return null;
}
