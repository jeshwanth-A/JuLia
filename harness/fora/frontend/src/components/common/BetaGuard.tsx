"use client";

import { useEffect, useState } from "react";
import { getCurrentUser, type AuthUser } from "@/lib/api";
import { ComingSoon } from "@/components/common/ComingSoon";

export function BetaGuard({ children, title }: { children: React.ReactNode; title?: string }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let mounted = true;
    getCurrentUser().then(res => {
      if (mounted) setUser(res.user);
    }).catch(() => {
    }).finally(() => {
      if (mounted) setLoading(false);
    });
    return () => { mounted = false; };
  }, []);

  if (loading) return null;
  if (!user?.is_admin) return <ComingSoon title={title} />;
  
  return <>{children}</>;
}
