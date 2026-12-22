import React from "react";
import { Link } from "react-router-dom";

import { useAppSelector } from "@/hooks/redux";

const SIZES = {
  sm: {
    box: "h-6 w-6 rounded-md",
    letter: "text-xs",
    word: "text-sm font-medium",
  },
  md: {
    box: "h-8 w-8 rounded-lg",
    letter: "text-sm",
    word: "text-lg font-semibold",
  },
  lg: {
    box: "h-10 w-10 rounded-2xl",
    letter: "text-lg",
    word: "text-xl font-semibold",
  },
} as const;

const TONES = {
  default: "text-foreground",
  light: "text-white",
  inherit: "",
} as const;

type Props = {
  size?: keyof typeof SIZES;
  /** "light" for dark backgrounds such as the sign-in hero panel; "inherit" takes the parent's colour. */
  tone?: "default" | "light" | "inherit";
  /** Small label after the name, e.g. "Console". */
  badge?: string;
  /** Just the "F" mark, e.g. for the console's icon rail. */
  iconOnly?: boolean;
  className?: string;
};

/**
 * The one Flowlet logo. It always links home: the console overview when signed
 * in, the public home page otherwise.
 */
const BrandLogo: React.FC<Props> = ({
  size = "md",
  tone = "default",
  badge,
  iconOnly = false,
  className = "",
}) => {
  const signedIn = useAppSelector((s) => s.auth.isAuthenticated);
  const s = SIZES[size];
  return (
    <Link
      to={signedIn ? "/app" : "/home"}
      aria-label={
        signedIn ? "Flowlet, go to overview" : "Flowlet, go to home page"
      }
      className={`inline-flex items-center gap-2.5 rounded-md outline-none transition-opacity hover:opacity-85 focus-visible:ring-2 focus-visible:ring-primary/60 ${className}`}
    >
      <span
        className={`flex shrink-0 items-center justify-center bg-gradient-brand shadow-sm ${s.box}`}
        aria-hidden="true"
      >
        <span className={`font-extrabold text-white ${s.letter}`}>F</span>
      </span>
      {!iconOnly && (
        <span className={`tracking-tight ${s.word} ${TONES[tone]}`}>
          Flowlet
        </span>
      )}
      {badge && !iconOnly && (
        <span className="rounded border border-current/20 px-1 text-[10px] font-normal opacity-60">
          {badge}
        </span>
      )}
    </Link>
  );
};

export default BrandLogo;
