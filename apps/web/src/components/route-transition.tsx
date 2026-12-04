"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ComponentProps, ReactNode } from "react";

// Commit navigation immediately and preserve native Link behavior.
export function RouteTransition({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  return (
    <div className="fashion-route">
      <div key={pathname} className="route-stage">
        {children}
      </div>
    </div>
  );
}

export function TransitionLink(props: ComponentProps<typeof Link>) {
  return <Link {...props} />;
}
